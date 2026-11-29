# ESP32-S3 PIV Preview 2 — native macOS validation

Release: `v8.0.0-piv.2`. ESP-IDF 5.5.1; generic ESP32-S3 Zero, 4 MB Flash,
TTP223 on GPIO7 and existing BLE configuration. PIV, FIDO2, U2F, OATH, OTP
and CCID are enabled. XIAO ESP32S3 requires its own 8 MB board build.

## Application update

- `pico_fido_piv.bin`: application only, **963,520 bytes**; write at `0x20000`.
- Existing application partition: `0x100000` bytes, with 85,056 bytes spare.
- `partition-table.bin`: comparison copy, unchanged from the existing 4 MB
  `esp32s3-ttp223` layout. An application update does not rewrite this table.
- `sdkconfig`: actual build configuration. The root workspace config was not edited.
- `manifest.json`: hashes, exact source fingerprints and embedded build identifier.
- `validation.txt`: host and physical validation, plus remaining limitations.
- `piv-sdk.patch`: historical PIV SDK patch; its changes are already present in
  the committed SDK. Clone this repository with its pinned submodule.

Application SHA-256:

```text
4377b6a05487bf6e5985af3ba2436846d5b0d7202b15a78a202331418453820d
```

For an existing matching 4 MB installation, first back up the device, enter
USB download mode with BOOT/RESET, then update only the application:

```sh
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash 0x20000 pico_fido_piv.bin
```

Verify the actual board and partition table before updating. This package does
not contain a bootloader or a complete-device installer.

## Fixes and verification

The 9D key-management certificate now uses standard object `5FC10B`.
The previous `5FC10A` was the 9C digital-signature object, which caused macOS
to enumerate the certificate as a signing identity rather than an ECDH key.
The encrypted certificate record, private keys, PIN and storage layout are
unchanged, so existing PIV enrollment is preserved by an application update.
The native Swift smoke test also uses CFString KDF parameter keys for CTK XPC.

On 2026-11-29, an ESP32-S3 Zero was updated with this exact application hash.
The application and all Flash sectors outside its erase range were independently
verified. Existing 9A/9D certificates matched their pre-update DER bytes. Native
`com.apple.pivtoken` 9A P-256 signature and 9D P-256 ECDH tests both passed.
Local account pairing was confirmed, and the user reported successful lock-screen
unlock with the PIV PIN on macOS 27.2.1, Mac16,8. Password login remains available.

**Known limitation:** macOS PC/SC short-APDU certificate reads using `61xx` /
GET RESPONSE produced transaction errors during provisioning. Extended reads and
native CryptoTokenKit operations passed. This compatibility issue remains open.
Logout/loginwindow, FileVault preboot and other board/Mac combinations were not
validated by this physical test.

See the [PIV/macOS setup and test guide](https://github.com/AhsokaTano26/pico-fido/blob/v8.0.0-piv.2/docs/firmware/piv-macos.md).
