#pragma once
#include <stdint.h>
#define GPIO_NUM_21 21
#define GPIO_MODE_OUTPUT 2
int gpio_reset_pin(unsigned pin);
int gpio_set_direction(unsigned pin, unsigned mode);
int gpio_set_level(unsigned pin, unsigned level);
