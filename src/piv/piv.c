/*
 * PIV application for Pico FIDO.
 * Adapted from Pico OpenPGP, Copyright (c) 2022 Pol Henarejos.
 * Upstream: 9b232765dc32859ff5ba59856aa13562be18e51c, src/openpgp/piv.c
 * and src/piv/cmd_{authenticate,asym_keygen,verify,get_data,put_data}.c.
 * Management challenge authentication, SELECT/discovery conventions and
 * mbedTLS ECDSA/ECDH paths are reused with independent storage/authorization.
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
#include "piv.h"
#include "piv_policy.h"
#include "piv_device.h"
#include "presence.h"
#include "crypto_utils.h"
#include "management.h"
#include "random.h"
#include "serial.h"
#include "usb.h"
#if defined(PICO_PLATFORM)
#include "bsp/board.h"
#endif
#include "mbedtls/aes.h"
#include "mbedtls/constant_time.h"
#include "mbedtls/des.h"
#include "mbedtls/ecdh.h"
#include "mbedtls/ecdsa.h"
#include "mbedtls/platform_util.h"
#include "mbedtls/x509_crt.h"

/* Upstream's RID prefix accepts the 5-byte SELECT used by yubico-piv-tool,
 * as well as the standard PIX and full AID used by native PIV drivers. */
static const uint8_t piv_aid[] = {5, 0xA0, 0, 0, 3, 8};
static const uint8_t default_mgm[24] = {
    1,2,3,4,5,6,7,8, 1,2,3,4,5,6,7,8, 1,2,3,4,5,6,7,8
};
static bool pin_verified, signature_pin_verified, management_verified;
static uint8_t challenge[16], challenge_kind, challenge_algo;
static uint32_t challenge_time, session_epoch;
static piv_policy_t presence_policy;

WEAK int piv_wait_for_presence(uint32_t epoch, uint64_t *confirmed_at) {
    int r = usb_wait_for_presence(30000u, epoch);
    if (!r && confirmed_at) *confirmed_at = usb_presence_confirmed_at();
    return r;
}

static bool strict_mode(void) { return piv_device_strict(); }
static void clear_presence(void) {
    piv_policy_clear(&presence_policy);
    piv_device_cache_clear();
}
static uint8_t touch_policy(uint8_t slot) {
    if (strict_mode() || slot == 0x9C) return 2;
    return slot == 0x9E ? 1 : 3;
}

typedef struct { const uint8_t *data; size_t size; uint16_t tag; } piv_tlv_t;

typedef struct {
    uint8_t reference, key_id, cert_id, pin_policy;
    uint32_t object;
} piv_slot_t;

static const piv_slot_t slots[] = {
    {0x9A, PIV_STORE_KEY_A, PIV_STORE_CERT_A, 2, 0x5FC105},
    {0x9C, PIV_STORE_KEY_C, PIV_STORE_CERT_C, 3, 0x5FC10A},
    {0x9D, PIV_STORE_KEY_D, PIV_STORE_CERT_D, 2, 0x5FC10B},
    {0x9E, PIV_STORE_KEY_E, PIV_STORE_CERT_E, 1, 0x5FC101},
};

static const piv_slot_t *slot_for_ref(uint8_t reference) {
    for (size_t i = 0; i < sizeof(slots) / sizeof(slots[0]); i++) {
        if (slots[i].reference == reference) return slots + i;
    }
    return NULL;
}

static const piv_slot_t *slot_for_cert(unsigned int id) {
    for (size_t i = 0; i < sizeof(slots) / sizeof(slots[0]); i++) {
        if (slots[i].cert_id == id) return slots + i;
    }
    return NULL;
}

static int status(uint16_t sw) { return set_res_sw((uint8_t)(sw >> 8), (uint8_t)sw); }

/* Strict, bounded BER: no indefinite lengths, duplicates, or trailing bytes. */
static bool take_tlv(const uint8_t **p, size_t *left, piv_tlv_t *item) {
    if (*left < 2) return false;
    item->tag = *(*p)++; --*left;
    if ((item->tag & 0x1F) == 0x1F) {
        if (*left < 2 || (**p & 0x80)) return false;
        item->tag = (uint16_t)((item->tag << 8) | *(*p)++); --*left;
    }
    size_t size = *(*p)++; --*left;
    if (size & 0x80) {
        size_t count = size & 0x7F;
        if (!count || count > 2 || *left < count || **p == 0) return false;
        size = 0;
        for (size_t i = 0; i < count; i++) { size = (size << 8) | *(*p)++; --*left; }
        if (size < 128 || (count == 2 && size < 256)) return false;
    }
    if (size > *left) return false;
    item->data = *p; item->size = size;
    *p += size; *left -= size;
    return true;
}

static bool fields(const uint8_t *data, size_t size, piv_tlv_t *items, size_t *count, size_t capacity) {
    *count = 0;
    while (size) {
        if (*count == capacity || !take_tlv(&data, &size, &items[*count])) return false;
        for (size_t i = 0; i < *count; i++) {
            if (items[i].tag == items[*count].tag) return false;
        }
        ++*count;
    }
    return true;
}

static bool template_fields(uint16_t tag, piv_tlv_t *items, size_t *count, size_t capacity) {
    const uint8_t *p = apdu.data;
    size_t left = apdu.nc;
    piv_tlv_t outer;
    return take_tlv(&p, &left, &outer) && !left && outer.tag == tag &&
           fields(outer.data, outer.size, items, count, capacity);
}

static const piv_tlv_t *find(const piv_tlv_t *items, size_t count, uint16_t tag) {
    for (size_t i = 0; i < count; i++) if (items[i].tag == tag) return items + i;
    return NULL;
}

static size_t put_length(uint8_t *p, size_t size) {
    if (size < 128) { p[0] = (uint8_t)size; return 1; }
    if (size < 256) { p[0] = 0x81; p[1] = (uint8_t)size; return 2; }
    p[0] = 0x82; put_uint16_be((uint16_t)size, p + 1); return 3;
}

static void response(uint8_t tag, const uint8_t *data, size_t size) {
    size_t header = size < 128 ? 2 : size < 256 ? 3 : 4;
    memmove(res_APDU + header, data, size);
    res_APDU[0] = tag;
    put_length(res_APDU + 1, size);
    res_APDU_size = (uint16_t)(header + size);
}

static void clear_challenge(void) {
    mbedtls_platform_zeroize(challenge, sizeof(challenge));
    challenge_kind = challenge_algo = 0;
    challenge_time = 0;
}

static int piv_unload(void) {
    pin_verified = signature_pin_verified = management_verified = false;
    clear_presence();
    piv_device_event(PIV_LED_IDLE, 0);
    clear_challenge();
    return PICOKEYS_OK;
}

/* 67-byte portable wire format: version, PIN/PUK attempts, two verifiers. */
static int auth_state(uint8_t state[67]) {
    size_t size;
    int r = piv_store_read(PIV_STORE_AUTH, state, 67, &size);
    if (r != PICOKEYS_OK) return r;
    if (size != 67 || state[0] != 1 || state[1] > 3 || state[2] > 3) return PICOKEYS_WRONG_DATA;
    return PICOKEYS_OK;
}

static int initialize(void) {
    uint8_t state[67] = {1, 3, 3};
    size_t size;
    int r = piv_store_read(PIV_STORE_AUTH, state, sizeof(state), &size);
    if (r == PICOKEYS_ERR_FILE_NOT_FOUND && piv_store_empty()) {
        const uint8_t pin[] = {'1','2','3','4','5','6',0xFF,0xFF};
        const uint8_t puk[] = {'1','2','3','4','5','6','7','8'};
        pin_derive_verifier(CONST_BYTE_ARRAY(pin, 8), state + 3);
        pin_derive_verifier(CONST_BYTE_ARRAY(puk, 8), state + 35);
        uint8_t mgm[34] = {3, 24};
        memcpy(mgm + 2, default_mgm, 24);
        r = piv_store_write(PIV_STORE_MGM, mgm, sizeof(mgm));
        if (r == PICOKEYS_OK) r = piv_store_write(PIV_STORE_AUTH, state, sizeof(state));
        mbedtls_platform_zeroize(mgm, sizeof(mgm));
    } else if (r == PICOKEYS_OK) {
        r = auth_state(state);
    }
    mbedtls_platform_zeroize(state, sizeof(state));
    return r;
}

static int piv_select(app_t *app, uint8_t force) {
    (void)force;
    piv_unload();
    app->process_apdu = piv_process_apdu;
    app->unload = piv_unload;
    session_epoch = apdu_session_epoch();
    if (!cap_supported(CAP_PIV) || CLA(apdu) != 0) return PICOKEYS_ERR_FILE_NOT_FOUND;
    if (initialize() != PICOKEYS_OK) return PICOKEYS_WRONG_DATA;
    /* NIST 800-73 application property template, derived from upstream. */
    const uint8_t property[] = {
        0x4F,2,1,0, 0x79,9,0xA0,0,0,3,8,0,0,0x10,0,
        0x50,13,'P','i','c','o',' ','K','e','y','s',' ','P','I','V',
        0xAC,9,0x80,4,3,0x0A,0x0C,0x11,0x06,1,0
    };
    response(0x61, property, sizeof(property));
    return PICOKEYS_OK;
}

INITIALIZER(piv_ctor) { register_app(piv_select, piv_aid); }

static bool valid_pin(const uint8_t *pin, bool puk) {
    size_t digits = 0;
    while (digits < 8 && pin[digits] >= '0' && pin[digits] <= '9') ++digits;
    if (digits < (puk ? 8u : 6u)) return false;
    for (size_t i = digits; i < 8; i++) if (pin[i] != 0xFF) return false;
    return true;
}

static int check_reference(uint8_t state[67], const uint8_t *pin, bool puk) {
    uint8_t *retries = state + (puk ? 2 : 1);
    if (!*retries) return status(0x6983);
    uint8_t verifier[32];
    pin_derive_verifier(CONST_BYTE_ARRAY(pin, 8), verifier);
    bool matches = mbedtls_ct_memcmp(verifier, state + (puk ? 35 : 3), 32) == 0;
    mbedtls_platform_zeroize(verifier, sizeof(verifier));
    if (!matches) --*retries;
    else *retries = 3;
    if (piv_store_write(PIV_STORE_AUTH, state, 67) != PICOKEYS_OK) return status(0x6581);
    return matches ? status(0x9000) : status((uint16_t)(0x63C0 | *retries));
}

static int pin_command(void) {
    uint8_t ins = INS(apdu), ref = P2(apdu);
    if ((ins == 0x20 && ref != 0x80) || (ins == 0x24 && ref != 0x80 && ref != 0x81) ||
        (ins == 0x2C && ref != 0x80)) return status(0x6A88);
    if (ins == 0x20 && P1(apdu) == 0xFF && apdu.nc == 0) {
        pin_verified = signature_pin_verified = false;
        clear_presence(); return SW_OK();
    }
    if (P1(apdu) != 0) return status(0x6A86);
    bool puk = ins == 0x2C || ref == 0x81;
    if (apdu.nc && (apdu.nc != (ins == 0x20 ? 8u : 16u) ||
                    !valid_pin(apdu.data, puk) ||
                    (ins != 0x20 && !valid_pin(apdu.data + 8, ins == 0x24 && puk)))) {
        pin_verified = signature_pin_verified = false;
        clear_presence(); return status(0x6A80);
    }
    if (ins != 0x20 && apdu.nc != 16) return status(0x6A80);
    uint8_t state[67];
    if (auth_state(state) != PICOKEYS_OK) return status(0x6581);
    int r;
    if (ins == 0x20 && apdu.nc == 0) {
        r = status(!state[1] ? 0x6983 : pin_verified ? 0x9000 : (uint16_t)(0x63C0 | state[1]));
    } else {
        pin_verified = signature_pin_verified = false;
        r = check_reference(state, apdu.data, puk);
        if (r != 0x9000 || ins != 0x20) clear_presence();
        if (r == 0x9000 && ins == 0x20) pin_verified = signature_pin_verified = true;
        if (r == 0x9000 && ins != 0x20) {
            pin_derive_verifier(CONST_BYTE_ARRAY(apdu.data + 8, 8), state + (ins == 0x24 && puk ? 35 : 3));
            state[ins == 0x24 && puk ? 2 : 1] = 3;
            r = status(piv_store_write(PIV_STORE_AUTH, state, sizeof(state)) == PICOKEYS_OK ? 0x9000 : 0x6581);
        }
    }
    mbedtls_platform_zeroize(state, sizeof(state));
    return r;
}

/* Upstream mgm_crypt, adapted to the isolated encrypted management record. */
static int mgm_crypt(uint8_t algo, const uint8_t *input, uint8_t *output, bool encrypt) {
    uint8_t key[34] = {0};
    size_t size;
    int r = piv_store_read(PIV_STORE_MGM, key, sizeof(key), &size);
    if (r != 0 || size != 34 || key[0] != algo ||
        key[1] != (algo == 3 || algo == 0x0A ? 24 : algo == 0x0C ? 32 : 0)) {
        mbedtls_platform_zeroize(key, sizeof(key)); return -1;
    }
    if (algo == 3) {
        mbedtls_des3_context ctx;
        mbedtls_des3_init(&ctx);
        r = encrypt ? mbedtls_des3_set3key_enc(&ctx, key + 2) : mbedtls_des3_set3key_dec(&ctx, key + 2);
        if (r == 0) r = mbedtls_des3_crypt_ecb(&ctx, input, output);
        mbedtls_des3_free(&ctx);
    } else {
        mbedtls_aes_context ctx;
        mbedtls_aes_init(&ctx);
        r = encrypt ? mbedtls_aes_setkey_enc(&ctx, key + 2, key[1] * 8u) :
                      mbedtls_aes_setkey_dec(&ctx, key + 2, key[1] * 8u);
        if (r == 0) r = mbedtls_aes_crypt_ecb(&ctx, encrypt ? MBEDTLS_AES_ENCRYPT : MBEDTLS_AES_DECRYPT, input, output);
        mbedtls_aes_free(&ctx);
    }
    mbedtls_platform_zeroize(key, sizeof(key));
    return r;
}

static int management_auth(const piv_tlv_t *items, size_t count) {
    uint8_t algo = P1(apdu);
    size_t length = algo == 3 ? 8 : 16;
    const piv_tlv_t *a80 = find(items, count, 0x80), *a81 = find(items, count, 0x81),
                    *a82 = find(items, count, 0x82);
    management_verified = false;
    if (algo != 3 && algo != 0x0A && algo != 0x0C) { clear_challenge(); return status(0x6A80); }
    if (count == 1 && ((a80 && !a80->size) || (a81 && !a81->size))) {
        clear_challenge();
        if (random_fill_buffer(BYTE_ARRAY(challenge, length)) != 0) return status(0x6400);
        uint8_t output[18] = {a80 ? 0x80 : 0x81, (uint8_t)length};
        if (a80 && mgm_crypt(algo, challenge, output + 2, true) != 0) {
            clear_challenge(); return status(0x6A80);
        }
        if (a81) {
            uint8_t unused[16];
            if (mgm_crypt(algo, challenge, unused, true) != 0) { clear_challenge(); return status(0x6A80); }
            mbedtls_platform_zeroize(unused, sizeof(unused));
            memcpy(output + 2, challenge, length);
        }
        challenge_kind = a80 ? 1 : 2;
        challenge_algo = algo;
        challenge_time = board_millis();
        response(0x7C, output, length + 2);
        return SW_OK();
    }
    bool current = challenge_algo == algo && (uint32_t)(board_millis() - challenge_time) < 30000u;
    if (count == 2 && a80 && a81 && a80->size == length && a81->size == length &&
        current && challenge_kind == 1 && mbedtls_ct_memcmp(challenge, a80->data, length) == 0) {
        clear_challenge();
        uint8_t output[18] = {0x82, (uint8_t)length};
        if (mgm_crypt(algo, a81->data, output + 2, true) != 0) return status(0x6400);
        response(0x7C, output, length + 2);
        management_verified = true;
        return SW_OK();
    }
    if (count == 1 && a82 && a82->size == length && current && challenge_kind == 2) {
        uint8_t output[16] = {0};
        bool matches = mgm_crypt(algo, a82->data, output, false) == 0 &&
                       mbedtls_ct_memcmp(output, challenge, length) == 0;
        mbedtls_platform_zeroize(output, sizeof(output));
        clear_challenge();
        management_verified = matches;
        return status(matches ? 0x9000 : 0x6984);
    }
    clear_challenge();
    return status(0x6984);
}

static int load_key(uint8_t slot, mbedtls_ecp_keypair *key) {
    const piv_slot_t *info = slot_for_ref(slot);
    if (!info) return PICOKEYS_ERR_FILE_NOT_FOUND;
    uint8_t scalar[32]; size_t size;
    int r = piv_store_read(info->key_id, scalar, sizeof(scalar), &size);
    if (r == 0 && size != 32) r = PICOKEYS_WRONG_DATA;
    if (r == 0) r = mbedtls_ecp_group_load(&key->grp, MBEDTLS_ECP_DP_SECP256R1);
    if (r == 0) r = mbedtls_mpi_read_binary(&key->d, scalar, sizeof(scalar));
    if (r == 0) r = mbedtls_ecp_check_privkey(&key->grp, &key->d);
    if (r == 0) r = mbedtls_ecp_mul(&key->grp, &key->Q, &key->d, &key->grp.G, random_fill_iterator, NULL);
    mbedtls_platform_zeroize(scalar, sizeof(scalar));
    return r;
}

static int generate(void) {
    if (!management_verified) return status(0x6982);
    if (!piv_device_ready()) return status(0x6581);
    const piv_slot_t *slot = slot_for_ref(P2(apdu));
    if (P1(apdu) != 0 || !slot) return status(0x6A86);
    piv_tlv_t items[3]; size_t count;
    if (!template_fields(0xAC, items, &count, 3)) return status(0x6A80);
    const piv_tlv_t *algo = find(items, count, 0x80);
    if (!algo || algo->size != 1 || algo->data[0] != 0x11) return status(0x6A80);
    for (size_t i = 0; i < count; i++) {
        if (items[i].tag == 0x80) continue;
        if ((items[i].tag != 0xAA && items[i].tag != 0xAB) || items[i].size != 1 ||
            (items[i].data[0] != 0 && items[i].data[0] !=
             (items[i].tag == 0xAA ? slot->pin_policy : touch_policy(slot->reference)))) return status(0x6A80);
    }
    mbedtls_ecdsa_context key;
    mbedtls_ecdsa_init(&key);
    int r = mbedtls_ecdsa_genkey(&key, MBEDTLS_ECP_DP_SECP256R1, random_fill_iterator, NULL);
    uint8_t scalar[32] = {0};
    if (r == 0) r = mbedtls_mpi_write_binary(&key.d, scalar, sizeof(scalar));
    size_t length;
    if (r == 0) r = mbedtls_ecp_point_write_binary(&key.grp, &key.Q, MBEDTLS_ECP_PF_UNCOMPRESSED,
                                                 &length, res_APDU + 5, 65);
    if (r == 0) r = piv_store_write(slot->key_id, scalar, sizeof(scalar));
    mbedtls_platform_zeroize(scalar, sizeof(scalar));
    mbedtls_ecdsa_free(&key);
    if (r != 0) return status(0x6581);
    clear_presence();
    pin_verified = signature_pin_verified = false;
    memcpy(res_APDU, "\x7F\x49\x43\x86\x41", 5);
    res_APDU_size = 70;
    return SW_OK();
}

static int authenticate(void) {
    bool signature_authorized = signature_pin_verified;
    if (P2(apdu) == 0x9C) signature_pin_verified = false;
    piv_tlv_t items[3]; size_t count;
    if (!template_fields(0x7C, items, &count, 3) || !count) return status(0x6A80);
    if (P2(apdu) == 0x9B) return management_auth(items, count);
    clear_challenge();
    const piv_slot_t *slot = slot_for_ref(P2(apdu));
    if (P1(apdu) != 0x11 || !slot) return status(0x6A86);
    if (!piv_device_ready()) return status(0x6581);
    if ((slot->pin_policy == 2 && !pin_verified) ||
        (slot->pin_policy == 3 && !signature_authorized)) return status(0x6982);
    bool ecdh = slot->reference == 0x9D;
    const piv_tlv_t *operation = find(items, count, ecdh ? 0x85 : 0x81);
    const piv_tlv_t *out = find(items, count, 0x82);
    if (!operation || (out && out->size) || count != (out ? 2u : 1u) ||
        operation->size != (ecdh ? 65u : 32u)) return status(0x6A80);
    mbedtls_ecdsa_context key;
    mbedtls_ecdsa_init(&key);
    int r = load_key(P2(apdu), &key);
    if (r != 0) { mbedtls_ecdsa_free(&key); return status(0x6A88); }
    mbedtls_ecp_point peer;
    mbedtls_mpi secret;
    mbedtls_ecp_point_init(&peer); mbedtls_mpi_init(&secret);
    if (ecdh) {
        r = operation->data[0] == 4 ? mbedtls_ecp_point_read_binary(&key.grp, &peer,
                                            operation->data, operation->size) : -1;
        if (r == 0) r = mbedtls_ecp_check_pubkey(&key.grp, &peer);
    }
    bool strict = strict_mode();
    uint32_t epoch = session_epoch;
    if (r == 0 && piv_policy_needs_touch(&presence_policy, slot->reference, strict,
                                        picokey_millis64(), epoch)) {
        piv_device_event(PIV_LED_TOUCH, 0);
        uint64_t confirmed_at = 0;
        int presence = piv_wait_for_presence(epoch, &confirmed_at);
        if (presence || epoch != apdu_session_epoch()) {
            clear_presence();
            mbedtls_ecdsa_free(&key);
            mbedtls_mpi_free(&secret); mbedtls_ecp_point_free(&peer);
            return status(0x6985);
        }
        piv_policy_touched(&presence_policy, slot->reference, strict, confirmed_at, epoch);
        if (presence_policy.valid) piv_device_cache(presence_policy.started, epoch);
    }
    piv_device_event(PIV_LED_PROCESSING, 0);
    size_t length = 0;
    if (r == 0 && epoch != apdu_session_epoch()) r = -1;
    if (r == 0 && !ecdh) {
        r = mbedtls_ecdsa_write_signature(&key, MBEDTLS_MD_SHA256, operation->data,
               operation->size, res_APDU + 4, MBEDTLS_ECDSA_MAX_LEN, &length,
               random_fill_iterator, NULL);
    } else if (r == 0) {
        r = mbedtls_ecdh_compute_shared(&key.grp, &secret, &peer, &key.d,
                                       random_fill_iterator, NULL);
        if (r == 0) r = mbedtls_mpi_write_binary(&secret, res_APDU + 4, 32);
        length = 32;
    }
    mbedtls_mpi_free(&secret); mbedtls_ecp_point_free(&peer);
    mbedtls_ecdsa_free(&key);
    if (r != 0) return status(0x6A80);
    res_APDU[0] = 0x7C; res_APDU[1] = (uint8_t)(length + 2);
    res_APDU[2] = 0x82; res_APDU[3] = (uint8_t)length;
    res_APDU_size = (uint16_t)(length + 4);
    return SW_OK();
}

static int object_id(uint32_t object) {
    for (size_t i = 0; i < sizeof(slots) / sizeof(slots[0]); i++) {
        if (slots[i].object == object) return slots[i].cert_id;
    }
    switch (object) {
    case 0x5FC102: return PIV_STORE_CHUID;
    case 0x5FC107: return PIV_STORE_CCC;
    default: return -1;
    }
}

static bool certificate_matches(uint8_t slot, const uint8_t *object, size_t size) {
    piv_tlv_t items[3]; size_t count;
    if (!fields(object, size, items, &count, 3)) return false;
    const piv_tlv_t *der = find(items, count, 0x70), *info = find(items, count, 0x71),
                    *edc = find(items, count, 0xFE);
    if (!der || !der->size || !info || info->size != 1 || info->data[0] ||
        (edc && edc->size) || count != (edc ? 3u : 2u)) return false;
    mbedtls_x509_crt crt;
    mbedtls_x509_crt_init(&crt);
    mbedtls_ecp_keypair key;
    mbedtls_ecp_keypair_init(&key);
    int r = mbedtls_x509_crt_parse_der(&crt, der->data, der->size);
    bool matches = r == 0 && crt.raw.len == der->size && mbedtls_pk_can_do(&crt.pk, MBEDTLS_PK_ECKEY) &&
                   load_key(slot, &key) == 0;
    if (matches) {
        mbedtls_ecp_keypair *pub = mbedtls_pk_ec(crt.pk);
        matches = pub->grp.id == MBEDTLS_ECP_DP_SECP256R1 && mbedtls_ecp_point_cmp(&pub->Q, &key.Q) == 0;
    }
    mbedtls_ecp_keypair_free(&key); mbedtls_x509_crt_free(&crt);
    return matches;
}

static size_t default_object(uint8_t id, uint8_t *output) {
    if (id == PIV_STORE_CHUID) {
        const uint8_t chuid[] = {0x30,0x19,0xD4,0xE7,0x39,0xDA,0x73,0x9C,0xED,0x39,0xCE,0x73,
            0x9D,0x83,0x68,0x58,0x21,0x08,0x42,0x10,0x84,0x21,0xC8,0x42,0x10,0xC3,0xEB,
            0x34,0x10,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
            0x35,8,'2','0','9','9','1','2','3','1',0x3E,0,0xFE,0};
        memcpy(output, chuid, sizeof(chuid));
        memcpy(output + 29, pico_serial_hash, 16);
        return sizeof(chuid);
    }
    const uint8_t ccc[] = {0xF0,0x15,0xA0,0,0,1,0x16,0xFF,2,
        0,0,0,0,0,0,0,0,0,0,0,0,0,0,
        0xF1,1,0x21,0xF2,1,0x21,0xF3,0,0xF4,1,0,0xF5,1,0x10,
        0xF6,0,0xF7,0,0xFA,0,0xFB,0,0xFC,0,0xFD,0,0xFE,0};
    memcpy(output, ccc, sizeof(ccc));
    memcpy(output + 9, pico_serial_hash, 14);
    return sizeof(ccc);
}

static int data_command(void) {
    if (P1(apdu) != 0x3F || P2(apdu) != 0xFF) return status(0x6A86);
    bool put = INS(apdu) == 0xDB;
    if (put && !management_verified) return status(0x6982);
    piv_tlv_t items[2]; size_t count;
    if (!fields(apdu.data, apdu.nc, items, &count, 2)) return status(0x6A80);
    const piv_tlv_t *tag = find(items, count, 0x5C), *value = find(items, count, 0x53);
    if (!tag || !tag->size || tag->size > 3 || count != (put ? 2u : 1u) || (put && !value)) return status(0x6A80);
    uint32_t object = 0;
    for (size_t i = 0; i < tag->size; i++) object = (object << 8) | tag->data[i];
    if (object == 0x7E && !put) {
        const uint8_t discovery[] = {0x4F,0x0B,0xA0,0,0,3,8,0,0,0x10,0,1,0,0x5F,0x2F,2,0x40,0x10};
        response(0x7E, discovery, sizeof(discovery)); return SW_OK();
    }
    int index = object_id(object);
    if (index < 0) return status(0x6A82);
    unsigned int id = (unsigned int)index;
    const piv_slot_t *slot = slot_for_cert(id);
    if (put) {
        if (value->size > PIV_OBJECT_MAX) return status(0x6700);
        if (slot && value->size &&
            !certificate_matches(slot->reference, value->data, value->size)) return status(0x6A80);
        if (!slot && value->size) {
            piv_tlv_t entries[16]; size_t n;
            if (!fields(value->data, value->size, entries, &n, 16)) return status(0x6A80);
        }
        return status(piv_store_write((uint8_t)id, value->data, value->size) == 0 ? 0x9000 : 0x6581);
    }
    size_t size;
    int r = piv_store_read((uint8_t)id, res_APDU + 4, PIV_OBJECT_MAX, &size);
    if (r == PICOKEYS_ERR_FILE_NOT_FOUND && (id == PIV_STORE_CHUID || id == PIV_STORE_CCC)) {
        size = default_object((uint8_t)id, res_APDU + 4); r = 0;
    }
    if (r == PICOKEYS_ERR_FILE_NOT_FOUND || (r == 0 && !size)) return status(0x6A82);
    if (r != 0) return status(0x6581);
    if (slot && !certificate_matches(slot->reference, res_APDU + 4, size)) return status(0x6A82);
    response(0x53, res_APDU + 4, size);
    return SW_OK();
}

static int set_management_key(void) {
    if (!management_verified) return status(0x6982);
    if (P1(apdu) != 0xFF || P2(apdu) != 0xFF || apdu.nc < 3 || apdu.data[1] != 0x9B) return status(0x6A80);
    uint8_t algo = apdu.data[0], length = apdu.data[2];
    if ((algo != 3 && algo != 0x0A && algo != 0x0C) ||
        length != (algo == 0x0C ? 32 : 24) || apdu.nc != (uint32_t)(3 + length)) return status(0x6A80);
    uint8_t key[34] = {algo, length};
    memcpy(key + 2, apdu.data + 3, length);
    int r = piv_store_write(PIV_STORE_MGM, key, sizeof(key));
    mbedtls_platform_zeroize(key, sizeof(key));
    management_verified = false;
    return status(r == 0 ? 0x9000 : 0x6581);
}

static int metadata(void) {
    if (P1(apdu) || apdu.nc) return status(0x6A86);
    if (!piv_device_ready()) return status(0x6581);
    const piv_slot_t *slot = slot_for_ref(P2(apdu));
    if (!slot) return status(0x6A88);
    mbedtls_ecp_keypair key;
    mbedtls_ecp_keypair_init(&key);
    int r = load_key(slot->reference, &key);
    size_t length = 0;
    if (r == 0) r = mbedtls_ecp_point_write_binary(&key.grp, &key.Q,
                         MBEDTLS_ECP_PF_UNCOMPRESSED, &length, res_APDU + 14, 65);
    mbedtls_ecp_keypair_free(&key);
    if (r != 0) return status(0x6A88);
    const uint8_t header[] = {1,1,0x11, 2,2,slot->pin_policy,touch_policy(slot->reference),
                             3,1,1, 4,67,0x86,65};
    memcpy(res_APDU, header, sizeof(header));
    res_APDU_size = (uint16_t)(sizeof(header) + length);
    return SW_OK();
}

static int settings_command(void) {
    if (P2(apdu) || P1(apdu) > 1) return status(0x6A86);
    if (P1(apdu) == 0) {
        if (apdu.nc) return status(0x6A80);
        if (piv_device_settings(res_APDU) != PICOKEYS_OK) return status(0x6581);
        res_APDU_size = PIV_SETTINGS_SIZE;
        return SW_OK();
    }
    if (!management_verified) return status(0x6982);
    if (!piv_device_validate(apdu.data, apdu.nc)) return status(0x6A80);
    uint8_t candidate[PIV_SETTINGS_SIZE];
    memcpy(candidate, apdu.data, sizeof(candidate));
    piv_device_event(PIV_LED_TOUCH, 0);
    if (piv_wait_for_presence(session_epoch, NULL) || session_epoch != apdu_session_epoch()) {
        clear_presence(); return status(0x6985);
    }
    piv_device_event(PIV_LED_PROCESSING, 0);
    int r = piv_device_configure(candidate, sizeof(candidate));
    piv_unload();
    return status(r == PICOKEYS_OK ? 0x9000 : 0x6581);
}

int piv_process_apdu(void) {
    if (!cap_supported(CAP_PIV)) { piv_unload(); return status(0x6A82); }
    if (session_epoch != apdu_session_epoch()) {
        piv_unload(); session_epoch = apdu_session_epoch();
    }
    uint8_t state[67];
    int ready = auth_state(state);
    mbedtls_platform_zeroize(state, sizeof(state));
    if (ready != 0) { piv_unload(); return status(0x6581); }
    if (CLA(apdu) != 0) { piv_unload(); return status(0x6E00); }
    if (INS(apdu) != 0x87) clear_challenge();
    int r;
    switch (INS(apdu)) {
    case 0x20: case 0x24: case 0x2C: r = pin_command(); break;
    case 0xCB: case 0xDB: r = data_command(); break;
    case 0x47: r = generate(); break;
    case 0x87: r = authenticate(); break;
    case 0xFF: r = set_management_key(); break;
    case 0xF7: r = metadata(); break;
    case 0xE0: r = settings_command(); break;
    case 0xFD: /* Provisioning-tool compatibility; no private YubiKey AID. */
        if (P1(apdu) || P2(apdu) || apdu.nc) { r = status(0x6A86); break; }
        memcpy(res_APDU, "\x05\x07\x00", 3); res_APDU_size = 3; r = SW_OK(); break;
    case 0xF8:
        if (P1(apdu) || P2(apdu) || apdu.nc) { r = status(0x6A86); break; }
        memcpy(res_APDU, pico_serial.id, 4); res_APDU[0] &= 0x7F; res_APDU_size = 4; r = SW_OK(); break;
    default: r = status(0x6D00); break;
    }
    /* Malformed/failed authentication never retains an earlier admin latch. */
    if (INS(apdu) == 0x87 && r != 0x9000) {
        management_verified = false;
        clear_challenge();
    }
    if (session_epoch != apdu_session_epoch()) {
        piv_unload(); res_APDU_size = 0;
        return status((INS(apdu) == 0x87 && P2(apdu) != 0x9B) ||
                      (INS(apdu) == 0xE0 && P1(apdu) == 1) ? 0x6985 : 0x6982);
    }
    bool authentication = INS(apdu) == 0x20 || (INS(apdu) == 0x87 && P2(apdu) == 0x9B);
    bool result_event = ((!authentication && INS(apdu) == 0x87) || INS(apdu) == 0x47 || INS(apdu) == 0xFF ||
                         (INS(apdu) == 0xE0 && P1(apdu) == 1) ||
                         ((INS(apdu) == 0x24 || INS(apdu) == 0x2C) && apdu.nc) ||
                         (authentication && r != 0x9000));
    if (result_event) piv_device_event(r == 0x9000 ? PIV_LED_SUCCESS : PIV_LED_FAILURE, 0);
    return r;
}
