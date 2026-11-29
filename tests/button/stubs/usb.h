#pragma once
#include <stdbool.h>
#include <stdint.h>
#define EV_BUTTON_TIMEOUT 16u
#define EV_BUTTON_PRESSED 32u
#define EV_BUTTON_CANCELLED 64u
extern int usb_to_card_q;
bool queue_try_add(int *queue, const uint32_t *value);
