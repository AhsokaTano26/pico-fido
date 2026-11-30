/* SPDX-License-Identifier: AGPL-3.0-or-later */
#include "piv_device.h"
#include "picokeys.h"
#include "pico_time.h"
#include "presence.h"
#include "piv.h"
#include "apdu.h"
#include <stdatomic.h>
#include <string.h>

static const uint8_t defaults[PIV_SETTINGS_SIZE] = {
    1,0,0,
    0,0,0,0,0,3,232, 255,255,0,64,2,3,232, 0,0,255,64,0,3,232,
    0,255,0,64,0,3,232, 255,0,0,64,1,0,200, 128,0,255,16,2,5,220,
    0,255,255,64,1,3,32
};
typedef struct {
    uint8_t wire[PIV_SETTINGS_SIZE];
    bool initialized, ready, waiting, processing, cached;
    uint64_t touched;
    uint32_t epoch, success_at, success_for, failure_at, failure_for;
} device_state_t;
static device_state_t state;
static atomic_flag guard = ATOMIC_FLAG_INIT;
static void lock(void) { while (atomic_flag_test_and_set_explicit(&guard, memory_order_acquire)) { } }
static void unlock(void) { atomic_flag_clear_explicit(&guard, memory_order_release); }
static uint16_t period(const uint8_t *effect) { return (uint16_t)((effect[5] << 8) | effect[6]); }

bool piv_device_validate(const uint8_t *wire, size_t size) {
    if (!wire || size != PIV_SETTINGS_SIZE || wire[0] != 1 || wire[1] > 1 || wire[2] > 2) return false;
    for (unsigned int event = 0; event < PIV_LED_COUNT; ++event) {
        const uint8_t *effect = wire + 3 + event * 7;
        uint16_t ms = period(effect);
        if (effect[4] > 2 || ms < 100 || ms > 5000) return false;
        if (event == PIV_LED_TOUCH || event == PIV_LED_FAILURE) {
            uint8_t max = effect[0] > effect[1] ? effect[0] : effect[1];
            if (effect[2] > max) max = effect[2];
            if ((uint32_t)max * effect[3] < 128u) return false;
        }
    }
    return true;
}
static void publish(const uint8_t *wire, bool ready) {
    lock();
    memset(&state, 0, sizeof(state));
    memcpy(state.wire, wire, PIV_SETTINGS_SIZE);
    state.ready = ready; state.initialized = true;
    unlock();
}
void piv_device_init(void) {
    uint8_t wire[PIV_SETTINGS_SIZE]; size_t size = 0;
    int r = piv_store_read(PIV_STORE_SETTINGS, wire, sizeof(wire), &size);
    if (r == PICOKEYS_ERR_FILE_NOT_FOUND) publish(defaults, true);
    else if (r == PICOKEYS_OK && piv_device_validate(wire, size)) publish(wire, true);
    else publish(defaults, false);
}
void picokey_device_config_init(void) { piv_device_init(); }
bool piv_device_ready(void) { lock(); bool ready = state.ready; unlock(); return ready; }
bool piv_device_strict(void) { lock(); bool strict = state.wire[1] != 0; unlock(); return strict; }
int piv_device_settings(uint8_t wire[PIV_SETTINGS_SIZE]) {
    lock(); bool ready = state.ready;
    if (ready) memcpy(wire, state.wire, PIV_SETTINGS_SIZE);
    unlock(); return ready ? PICOKEYS_OK : PICOKEYS_WRONG_DATA;
}
int piv_device_configure(const uint8_t *wire, size_t size) {
    if (!piv_device_validate(wire, size)) return PICOKEYS_WRONG_DATA;
    uint8_t check[PIV_SETTINGS_SIZE]; size_t length = 0;
    int r = PICOKEYS_WRONG_DATA;
    /* A freshly authenticated settings write may repair both transaction
     * slots. Never erase the namespace: absence means legacy defaults. */
    for (unsigned int attempt = 0; attempt < 2; ++attempt) {
        r = piv_store_write(PIV_STORE_SETTINGS, wire, size);
        if (r != PICOKEYS_OK) break;
        r = piv_store_read(PIV_STORE_SETTINGS, check, sizeof(check), &length);
        if (r == PICOKEYS_OK && length == size && memcmp(wire, check, size) == 0) break;
        r = PICOKEYS_WRONG_DATA;
    }
    if (r == PICOKEYS_OK) publish(wire, true);
    else { lock(); state.ready = false; state.waiting = state.processing = state.cached = false; unlock(); }
    return r;
}
void piv_device_event(unsigned int event, uint32_t duration_ms) {
    uint32_t now = board_millis();
    lock();
    if (event == PIV_LED_TOUCH) state.waiting = true;
    else {
        state.waiting = false;
        state.processing = event == PIV_LED_PROCESSING;
        if (event == PIV_LED_SUCCESS) { state.success_at = now; state.success_for = duration_ms ? duration_ms : 150; }
        if (event == PIV_LED_FAILURE) {
            state.failure_at = now;
            const uint8_t *active = state.wire[2] == 2 ? state.wire : defaults;
            state.failure_for = duration_ms ? duration_ms : 3u * period(active + 3 + 7 * PIV_LED_FAILURE);
        }
    }
    unlock();
}
void piv_device_cache(uint64_t started, uint32_t epoch) {
    lock(); state.cached = true; state.touched = started; state.epoch = epoch; unlock();
}
void piv_device_cache_clear(void) { lock(); state.cached = false; unlock(); }
bool picokey_led_blink(uint8_t count, uint8_t color, uint32_t on_ms, uint32_t off_ms) {
    lock(); bool initialized = state.initialized; unlock();
    if (!initialized) return false;
    piv_device_event(color == LED_COLOR_RED ? PIV_LED_FAILURE : PIV_LED_SUCCESS,
                     (uint32_t)count * (on_ms + off_ms));
    return true;
}
bool picokey_led_frame(uint32_t now, led_frame_t *frame) {
    static led_frame_t previous;
    /* Never block the USB/LED task on a worker publishing a snapshot. */
    if (atomic_flag_test_and_set_explicit(&guard, memory_order_acquire)) {
        *frame = previous; return true;
    }
    device_state_t snapshot = state;
    unlock();
    if (!snapshot.initialized) return false;
    unsigned int event = PIV_LED_IDLE;
    uint32_t since = now, mode = led_get_mode();
    if (snapshot.waiting || mode == MODE_BUTTON) event = PIV_LED_TOUCH;
    else if (snapshot.failure_for && (uint32_t)(now - snapshot.failure_at) < snapshot.failure_for) {
        event = PIV_LED_FAILURE; since = now - snapshot.failure_at;
    } else if (snapshot.processing || mode == MODE_PROCESSING) event = PIV_LED_PROCESSING;
    else if (snapshot.success_for && (uint32_t)(now - snapshot.success_at) < snapshot.success_for) {
        event = PIV_LED_SUCCESS; since = now - snapshot.success_at;
    } else if (mode == MODE_BLE_PAIRING) event = PIV_LED_PAIRING;
    else if (snapshot.cached && snapshot.epoch == apdu_session_epoch() &&
             (uint64_t)(picokey_millis64() - snapshot.touched) < 15000u) {
        event = PIV_LED_CACHE; since = (uint32_t)(picokey_millis64() - snapshot.touched);
    }
    const uint8_t *effect = (snapshot.wire[2] == 2 ? snapshot.wire : defaults) + 3 + 7 * event;
    uint32_t ms = period(effect), phase = since % ms, intensity = 255;
    if (effect[4] == 1) intensity = phase < ms / 2 ? 255 : 0;
    else if (effect[4] == 2) intensity = phase * 510u / ms;
    if (intensity > 255) intensity = 510 - intensity;
    uint8_t brightness = effect[3];
    if (snapshot.wire[2] == 1) {
        if (event == PIV_LED_TOUCH || event == PIV_LED_FAILURE || event == PIV_LED_PAIRING) brightness = 16;
        else brightness = 0;
    }
    frame->rgb = ((uint32_t)effect[0] << 16) | ((uint32_t)effect[1] << 8) | effect[2];
    frame->brightness = (uint8_t)((brightness * intensity + 127u) / 255u);
    static const uint8_t priority[] = {0,6,4,3,5,1,2};
    frame->priority = priority[event];
    previous = *frame;
    return true;
}
