#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define WEAK __attribute__((weak))
#define PHY_LED_DRIVER_PICO 1
#define PHY_LED_DRIVER_NEOPIXEL 5
#define PHY_OPT_LED_STEADY 1
#define PHY_OPT_DIMM 2
enum { PHY_LED_ORDER_RGB, PHY_LED_ORDER_RBG, PHY_LED_ORDER_GRB,
       PHY_LED_ORDER_GBR, PHY_LED_ORDER_BRG, PHY_LED_ORDER_BGR };
typedef struct { bool led_driver_present, led_gpio_present, led_brightness_present; unsigned led_gpio, led_driver, led_brightness, led_order; uint32_t opts; } test_phy_data_t;
extern test_phy_data_t phy_data;
