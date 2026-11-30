#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include "piv_device.h"
#include "piv.h"

static uint32_t now, epoch = 7, mode = MODE_MOUNTED;
static uint8_t stored[52];
static bool exists;
static atomic_bool stop_reader;
static const uint8_t defaults[52] = {
    1,0,0,
    0,0,0,0,0,3,232, 255,255,0,64,2,3,232, 0,0,255,64,0,3,232,
    0,255,0,64,0,3,232, 255,0,0,64,1,0,200, 128,0,255,16,2,5,220,
    0,255,255,64,1,3,32
};
uint32_t board_millis(void) { return now; }
uint64_t picokey_millis64(void) { return now; }
uint32_t apdu_session_epoch(void) { return epoch; }
uint32_t led_get_mode(void) { return mode; }
int piv_store_read(uint8_t id, uint8_t *data, size_t cap, size_t *size) {
    assert(id == 12 && cap >= 52);
    if (!exists) return PICOKEYS_ERR_FILE_NOT_FOUND;
    memcpy(data, stored, 52); *size = 52; return 0;
}
int piv_store_write(uint8_t id, const uint8_t *data, size_t size) {
    assert(id == 12 && size == 52); memcpy(stored, data, 52); exists = true; return 0;
}
static led_frame_t frame(uint32_t at) {
    led_frame_t output = {0}; now = at;
    assert(picokey_led_frame(now, &output)); return output;
}
static void *read_snapshots(void *arg) {
    const uint8_t *other = arg;
    while (!atomic_load(&stop_reader)) {
        uint8_t wire[52]; assert(piv_device_settings(wire) == 0);
        assert(memcmp(wire, defaults, 52) == 0 || memcmp(wire, other, 52) == 0);
    }
    return NULL;
}
int main(void) {
    piv_device_init();
    uint8_t wire[52]; assert(piv_device_settings(wire) == 0);
    assert(memcmp(wire, defaults, 52) == 0 && !piv_device_strict());
    assert(frame(0).brightness == 0);
    piv_device_cache(0, 7);
    assert(frame(375).rgb == 0x8000FF && frame(375).brightness > 0);
    piv_device_event(PIV_LED_SUCCESS, 150);
    assert(frame(400).rgb == 0x00FF00);
    piv_device_event(PIV_LED_PROCESSING, 0);
    assert(frame(410).rgb == 0x0000FF);
    piv_device_event(PIV_LED_FAILURE, 0);
    assert(frame(420).rgb == 0xFF0000 && frame(420).brightness == 64);
    piv_device_event(PIV_LED_TOUCH, 0);
    assert(frame(670).rgb == 0xFFFF00 && frame(670).brightness > 0);
    piv_device_event(PIV_LED_PROCESSING, 0);
    assert(frame(680).rgb == 0xFF0000); // failure outranks active work
    assert(frame(1100).rgb == 0x0000FF);
    piv_device_event(PIV_LED_IDLE, 0);
    mode = MODE_BLE_PAIRING;
    assert(frame(1200).rgb == 0x00FFFF);
    mode = MODE_MOUNTED; ++epoch;
    assert(frame(1201).brightness == 0); // stale session cannot show cache
    memcpy(wire, defaults, 52); wire[2] = 1;
    assert(piv_device_configure(wire, 52) == 0);
    mode = MODE_BLE_PAIRING;
    assert(frame(1600).brightness > 0); // quiet must reveal an open pairing window
    mode = MODE_MOUNTED;
    piv_device_event(PIV_LED_SUCCESS, 150);
    assert(frame(1210).brightness == 0);
    piv_device_event(PIV_LED_TOUCH, 0);
    assert(frame(1460).brightness > 0 && frame(1460).brightness <= 16);
    wire[2] = 2; wire[10] = 0x12; wire[11] = 0x34; wire[12] = 0x56;
    assert(piv_device_configure(wire, 52) == 0);
    mode = MODE_BUTTON;
    assert(frame(1710).rgb == 0x123456);
    wire[13] = 0; assert(!piv_device_validate(wire, 52));
    assert(piv_device_configure(wire, 52) != 0);
    wire[13] = 64;
    mode = MODE_MOUNTED;
    memcpy(wire, defaults, 52); wire[36] = 0x13; wire[37] = 0x88;
    assert(piv_device_configure(wire, 52) == 0);
    now = 2000; piv_device_event(PIV_LED_FAILURE, 0);
    assert(frame(2601).brightness == 0); // normal profile always uses its own 200ms period
    wire[2] = 2; wire[10] = wire[11] = wire[12] = wire[13] = 1;
    assert(!piv_device_validate(wire, 52)); // nonzero values can still quantize to black
    memcpy(wire, defaults, 52); wire[2] = 2;
    wire[10] = 0x12; wire[11] = 0x34; wire[12] = 0x56;
    assert(piv_device_configure(defaults, 52) == 0);
    pthread_t reader; assert(pthread_create(&reader, NULL, read_snapshots, wire) == 0);
    for (unsigned int i = 0; i < 10000; ++i) {
        assert(piv_device_configure(i & 1 ? wire : defaults, 52) == 0);
    }
    atomic_store(&stop_reader, true); assert(pthread_join(reader, NULL) == 0);
    puts("PASS: settings codec, LED priority/profile/effects and concurrent snapshots");
}
