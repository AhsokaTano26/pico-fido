/* Hardware/clock doubles drive the production button.c and its public API.
 * Regressions: accepting pre-held inputs, startup pulses, bouncing releases,
 * cross-input releases, failed GPIO setup, and TTP223 triggering BOOT actions.
 */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "picokeys.h"
#include "button.h"
#include "button_config.h"
#include "driver/gpio.h"
#include "driver/touch_sensor.h"
#include "led/led.h"
#include "signal.h"
#include "usb.h"

test_phy_data_t phy_data;
int usb_to_card_q;
static uint32_t now, led_mode = MODE_MOUNTED;
static int levels[49], gpio_calls, touch_calls, errors;
static int gpio_result = ESP_OK;
static gpio_config_t configured;
static uint32_t touch_values[15];
static uint32_t events[16];
static size_t event_count;
static unsigned completed, callbacks;

uint32_t board_millis(void) { return now; }
bool is_busy(void) { return false; }
int gpio_get_level(gpio_num_t gpio) { assert(gpio >= 0 && gpio < 49); return levels[gpio]; }
esp_err_t gpio_config(const gpio_config_t *config) { configured = *config; ++gpio_calls; return gpio_result; }
esp_err_t touch_pad_init(void) { ++touch_calls; return ESP_OK; }
esp_err_t touch_pad_config(touch_pad_t pad) { (void)pad; return ESP_OK; }
esp_err_t touch_pad_set_fsm_mode(int mode) { (void)mode; return ESP_OK; }
esp_err_t touch_pad_fsm_start(void) { return ESP_OK; }
esp_err_t touch_pad_deinit(void) { return ESP_OK; }
esp_err_t touch_pad_read_raw_data(touch_pad_t pad, uint32_t *value) { *value = touch_values[pad]; return ESP_OK; }
void test_log_error(void) { ++errors; }
const char *esp_err_to_name(int error) { (void)error; return "test GPIO failure"; }
uint32_t led_get_mode(void) { return led_mode; }
void led_set_mode(uint32_t mode) { led_mode = mode; }
bool queue_try_add(int *queue, const uint32_t *value) {
    assert(queue == &usb_to_card_q && event_count < 16);
    events[event_count++] = *value;
    return true;
}
int signal_emit(signal_code_t code) { if (code == SIGNAL_USER_PRESENCE_COMPLETED) ++completed; return 0; }
int signal_emit_param(signal_code_t code, void *data) {
    assert(code == SIGNAL_USER_PRESENCE_REQUEST);
    assert(((signal_user_presence_request_data_t *)data)->timeout > 0);
    return 0;
}
static int button_callback(uint8_t count) { callbacks += count; return 0; }
static void set_ttp(bool pressed) { levels[7] = pressed ? BUTTON_TTP223_ACTIVE_LEVEL : !BUTTON_TTP223_ACTIVE_LEVEL; }
static void advance(unsigned milliseconds) {
    assert(milliseconds % 10 == 0);
    for (unsigned elapsed = 0; elapsed < milliseconds; elapsed += 10) { now += 10; button_task(); }
}
static void prepare(bool settle) {
    levels[0] = 1;
    set_ttp(false);
    for (size_t i = 0; i < 15; ++i) touch_values[i] = 1000;
    button_init();
    if (settle) advance(1200);
}
static void expect_event(uint32_t value) {
    assert(event_count == 1 && events[0] == value);
    assert(!is_req_button_pending() && led_mode == MODE_MOUNTED);
    assert(completed == (value == EV_BUTTON_PRESSED ? 1u : 0u));
}
static void touch_and_release(void) { set_ttp(true); advance(100); set_ttp(false); advance(100); }

static void test_gpio_init(void) {
    prepare(true);
    assert(gpio_calls == 1 && touch_calls == 0);
    assert(configured.pin_bit_mask == (UINT64_C(1) << 7));
    assert(configured.mode == GPIO_MODE_INPUT && configured.intr_type == GPIO_INTR_DISABLE);
    assert(configured.pull_down_en == (BUTTON_TTP223_ACTIVE_LEVEL == 1));
    assert(configured.pull_up_en == (BUTTON_TTP223_ACTIVE_LEVEL == 0));
}
static void test_touch_release(void) {
    prepare(true); button_wait_start_timeout(5); advance(100); assert(event_count == 0);
    set_ttp(true); advance(200); assert(event_count == 0 && is_req_button_pending());
    set_ttp(false); advance(100); expect_event(EV_BUTTON_PRESSED);
}
static void test_preheld(void) {
    prepare(true); set_ttp(true); advance(100); button_wait_start_timeout(5);
    set_ttp(false); advance(100); assert(event_count == 0);
    touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_preheld_before_debounce(void) {
    prepare(true); set_ttp(true); button_wait_start_timeout(5);
    button_wait_poll(); advance(100); set_ttp(false); advance(100); assert(event_count == 0);
    touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_preheld_release_bounce(void) {
    prepare(true); set_ttp(true); button_wait_start_timeout(5); advance(10);
    set_ttp(false); advance(10); set_ttp(true); advance(100);
    set_ttp(false); advance(100); assert(event_count == 0);
    touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_preheld_boot_release_bounce(void) {
    prepare(true); levels[0] = 0; button_wait_start_timeout(5); advance(10);
    levels[0] = 1; advance(10); levels[0] = 0; advance(100);
    levels[0] = 1; advance(100); assert(event_count == 0);
    levels[0] = 0; advance(100); levels[0] = 1; advance(100); expect_event(EV_BUTTON_PRESSED);
}
static void test_preheld_unsampled_release_bounce(void) {
    prepare(true); set_ttp(true); button_wait_start_timeout(5);
    ++now; set_ttp(false); button_wait_poll();
    ++now; set_ttp(true); advance(100); set_ttp(false); advance(100);
    assert(event_count == 0); touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_startup_release_bounce(void) {
    prepare(false); set_ttp(true); button_wait_start_timeout(5); advance(990);
    set_ttp(false); advance(10); set_ttp(true); advance(100);
    set_ttp(false); advance(100); assert(event_count == 0);
    touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_press_bounce(void) {
    prepare(true); button_wait_start_timeout(5);
    set_ttp(true); advance(10); set_ttp(false); advance(100); assert(event_count == 0);
    touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_release_bounce(void) {
    prepare(true); button_wait_start_timeout(5); set_ttp(true); advance(100);
    set_ttp(false); advance(10); set_ttp(true); advance(100); assert(event_count == 0);
    set_ttp(false); advance(100); expect_event(EV_BUTTON_PRESSED);
}
static void test_stuck_high_timeout(void) {
    prepare(true); button_wait_start_timeout(1); set_ttp(true); advance(1200);
    expect_event(EV_BUTTON_TIMEOUT);
}
static void test_late_press_before_deadline(void) {
    prepare(true); button_wait_start_timeout(30); advance(20000);
    touch_and_release(); expect_event(EV_BUTTON_TIMEOUT);
}
static button_event_t owned_result = BUTTON_EV_NONE;
static void capture_owned(button_event_t event) { owned_result = event; }
static void test_owned_late_press(void) {
    prepare(true); assert(button_wait_start_callback(30, capture_owned)); advance(20000);
    touch_and_release(); assert(owned_result == BUTTON_EV_PRESSED && event_count == 0);
    assert(!is_req_button_pending() && completed == 1);
}
static void test_timeout_wrap(void) {
    prepare(true); now = 0xFFFFFFF0u; button_wait_start_timeout(1);
    advance(100); assert(event_count == 0);
    advance(1000); expect_event(EV_BUTTON_TIMEOUT);
}
static void test_cancel(void) {
    prepare(true); button_wait_start_timeout(5); set_ttp(true); advance(100);
    cancel_button = true; button_task(); set_ttp(false); advance(100);
    expect_event(EV_BUTTON_CANCELLED);
}
static void test_startup_pulse(void) {
    prepare(false); button_wait_start_timeout(5); set_ttp(true); advance(600);
    set_ttp(false); advance(600); assert(event_count == 0);
    touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_high_across_startup(void) {
    prepare(false); set_ttp(true); button_wait_start_timeout(5); advance(1300);
    set_ttp(false); advance(100); assert(event_count == 0);
    touch_and_release(); expect_event(EV_BUTTON_PRESSED);
}
static void test_boot_fallback(void) {
    prepare(true); button_wait_start_timeout(5); levels[0] = 0; advance(100);
    assert(event_count == 0); levels[0] = 1; advance(100); expect_event(EV_BUTTON_PRESSED);
}
static void test_independent_inputs(void) {
    prepare(true); levels[0] = 0; advance(100); button_wait_start_timeout(5);
    set_ttp(true); advance(100); levels[0] = 1; advance(100); assert(event_count == 0);
    set_ttp(false); advance(100); expect_event(EV_BUTTON_PRESSED);
}
static void test_ttp_not_boot_action(void) {
    prepare(true); button_pressed_cb = button_callback; set_ttp(true); advance(2300);
    set_ttp(false); advance(1300); assert(button_pressed_duration == 0 && callbacks == 0);
    levels[0] = 0; advance(2300); assert(button_pressed_duration >= 2000);
}
static void test_gpio_failure(void) {
    gpio_result = ESP_FAIL; prepare(true); assert(errors > 0);
    button_wait_start_timeout(5); touch_and_release(); assert(event_count == 0);
    levels[0] = 0; advance(100); levels[0] = 1; advance(100); expect_event(EV_BUTTON_PRESSED);
}
static void test_led_conflict(void) {
    phy_data.led_gpio_present = true; phy_data.led_gpio = 7; prepare(true);
    assert(errors > 0 && gpio_calls == 0);
    button_wait_start_timeout(5); touch_and_release(); assert(event_count == 0);
    levels[0] = 0; advance(100); levels[0] = 1; advance(100); expect_event(EV_BUTTON_PRESSED);
}
static void test_native(void) {
    prepare(true); assert(touch_calls == 1 && gpio_calls == 0);
    button_wait_start_timeout(5); touch_values[7] = 1300; advance(100); assert(event_count == 0);
    touch_values[7] = 1000; advance(100); expect_event(EV_BUTTON_PRESSED);
}

int main(int argc, char **argv) {
    struct { const char *name; void (*run)(void); } cases[] = {
        {"init",test_gpio_init}, {"touch_release",test_touch_release}, {"preheld",test_preheld},
        {"preheld_before_debounce",test_preheld_before_debounce}, {"press_bounce",test_press_bounce},
        {"preheld_release_bounce",test_preheld_release_bounce},
        {"preheld_boot_release_bounce",test_preheld_boot_release_bounce},
        {"preheld_unsampled_release_bounce",test_preheld_unsampled_release_bounce},
        {"startup_release_bounce",test_startup_release_bounce},
        {"release_bounce",test_release_bounce}, {"stuck_high_timeout",test_stuck_high_timeout},
        {"cancel",test_cancel}, {"startup_pulse",test_startup_pulse}, {"high_across_startup",test_high_across_startup},
        {"boot_fallback",test_boot_fallback}, {"independent_inputs",test_independent_inputs},
        {"ttp_not_boot_action",test_ttp_not_boot_action}, {"gpio_failure",test_gpio_failure},
        {"led_conflict",test_led_conflict}, {"native",test_native},
        {"late_press_before_deadline",test_late_press_before_deadline},
        {"timeout_wrap",test_timeout_wrap},
        {"owned_late_press",test_owned_late_press},
    };
    assert(argc == 2);
    for (size_t i = 0; i < sizeof(cases)/sizeof(cases[0]); ++i) {
        if (strcmp(argv[1], cases[i].name) == 0) { cases[i].run(); printf("PASS %s\n",argv[1]); return 0; }
    }
    return 2;
}
