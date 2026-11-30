/* Independent PIV persistence using PicoKeys SDK authenticated transactions.
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
#include "piv.h"
#include "crypto_utils.h"
#include "object_crypto_provider.h"
#include "random.h"
#include "mbedtls/constant_time.h"
#include "mbedtls/gcm.h"
#include "mbedtls/hkdf.h"
#include "mbedtls/platform_util.h"

#define PIV_NAMESPACE 0x5049u
#define PIV_FID_BASE 0xA100u
#define PIV_ENVELOPE_OVERHEAD 28u

static file_object_crypto_provider_t provider;
static bool provider_ready;

static int root_load(void *ctx, uint8_t root[32]) {
    (void)ctx;
    derive_kbase(root);
    return PICOKEYS_OK;
}

static const file_object_authenticator_t *authenticator(void) {
    if (!provider_ready) {
        const file_object_crypto_provider_config_t config = {
            .namespace_id = PIV_NAMESPACE, .load_root = root_load
        };
        if (file_object_crypto_provider_init(&provider, &config) != PICOKEYS_OK) {
            return NULL;
        }
        provider_ready = true;
    }
    return file_object_crypto_manifest_authenticator(&provider);
}

static file_object_txn_layout_t layout_for(uint8_t id) {
    uint16_t base = PIV_FID_BASE + 4u * id;
    return (file_object_txn_layout_t) {
        .namespace_id = PIV_NAMESPACE, .object_type = 1, .object_id = id,
        .record_fid = {base, base + 1u}, .commit_fid = {base + 2u, base + 3u}
    };
}

bool piv_store_empty(void) {
    for (uint16_t fid = PIV_FID_BASE; fid < PIV_FID_BASE + 4u * PIV_STORE_COUNT; fid++) {
        if (file_search(fid)) {
            return false;
        }
    }
    return true;
}

/* Generic transaction recovery may select an older generation. Secret state
 * must never gain attempts or restore a retired key this way. Authenticate ALL surviving files and
 * require the newest record/commit to be the recovered generation. A torn
 * update therefore disables PIV authentication rather than restoring retries.
 * This deliberately trades availability for fail-closed PIN enforcement.
 */
static bool strict_secret_state(const file_object_txn_layout_t *layout,
                              const file_object_authenticator_t *auth, uint32_t generation) {
    uint32_t newest = 0;
    const uint16_t fids[] = {layout->record_fid[0], layout->record_fid[1],
                            layout->commit_fid[0], layout->commit_fid[1]};
    for (size_t i = 0; i < 4; i++) {
        file_t *file = file_search(fids[i]);
        if (!file) {
            continue;
        }
        size_t size = file_get_size(file);
        const uint8_t *data = file_get_data(file);
        if (!data || size < (i < 2 ? 48u : 64u)) {
            return false;
        }
        uint8_t tag[16];
        int r = auth->start(auth->ctx);
        if (r == PICOKEYS_OK) {
            r = auth->update(auth->ctx, CONST_BYTE_ARRAY(data, size - 16));
        }
        if (r == PICOKEYS_OK) {
            r = auth->finish(auth->ctx, tag);
        } else if (auth->abort) {
            auth->abort(auth->ctx);
        }
        bool valid = r == PICOKEYS_OK && mbedtls_ct_memcmp(tag, data + size - 16, 16) == 0;
        mbedtls_platform_zeroize(tag, sizeof(tag));
        if (!valid) {
            return false;
        }
        uint32_t gen = get_uint32_be(data + 16);
        if (gen > newest) {
            newest = gen;
        }
    }
    return newest == generation;
}

static int crypt_key(uint8_t id, uint8_t key[32]) {
    uint8_t root[32];
    const uint8_t domain[] = "PICO-FIDO/PIV/AEAD/v1";
    derive_kbase(root);
    int r = mbedtls_hkdf(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), &id, 1,
                         root, sizeof(root), domain, sizeof(domain) - 1, key, 32);
    mbedtls_platform_zeroize(root, sizeof(root));
    return r;
}

int piv_store_read(uint8_t id, uint8_t *data, size_t capacity, size_t *size) {
    if (id >= PIV_STORE_COUNT || !data || !size) {
        return PICOKEYS_ERR_NULL_PARAM;
    }
    *size = 0;
    const file_object_authenticator_t *auth = authenticator();
    if (!auth) {
        return PICOKEYS_ERR_NO_MEMORY;
    }
    file_object_txn_layout_t layout = layout_for(id);
    file_object_txn_handle_t handle;
    int r = file_object_txn_open(&layout, auth, &handle);
    if (r != PICOKEYS_OK) {
        for (uint16_t fid = layout.record_fid[0]; fid <= layout.commit_fid[1]; fid++) {
            if (file_search(fid)) {
                return PICOKEYS_WRONG_DATA;
            }
        }
        return r;
    }
    file_object_info_t info;
    r = file_object_txn_get_info(handle, auth, &info);
    bool strict = id == PIV_STORE_AUTH || id == PIV_STORE_MGM ||
                  id == PIV_STORE_KEY_A || id == PIV_STORE_KEY_D ||
                  id == PIV_STORE_KEY_C || id == PIV_STORE_KEY_E || id == PIV_STORE_SETTINGS;
    if (r == PICOKEYS_OK && strict && !strict_secret_state(&layout, auth, info.generation)) {
        r = PICOKEYS_WRONG_DATA;
    }
    uint8_t *envelope = NULL;
    if (r == PICOKEYS_OK && (info.payload_size < PIV_ENVELOPE_OVERHEAD ||
                            info.payload_size > PIV_OBJECT_MAX + PIV_ENVELOPE_OVERHEAD ||
                            info.payload_size - PIV_ENVELOPE_OVERHEAD > capacity)) {
        r = PICOKEYS_WRONG_DATA;
    }
    if (r == PICOKEYS_OK && !(envelope = malloc(info.payload_size))) {
        r = PICOKEYS_ERR_NO_MEMORY;
    }
    if (r == PICOKEYS_OK) {
        r = file_object_txn_read_at(handle, auth, 0, BYTE_ARRAY(envelope, info.payload_size));
    }
    file_object_txn_close(handle);
    uint8_t key[32] = {0};
    if (r == PICOKEYS_OK) {
        size_t length = info.payload_size - PIV_ENVELOPE_OVERHEAD;
        mbedtls_gcm_context ctx;
        mbedtls_gcm_init(&ctx);
        r = crypt_key(id, key);
        if (r == 0) r = mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, key, 256);
        if (r == 0) r = mbedtls_gcm_auth_decrypt(&ctx, length, envelope, 12, &id, 1,
                                                envelope + 12 + length, 16, envelope + 12, data);
        mbedtls_gcm_free(&ctx);
        if (r == 0) *size = length;
    }
    mbedtls_platform_zeroize(key, sizeof(key));
    if (envelope) {
        mbedtls_platform_zeroize(envelope, info.payload_size);
        free(envelope);
    }
    if (r != PICOKEYS_OK) mbedtls_platform_zeroize(data, capacity);
    return r;
}

int piv_store_write(uint8_t id, const uint8_t *data, size_t size) {
    if (id >= PIV_STORE_COUNT || size > PIV_OBJECT_MAX || (!data && size)) {
        return PICOKEYS_ERR_NULL_PARAM;
    }
    const file_object_authenticator_t *auth = authenticator();
    if (!auth) return PICOKEYS_ERR_NO_MEMORY;
    uint8_t *envelope = malloc(size + PIV_ENVELOPE_OVERHEAD);
    if (!envelope) return PICOKEYS_ERR_NO_MEMORY;
    uint8_t key[32] = {0};
    mbedtls_gcm_context ctx;
    mbedtls_gcm_init(&ctx);
    int r = crypt_key(id, key);
    if (r == 0) r = random_fill_buffer(BYTE_ARRAY(envelope, 12));
    if (r == 0) r = mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, key, 256);
    if (r == 0) r = mbedtls_gcm_crypt_and_tag(&ctx, MBEDTLS_GCM_ENCRYPT, size,
                                            envelope, 12, &id, 1, data, envelope + 12,
                                            16, envelope + 12 + size);
    mbedtls_gcm_free(&ctx);
    mbedtls_platform_zeroize(key, sizeof(key));
    if (r == 0) {
        file_object_txn_layout_t layout = layout_for(id);
        r = file_object_txn_put(&layout, auth, CONST_BYTE_ARRAY(envelope, size + PIV_ENVELOPE_OVERHEAD));
    }
    mbedtls_platform_zeroize(envelope, size + PIV_ENVELOPE_OVERHEAD);
    free(envelope);
    return r;
}
