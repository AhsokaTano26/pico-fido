#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    bool led_gpio_present;
    unsigned led_gpio;
    bool up_btn_present;
    uint32_t up_btn;
} test_phy_data_t;
extern test_phy_data_t phy_data;
bool is_busy(void);
