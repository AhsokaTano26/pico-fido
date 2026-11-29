#include "ble_framing.h"
#include <string.h>

void fido_ble_rx_reset(fido_ble_rx_t *rx) {
    memset(rx, 0, sizeof(*rx));
}

int fido_ble_rx_feed(fido_ble_rx_t *rx, const uint8_t *packet, size_t len, uint32_t now) {
    if (!packet || len == 0 || len > FIDO_BLE_PACKET_SIZE) {
        fido_ble_rx_reset(rx);
        return 0x03;
    }
    if (packet[0] == FIDO_BLE_CANCEL) {
        if (len != 3 || packet[1] || packet[2]) {
            return 0x03;
        }
        fido_ble_rx_reset(rx);
        return BLE_FRAME_CANCEL;
    }
    if (rx->active && (uint32_t)(now - rx->last_fragment_ms) >= FIDO_BLE_FRAGMENT_TIMEOUT_MS) {
        fido_ble_rx_reset(rx);
        return 0x05;
    }
    size_t header;
    if (packet[0] & 0x80) {
        if (rx->active) {
            return 0x06;
        }
        if (packet[0] != FIDO_BLE_PING && packet[0] != FIDO_BLE_MSG) {
            return 0x01;
        }
        if (len < 3) {
            return 0x03;
        }
        rx->length = ((uint16_t)packet[1] << 8) | packet[2];
        if (rx->length > sizeof(rx->data) || (packet[0] == FIDO_BLE_MSG && rx->length == 0)) {
            fido_ble_rx_reset(rx);
            return 0x03;
        }
        rx->command = packet[0];
        rx->used = rx->sequence = 0;
        rx->active = true;
        header = 3;
    } else {
        if (!rx->active || packet[0] != rx->sequence || rx->sequence >= 128) {
            fido_ble_rx_reset(rx);
            return 0x04;
        }
        rx->sequence++;
        header = 1;
    }
    size_t count = len - header;
    if (count > (size_t)(rx->length - rx->used) || (count == 0 && rx->length != 0)) {
        fido_ble_rx_reset(rx);
        return 0x03;
    }
    memcpy(rx->data + rx->used, packet + header, count);
    rx->used += count;
    rx->last_fragment_ms = now;
    if (rx->used == rx->length) {
        rx->active = false;
        return BLE_FRAME_DONE;
    }
    return BLE_FRAME_MORE;
}

size_t fido_ble_tx_fragment(uint8_t command, const uint8_t *data, size_t len,
                            size_t *offset, uint8_t *sequence, uint8_t out[FIDO_BLE_PACKET_SIZE]) {
    if (len > FIDO_BLE_MAX_RESPONSE || *offset > len || (len && !data)) {
        return 0;
    }
    size_t header;
    if (*offset == 0) {
        out[0] = command;
        out[1] = (uint8_t)(len >> 8);
        out[2] = (uint8_t)len;
        *sequence = 0;
        header = 3;
    } else {
        if (*sequence >= 128 || *offset == len) {
            return 0;
        }
        out[0] = (*sequence)++;
        header = 1;
    }
    size_t count = len - *offset;
    if (count > FIDO_BLE_PACKET_SIZE - header) {
        count = FIDO_BLE_PACKET_SIZE - header;
    }
    if (count) {
        memcpy(out + header, data + *offset, count);
    }
    *offset += count;
    return count + header;
}
