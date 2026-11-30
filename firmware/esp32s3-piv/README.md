# ESP32-S3 PIV Preview 3 — single-owner controls

Release `v8.0.0-piv.3`, ESP32-S3 Zero 4 MB, TTP223 GPIO7, RGB GPIO21.
ESP-IDF 5.5.1. Includes PIV, FIDO2, U2F, OATH, OTP and experimental BLE.

This is a **candidate** built and tested on the host. No board was connected,
flashed or enrolled for this release. Native Mac unlock, actual USB certificate
reads, touch timing, RGB and BLE on this version are **pending physical validation**.
The successful physical tests recorded for Preview 2 do not validate Preview 3.

## Functions

- P-256 9A authentication, 9C signing, 9D ECDH and 9E card authentication;
  certificates and public metadata for all four slots. Single owner.
- Daily: 9A/9D share a 15-second touch cache measured from actual release;
  strict: fresh touch per operation. 9C always fresh PIN and touch; 9E is
  PIN-never, with touch in strict mode.
- Normal/quiet/custom RGB profiles; seven event colors, brightness, steady,
  blink and breathe effects. Authenticated settings CLI; writes require a
  management key and fresh touch. Corrupt settings fail closed with explicit repair.
- USB transaction ownership, reset/cancel handling and short-APDU continuation
  fixes, verified with production drivers/workers and simulated USB I/O.

## Application update

`pico_fido_piv.bin`: **972,864 bytes**, offset `0x20000`; existing app partition
`0x100000` bytes, **75,712 bytes spare**. `partition-table.bin` is only a
comparison copy and matches the previous 4 MB layout. Credential partition
`part0` remains at `0x200000`, size `0x100000`. No erase/reset/migration is needed.

For an existing matching 4 MB installation, back up the device and verify the
board/partition layout first. Enter download mode, then update only the app:

```sh
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash 0x20000 pico_fido_piv.bin
```

Application SHA-256: `8960cdd55c407af45218ba4cb01021e4244046259601df79ccded4680b270bc6`.

Existing 9A/9D records and IDs are unchanged by design; new C/E/settings IDs are
appended. On-device preservation and Mac pairing after this update remain untested.
XIAO ESP32S3 needs a separate 8 MB build. This is not a full-device installer.

## Contents and scope

Actual `sdkconfig`, manifest with exact source hashes, `validation.txt`, checksums,
and a combined SDK patch relative to upstream base `bbac248` are included.
Clone with pinned submodules; the patch is a source reference, not an extra step.
No private recovery data or enrolled Flash image is included.

RSA/P-384, retired slots, private-key import/export and PIV factory reset are
outside this candidate. See the [device controls guide](https://github.com/AhsokaTano26/pico-fido/blob/v8.0.0-piv.3/docs/firmware/piv-device-controls.md)
and [Mac guide](https://github.com/AhsokaTano26/pico-fido/blob/v8.0.0-piv.3/docs/firmware/piv-macos.md).
