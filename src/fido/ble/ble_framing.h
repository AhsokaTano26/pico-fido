#ifndef FIDO_BLE_FRAMING_H
#define FIDO_BLE_FRAMING_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FIDO_BLE_PACKET_SIZE 20u
#define FIDO_BLE_MAX_REQUEST 1024u
#define FIDO_BLE_MAX_RESPONSE 2048u
#define FIDO_BLE_FRAGMENT_TIMEOUT_MS 1500u
#define FIDO_BLE_PING 0x81u
#define FIDO_BLE_KEEPALIVE 0x82u
#define FIDO_BLE_MSG 0x83u
#define FIDO_BLE_CANCEL 0xbeu
#define FIDO_BLE_ERROR 0xbfu

enum { BLE_FRAME_MORE = 0, BLE_FRAME_DONE = -1, BLE_FRAME_CANCEL = -2 };
typedef struct {
    uint8_t data[FIDO_BLE_MAX_REQUEST];
    uint16_t length, used;
    uint8_t command, sequence;
    bool active;
    uint32_t last_fragment_ms;
} fido_ble_rx_t;
/* Returns MORE, DONE, CANCEL, or a positive FIDO transport error. */
int fido_ble_rx_feed(fido_ble_rx_t *rx, const uint8_t *packet, size_t len, uint32_t now);
void fido_ble_rx_reset(fido_ble_rx_t *rx);
/* Encode a response fragment. offset/sequence are owned by the caller. */
size_t fido_ble_tx_fragment(uint8_t command, const uint8_t *data, size_t len,
                            size_t *offset, uint8_t *sequence, uint8_t out[FIDO_BLE_PACKET_SIZE]);
#endif
