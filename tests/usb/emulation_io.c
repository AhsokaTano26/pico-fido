/* Replace only the OS/socket hardware edges for real USB-driver tests. */
#include "picokeys.h"
#include "emulation.h"
#include "apdu.h"
#include "io.h"
#include <assert.h>
pthread_t hcore0,hcore1;
uint8_t emul_rx[USB_BUFFER_SIZE],emul_tx[USB_BUFFER_SIZE];
uint16_t emul_rx_size,emul_tx_size;
static uint8_t hid_bytes[4096],vendor_bytes[8192];
static size_t hid_size,vendor_size;
static bool hid_blocked;
void usb_test_hid_block(bool blocked) { hid_blocked=blocked; }
void usb_test_clear_io(void) { hid_size=vendor_size=0; }
const uint8_t *usb_test_hid(size_t *size) { *size=hid_size;return hid_bytes; }
const uint8_t *usb_test_vendor(size_t *size) { *size=vendor_size;return vendor_bytes; }
int emul_init(const char *host,uint16_t port) { (void)host;(void)port;return 0; }
void emul_task(void) { }
uint16_t emul_read(uint8_t itf) { (void)itf;return 0; }
uint16_t driver_write_emul(uint8_t itf,const_byte_array_t data) {
    (void)itf;assert(data.len<=sizeof(emul_tx));memcpy(emul_tx,data.data,data.len);return (uint16_t)data.len;
}
uint32_t tud_vendor_n_write(uint8_t itf,const uint8_t *data,uint32_t size) {
    (void)itf;assert(vendor_size+size<=sizeof(vendor_bytes));memcpy(vendor_bytes+vendor_size,data,size);vendor_size+=size;return size;
}
bool tud_hid_n_report(uint8_t itf,uint8_t id,const uint8_t *data,uint32_t size) {
    if(hid_blocked)return false;
    (void)itf;(void)id;assert(hid_size+size<=sizeof(hid_bytes));memcpy(hid_bytes+hid_size,data,size);hid_size+=size;return true;
}
void driver_exec_finished_cont_emul(uint8_t itf,uint16_t size,uint16_t offset) {
    driver_write_emul(itf,CONST_BYTE_ARRAY(apdu.rdata+offset,size));
}
