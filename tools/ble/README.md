# Experimental FIDO2 BLE on ESP32-S3

This branch implements the standard FIDO GATT service (0xFFFD), not Hybrid / caBLE.
USB FIDO remains available. Both transports use the existing credentials and
BOOT-based UP/UV design. Requests run exclusively: the other transport receives
BUSY while the engine is occupied. Confirmation reuse and PIN/UV session state
are cleared when switching transports or BLE connections.

## Browser limitation

Current Chromium's discovery factory returns no discovery for ordinary BLE:
https://chromium.googlesource.com/chromium/src/+/HEAD/device/fido/fido_discovery_factory.cc

Consequently, advertising this service alone does not make it usable in current
Brave WebAuthn dialogs. The diagnostic client below talks directly to the standard
GATT service; it is not a browser bridge. Browser support must be tested separately.

Protocol reference:
https://fidoalliance.org/specs/fido-v2.2-ps-20250714/fido-client-to-authenticator-protocol-v2.2-ps-20250714.html#ble

## Build

Use ESP-IDF 5.5.1 and the checked-in ESP32-S3 `sdkconfig`:

```sh
. /path/to/esp-idf/export.sh
idf.py -D ENABLE_FIDO_BLE=ON build
```

`config/esp32/sdkconfig.ble.defaults` records the BLE-specific settings for creating
another configuration. The SDK defaults are in
`pico-keys-sdk/config/esp32/sdkconfig.defaults`. NimBLE uses TinyCrypt to avoid mixing
ESP-IDF's crypto configuration with the Pico Keys MbedTLS fork. Wi-Fi is not started;
its optional WPA3 / enterprise crypto features are disabled in this BLE profile.

The application still fits the original 1 MB partition. Credential storage and the
partition table remain at their wired-firmware offsets. Flash only the application:

```sh
python -m esptool --chip esp32s3 -p /dev/ttyACM0 --before no_reset --after hard_reset \
  write_flash 0x20000 build/pico_fido.bin
```

### Power configuration

The BLE profile enables controller Modem-sleep using the board's main crystal and
startup dynamic frequency scaling (`CONFIG_PM_ENABLE`, `CONFIG_PM_DFS_INIT_AUTO`).
CPU minimum is the 40 MHz XTAL frequency and maximum remains 240 MHz. Peripheral
power locks may require an 80 MHz minimum while USB or RMT is active. Automatic CPU
Light-sleep stays disabled to preserve USB operation. `usb-status` reports the
runtime min/max frequencies and Light-sleep configuration, plus whether the
controller was compiled with Modem-sleep enabled. These fields do not measure
temperature, current, CPU load, or the actual radio sleep duty cycle.

## Pairing and lights

1. Start normally, with BOOT released.
2. Hold BOOT for two seconds while idle; release it when the LED becomes cyan.
3. Pair within 60 seconds with the Bluetooth device **Pico Key BLE**.
4. The cyan LED goes out on successful bonding or when the pairing window expires.

New peers are rejected outside this window. Bond keys persist in NVS. Connections
require encryption and a stored bond before FIDO messages are accepted. The board
has no display: pairing uses LE Secure Connections with Just Works, not passkey
entry. If the computer loses its bond, reopening the physical pairing window
allows that peer's stale bond to be replaced. Re-pairing outside the physical
window is rejected; other peers' bonds are retained.

Yellow means BOOT confirmation is required. Purple indicates the existing
one-second single-use confirmation window. These prompts take priority over the
pairing indicator. Connected idle is off; USB not mounted and BLE disconnected is
red. USB processing remains green.

## Linux diagnostic client

```sh
python -m venv /tmp/pico-fido-ble-venv
/tmp/pico-fido-ble-venv/bin/pip install -r tools/ble/requirements.txt
/tmp/pico-fido-ble-venv/bin/python tools/ble/fido_ble_client.py scan
```

After opening the cyan pairing window, use the reported address:

```sh
/tmp/pico-fido-ble-venv/bin/python tools/ble/fido_ble_client.py info --address AA:BB:CC:DD:EE:FF
/tmp/pico-fido-ble-venv/bin/python tools/ble/fido_ble_client.py ping --address AA:BB:CC:DD:EE:FF
/tmp/pico-fido-ble-venv/bin/python tools/ble/fido_ble_client.py cancel --address AA:BB:CC:DD:EE:FF
/tmp/pico-fido-ble-venv/bin/python tools/ble/fido_ble_client.py contention --address AA:BB:CC:DD:EE:FF
/tmp/pico-fido-ble-venv/bin/python tools/ble/fido_ble_client.py register-login --address AA:BB:CC:DD:EE:FF
```

`info` checks GetInfo and UV retries. `ping` checks a 1024-byte fragmented echo.
`cancel` checks the CTAP KEEPALIVE_CANCEL status without a touch. `register-login`
creates a non-resident diagnostic credential and verifies both the registration
and assertion signatures and UP/UV flags. Press and release BOOT when prompted.
No resident diagnostic credential is stored, but registration/sign-in may update
the authenticator's counters.

`contention` starts a BLE selection request, checks that USB INIT receives channel
BUSY, then cancels BLE. Do not touch BOOT during this automated check.

Read-only experimental transport diagnostics are exposed in GetInfo vendor key
0x80. They contain connection / pairing counters and flags, not credentials:

```sh
/tmp/pico-fido-ble-venv/bin/python tools/ble/fido_ble_client.py usb-status --hidraw /dev/hidraw9
```

`connect_stage` is 0 before connecting, 1 at the connect callback, 2 before bond
lookup, 3 for a new peer, and 4 for a known peer. `encryption_status` is the last
NimBLE encryption-change status (zero is success); interpret it together with
`encryption_events` and `encrypted_bonded`.

## Automated transport checks

```sh
bash tests/ble/run.sh
python -m unittest discover -s tests/ble -p 'test_*.py'
```

The C checks use AddressSanitizer and UndefinedBehaviorSanitizer, cover all request
sizes through 1024 bytes, sequence handling, timeout, cancel, and malformed input.
They do not establish Bluetooth interoperability: pairing, reconnect, cancellation,
USB contention, and signature checks still require real hardware.

## Hardware validation (2026-10-17)

Validated on ESP32-S3 Zero and Arch Linux / BlueZ 5.87 with the diagnostic client:

- Physical pairing window and cyan LED; explicit re-pairing replaced an existing
  stale device-side bond. Pairing completed with an encrypted, bonded connection.
- GetInfo reports USB / smart-card / BLE, and getUVRetries returns 8.
- 1024-byte fragmented PING returned the original bytes.
- Cancelling an active selection returned CTAP KEEPALIVE_CANCEL (0x2d).
- Registration and assertion completed over BLE; attestation and assertion
  signatures verified, with UP=true and UV=true. These are two separate operations
  and required separate touches after the one-second reuse window elapsed.
- USB INIT returned channel BUSY during BLE user presence, and USB GetInfo worked
  again after cancellation.
- Five connections completed encryption successfully, including reconnects after
  the physical pairing window closed.

Bond persistence across a power cycle and browser-native BLE interoperability
have not been validated. Current Chromium discovery does not instantiate ordinary
BLE authenticators; the successful diagnostic run does not change that limitation.

For the known working wired baseline, the parent repository's `main` commit is
`fdfcb6d`, referencing SDK commit `96b992f`.
