/* Single-owner device settings. SPDX-License-Identifier: AGPL-3.0-or-later */
#ifndef PIV_DEVICE_H
#define PIV_DEVICE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "led/led.h"
#define PIV_SETTINGS_SIZE 52u
enum { PIV_LED_IDLE, PIV_LED_TOUCH, PIV_LED_PROCESSING, PIV_LED_SUCCESS,
       PIV_LED_FAILURE, PIV_LED_CACHE, PIV_LED_PAIRING, PIV_LED_COUNT };
void piv_device_init(void);
void picokey_device_config_init(void);
bool piv_device_validate(const uint8_t *wire, size_t size);
int piv_device_settings(uint8_t wire[PIV_SETTINGS_SIZE]);
int piv_device_configure(const uint8_t *wire, size_t size);
bool piv_device_ready(void);
bool piv_device_strict(void);
void piv_device_event(unsigned int event, uint32_t duration_ms);
void piv_device_cache(uint32_t started, uint32_t epoch);
void piv_device_cache_clear(void);
#endif
