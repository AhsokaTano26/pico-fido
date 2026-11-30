#include <assert.h>
#include <stdio.h>
#include "picokeys.h"
#include "led/led.h"
#include "neopixel.h"
test_phy_data_t phy_data;
static uint32_t output;
static void *context;
extern led_driver_t led_driver_neopixel;
tNeopixelContext *neopixel_Init(uint32_t pixels, int pin) {
    assert(pixels == 1 && pin == 21); return &context;
}
bool neopixel_SetPixel(tNeopixelContext ctx, tNeopixel *pixel, uint32_t count) {
    assert(ctx == &context && count == 1 && pixel->index == 0);
    output = pixel->rgb; return true;
}
int main(void) {
    led_driver_neopixel.init();
    assert(led_driver_neopixel.set_rgb != NULL);
    phy_data.led_brightness_present = true; phy_data.led_brightness = 0;
    led_driver_neopixel.set_rgb(0x123456, 128); assert(output == 0x091A2B);
    phy_data.led_order = PHY_LED_ORDER_GRB;
    led_driver_neopixel.set_rgb(0x123456, 128); assert(output == 0x1A092B);
    phy_data.led_order = PHY_LED_ORDER_RGB;
    led_driver_neopixel.set_rgb(0xFF0000, 1); assert(output == 0x010000);
    led_driver_neopixel.set_rgb(0xFFFFFF, 255); assert(output == 0xFFFFFF);
    led_driver_neopixel.set_rgb(0xFFFFFF, 0); assert(output == 0);
    puts("PASS: NeoPixel explicit RGB, brightness, minimum cue and color order");
}
