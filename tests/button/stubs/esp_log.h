#pragma once
void test_log_error(void);
#define ESP_LOGE(tag, ...) test_log_error()
const char *esp_err_to_name(int error);
