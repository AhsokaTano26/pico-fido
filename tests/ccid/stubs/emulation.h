#pragma once
#include <stdint.h>
uint32_t tud_vendor_n_available(uint8_t itf);
uint32_t tud_vendor_n_read(uint8_t itf,void *data,uint32_t size);
uint32_t tud_vendor_n_write(uint8_t itf,const void *data,uint32_t size);
void tud_vendor_n_write_flush(uint8_t itf);
void tud_vendor_tx_cb(uint8_t itf,uint32_t size);
