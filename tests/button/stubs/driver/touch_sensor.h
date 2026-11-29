#pragma once
#include "gpio.h"
typedef int touch_pad_t;
#define TOUCH_FSM_MODE_TIMER 1
esp_err_t touch_pad_init(void);
esp_err_t touch_pad_config(touch_pad_t pad);
esp_err_t touch_pad_set_fsm_mode(int mode);
esp_err_t touch_pad_fsm_start(void);
esp_err_t touch_pad_deinit(void);
esp_err_t touch_pad_read_raw_data(touch_pad_t pad, uint32_t *value);
