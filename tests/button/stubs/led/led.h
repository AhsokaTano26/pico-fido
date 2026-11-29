#pragma once
#include <stdint.h>
#define MODE_MOUNTED 42u
#define MODE_BUTTON 43u
uint32_t led_get_mode(void);
void led_set_mode(uint32_t mode);
