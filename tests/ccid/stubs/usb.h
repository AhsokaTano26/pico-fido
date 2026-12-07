#pragma once
#include "picokeys.h"
#define USB_BUFFER_SIZE 2048u
typedef struct { uint8_t buffer[USB_BUFFER_SIZE]; uint16_t r_ptr,w_ptr; } usb_buffer_t;
#define ITF_INVALID 255
extern uint8_t ITF_SC_CCID,ITF_SC_WCID,ITF_CCID,ITF_WCID,ITF_SC_TOTAL;
extern uint8_t ITF_HID_CTAP;
void driver_exec_finished_cont_hid(uint8_t itf,uint16_t size,uint16_t offset);
extern int usb_to_card_q,card_to_usb_q;
extern volatile uint16_t finished_data_size;
#define EV_CMD_AVAILABLE 4
#define EV_VERIFY_CMD_AVAILABLE 2
#define EV_MODIFY_CMD_AVAILABLE 1
#define EV_EXIT 8
#define EV_EXEC_FINISHED 8
bool picokey_transport_usb_begin(void);
void picokey_transport_usb_end(void);
void picokey_transport_usb_request(void);
bool picokey_transport_busy(void);
void usb_set_timeout_counter(uint8_t itf,uint32_t value);
int card_status(uint8_t itf);
void card_init_core1(void);
void timeout_stop(void);
void queue_remove_blocking(int *q,uint32_t *v);
void queue_add_blocking(int *q,uint32_t *v);
void driver_exec_finished_ccid(uint8_t itf,uint16_t size);
void driver_exec_finished_cont_ccid(uint8_t itf,uint16_t size,uint16_t offset);

bool hid_transport_idle(void);

bool card_start(uint8_t itf,void *(*worker)(void *));
bool usb_send_command(uint32_t epoch);
