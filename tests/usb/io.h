#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
void usb_test_hid_block(bool blocked);
void usb_test_clear_io(void);
const uint8_t *usb_test_hid(size_t *size);
const uint8_t *usb_test_vendor(size_t *size);
