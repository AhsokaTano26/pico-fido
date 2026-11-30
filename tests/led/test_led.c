#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "picokeys.h"
#include "led/led.h"
#include "driver/gpio.h"
test_phy_data_t phy_data;
static uint32_t now;
static unsigned level, output_calls, reset_calls, pixel_inits;
static bool custom;
static uint32_t output_rgb;
static uint8_t output_brightness;
bool picokey_led_frame(uint32_t at, led_frame_t *frame) {
    (void)at;
    if (!custom) return false;
    *frame = (led_frame_t){ .rgb = 0x123456, .brightness = output_brightness, .priority = 6 };
    return true;
}
uint32_t board_millis(void) { return now; }
int gpio_reset_pin(unsigned pin) { assert(pin == 21); reset_calls++; return 0; }
int gpio_set_direction(unsigned pin, unsigned mode) {
    assert(pin == 21 && mode == GPIO_MODE_OUTPUT); output_calls++;
#ifdef PICOKEYS_ESP_GPIO_LED_PIN
    assert(level == !PICOKEYS_ESP_GPIO_LED_ACTIVE_LEVEL);
#endif
    return 0;
}
int gpio_set_level(unsigned pin, unsigned value) { assert(pin == 21 && value <= 1); level = value; return 0; }
static void pixel_init(void) { pixel_inits++; }
static void pixel_color(uint8_t c, uint32_t b, float p) { (void)c; (void)b; (void)p; }
static void pixel_rgb(uint32_t rgb, uint8_t brightness) { output_rgb = rgb; assert(brightness == output_brightness); }
led_driver_t led_driver_neopixel = { .init = pixel_init, .set_color = pixel_color, .set_rgb = pixel_rgb };
extern led_driver_t led_driver_pico;
int main(int argc, char **argv) {
    assert(argc == 2);
    if (!strcmp(argv[1], "persisted")) {
        phy_data.led_driver_present = true; phy_data.led_driver = PHY_LED_DRIVER_NEOPIXEL;
        phy_data.led_gpio_present = true; phy_data.led_gpio = 8;
    }
    led_init();
#ifdef PICOKEYS_ESP_GPIO_LED_PIN
    assert(led_driver == &led_driver_pico);
    assert(phy_data.led_driver == PHY_LED_DRIVER_PICO && phy_data.led_gpio == 21);
    assert(reset_calls == 1 && output_calls == 1 && pixel_inits == 0);
    unsigned on = PICOKEYS_ESP_GPIO_LED_ACTIVE_LEVEL, off = !on;
    assert(level == off);
    led_driver->set_color(LED_COLOR_GREEN, MAX_BTNESS, 1); assert(level == on);
    led_driver->set_color(LED_COLOR_OFF, MAX_BTNESS, 1); assert(level == off);
    led_driver->set_color(LED_COLOR_GREEN, 0, 1); assert(level == off);
    led_driver->set_color(LED_COLOR_GREEN, MAX_BTNESS, .4f); assert(level == off);
    led_driver->set_color(LED_COLOR_GREEN, MAX_BTNESS, .8f); assert(level == on);
    phy_data.led_brightness_present = true; phy_data.led_brightness = 0;
    led_driver->set_color(LED_COLOR_GREEN, MAX_BTNESS, 1); assert(level == off);
    phy_data.led_brightness = 7;
    led_driver->set_color(LED_COLOR_GREEN, MAX_BTNESS, 1); assert(level == on);
    phy_data.led_brightness_present = false; phy_data.led_brightness = 0;
    led_set_mode(MODE_BUTTON); now = 10; led_blinking_task(); assert(level == on);
    led_set_mode(MODE_MOUNTED); now = 20; led_blinking_task(); assert(level == off);
    led_blink_n_times(2, LED_COLOR_WHITE, 25, 25);
    now = 100; led_blinking_task(); assert(level == on);
    now = 126; led_blinking_task(); assert(level == off);
    now = 152; led_blinking_task(); assert(level == on);
    now = 178; led_blinking_task(); assert(level == off);
    led_off_all(); assert(level == off);
#else
    assert(led_driver == &led_driver_neopixel && pixel_inits == 1);
    assert(output_calls == 0 && reset_calls == 0);
#endif
    custom = true; output_brightness = 128;
    led_driver = &led_driver_neopixel;
    now += 1000; led_blinking_task(); assert(output_rgb == 0x123456);
#ifdef PICOKEYS_ESP_GPIO_LED_PIN
    led_driver = &led_driver_pico;
    phy_data.led_brightness_present = false;
    now += 10; led_blinking_task(); assert(level == on);
    phy_data.led_brightness_present = true; phy_data.led_brightness = 0;
    now += 10; led_blinking_task(); assert(level == on);
    output_brightness = 0;
    now += 10; led_blinking_task(); assert(level == off);
#endif
    printf("PASS LED %s\n", argv[1]);
}
