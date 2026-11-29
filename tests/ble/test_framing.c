#include "ble_framing.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void roundtrip(size_t length) {
    uint8_t data[FIDO_BLE_MAX_REQUEST], packet[FIDO_BLE_PACKET_SIZE];
    for (size_t i = 0; i < length; ++i) data[i] = (uint8_t)i;
    size_t offset = 0;
    uint8_t sequence = 0;
    fido_ble_rx_t rx = {0};
    int status;
    do {
        size_t count = fido_ble_tx_fragment(FIDO_BLE_PING, data, length, &offset, &sequence, packet);
        assert(count >= 3 || offset > 17);
        status = fido_ble_rx_feed(&rx, packet, count, 123);
        assert(status == (offset == length ? BLE_FRAME_DONE : BLE_FRAME_MORE));
    } while (offset < length);
    assert(rx.length == length && rx.command == FIDO_BLE_PING);
    assert(memcmp(data, rx.data, length) == 0);
}

int main(void) {
    for (size_t length = 0; length <= FIDO_BLE_MAX_REQUEST; ++length) roundtrip(length);
    /* Responses can exceed the request limit (for example, attestation). */
    uint8_t large[FIDO_BLE_MAX_RESPONSE], reassembled[FIDO_BLE_MAX_RESPONSE];
    for (size_t i = 0; i < sizeof(large); ++i) large[i] = (uint8_t)(i * 7);
    size_t offset = 0, copied = 0;
    uint8_t sequence = 0, expected_sequence = 0;
    while (offset < sizeof(large)) {
        uint8_t packet[FIDO_BLE_PACKET_SIZE];
        size_t count = fido_ble_tx_fragment(FIDO_BLE_MSG, large, sizeof(large), &offset, &sequence, packet);
        size_t header = copied == 0 ? 3 : 1;
        assert(count > header && count <= sizeof(packet));
        if (copied == 0) {
            assert(packet[0] == FIDO_BLE_MSG && packet[1] == 8 && packet[2] == 0);
        } else {
            assert(packet[0] == expected_sequence++);
        }
        memcpy(reassembled + copied, packet + header, count - header);
        copied += count - header;
    }
    assert(copied == sizeof(large) && memcmp(large, reassembled, copied) == 0);
    fido_ble_rx_t rx = {0};
    const uint8_t start[] = {FIDO_BLE_MSG, 0, 3, 0x01};
    const uint8_t continuation[] = {0, 0x02, 0x03};
    const uint8_t wrong_sequence[] = {1, 0x02, 0x03};
    const uint8_t cancel[] = {FIDO_BLE_CANCEL, 0, 0};
    assert(fido_ble_rx_feed(&rx, NULL, 0, 0) == 3);
    assert(fido_ble_rx_feed(&rx, (uint8_t[]){FIDO_BLE_MSG, 0, 0}, 3, 0) == 3);
    assert(fido_ble_rx_feed(&rx, (uint8_t[]){FIDO_BLE_MSG, 4, 1}, 3, 0) == 3);
    assert(fido_ble_rx_feed(&rx, (uint8_t[]){0x80, 0, 0}, 3, 0) == 1);
    assert(fido_ble_rx_feed(&rx, continuation, sizeof(continuation), 0) == 4);
    assert(fido_ble_rx_feed(&rx, start, sizeof(start), 0) == BLE_FRAME_MORE);
    assert(fido_ble_rx_feed(&rx, start, sizeof(start), 1) == 6);
    assert(fido_ble_rx_feed(&rx, wrong_sequence, sizeof(wrong_sequence), 2) == 4);
    assert(fido_ble_rx_feed(&rx, start, sizeof(start), UINT32_MAX-500) == BLE_FRAME_MORE);
    assert(fido_ble_rx_feed(&rx, continuation, sizeof(continuation), 500) == BLE_FRAME_DONE);
    assert(fido_ble_rx_feed(&rx, start, sizeof(start), 1000) == BLE_FRAME_MORE);
    assert(fido_ble_rx_feed(&rx, continuation, sizeof(continuation), 2500) == 5);
    assert(fido_ble_rx_feed(&rx, start, sizeof(start), 5000) == BLE_FRAME_MORE);
    assert(fido_ble_rx_feed(&rx, cancel, sizeof(cancel), 5001) == BLE_FRAME_CANCEL);
    assert(!rx.active);
    assert(fido_ble_rx_feed(&rx, (uint8_t[]){FIDO_BLE_MSG,0,1,1,2}, 5, 6000) == 3);
    /* Exercise malformed packet streams without writing beyond the RX buffer. */
    uint32_t random = 0x12345678;
    for (unsigned i = 0; i < 100000; ++i) {
        uint8_t packet[24];
        random = random * 1664525u + 1013904223u;
        size_t len = random % sizeof(packet);
        for (size_t j = 0; j < len; ++j) {
            random = random * 1664525u + 1013904223u;
            packet[j] = random >> 24;
        }
        fido_ble_rx_feed(&rx, packet, len, i * 17);
        assert(rx.used <= FIDO_BLE_MAX_REQUEST && rx.length <= FIDO_BLE_MAX_REQUEST);
    }
    puts("PASS: 0..1024-byte roundtrips, malformed frames, sequence, timeout, cancel, clock wrap, 100000 fuzz packets");
}
