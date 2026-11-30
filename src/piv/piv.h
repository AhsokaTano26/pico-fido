/* PIV adapter for Pico FIDO. SPDX-License-Identifier: AGPL-3.0-or-later */
#ifndef PICO_FIDO_PIV_H
#define PICO_FIDO_PIV_H

#include "picokeys.h"
#include "apdu.h"

#define PIV_OBJECT_MAX 1800u
#define PIV_STORE_AUTH 0u
#define PIV_STORE_MGM 1u
#define PIV_STORE_KEY_A 2u
#define PIV_STORE_KEY_D 3u
#define PIV_STORE_CERT_A 4u
#define PIV_STORE_CERT_D 5u
#define PIV_STORE_CHUID 6u
#define PIV_STORE_CCC 7u
#define PIV_STORE_KEY_C 8u
#define PIV_STORE_CERT_C 9u
#define PIV_STORE_KEY_E 10u
#define PIV_STORE_CERT_E 11u
#define PIV_STORE_SETTINGS 12u
#define PIV_STORE_COUNT 13u

int piv_store_read(uint8_t id, uint8_t *data, size_t capacity, size_t *size);
int piv_store_write(uint8_t id, const uint8_t *data, size_t size);
bool piv_store_empty(void);
int piv_process_apdu(void);
int piv_wait_for_presence(uint32_t epoch, uint64_t *confirmed_at);

#endif
