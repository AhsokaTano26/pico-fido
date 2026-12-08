# ESP32-S3 PIV Preview 4 — runtime recovery

`v8.0.0-piv.4`, ESP32-S3 Zero 4 MB, TTP223 GPIO7, RGB GPIO21.
ESP-IDF 5.5.1. Includes PIV, FIDO2, U2F, OATH, OTP and experimental BLE.
This candidate fixes Preview 3's physical-board runtime failure and has been
verified on the original ESP32-S3 Zero with its existing credentials retained.

## Runtime repair

Preview 3 could not allocate its 32 KiB card-worker stack: the largest available
internal block was 31,744 bytes. The unchecked failure left USB commands busy.
This version allocates bounded APDU input on demand, checks worker startup,
returns retryable resource errors, and reuses one ESP task stack across HID/CCID
handoffs. Flash suspension/resumption keeps a stable, synchronized task handle.

The repair also preserves short-Le HID GET RESPONSE data, zeroes outgoing report
padding, and prevents abandoned fragments from retaining the busy timer. Regression
coverage includes allocation failures, input bounds, chaining and actual USB callbacks.
PIV slot, PIN/touch policies and storage identifiers remain as documented in the
[device controls guide](../../docs/firmware/piv-device-controls.md).

## Application-only update

`pico_fido_piv.bin`: **974,992 bytes**, offset **0x20000**, within the existing
1 MiB application partition (73,584 bytes spare). Credential partition `part0`
remains at `0x200000`, size `0x100000`. The partition table is unchanged.

For an existing matching 4 MB installation, take and independently verify a full
Flash backup, enter ROM download mode, then update only the application:

```sh
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash 0x20000 pico_fido_piv.bin
```

Application SHA-256: `df2320295b88a632c6b5f9929a8fa7e3b279876941866b27536fc917418429d1`.
This directory is an application update package, not a full-device installer.
XIAO ESP32S3 requires its separate 8 MB build.

## Validation on 2026-12-07

The exact packaged application was flashed and independently verified against the
chip. Every byte outside its erase range was verified unchanged. Native macOS PIV
enumeration, original 9A/9D identities and account pairing passed. Both original
certificates were read through short APDUs and matched byte-for-byte. Physical
FIDO GetInfo, ten HID/CCID handoffs, and a real TTP223 press/release confirmation
followed by another command all passed.

Lock-screen PIN unlock, native PIV signing/ECDH, logout/loginwindow and FileVault
preboot were not tested in this repair. See [validation.txt](validation.txt) and
[manifest.json](manifest.json) for exact source, configuration and test evidence.
Download the packaged candidate from the [v8.0.0-piv.4 GitHub prerelease](https://github.com/AhsokaTano26/pico-fido/releases/tag/v8.0.0-piv.4).
