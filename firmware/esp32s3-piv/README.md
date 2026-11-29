# ESP32-S3 PIV application build

ESP-IDF 5.5.1; generic ESP32-S3, 4 MB Flash, existing TTP223/BLE configuration.
PIV, FIDO2, U2F, OATH, OTP and CCID are enabled.

- `pico_fido_piv.bin`: application only, **963,520 bytes**, application offset
  `0x20000`, existing partition capacity `0x100000` (85,056 bytes spare).
- `sdkconfig`: actual build configuration; root workspace config was not edited.
- `partition-table.bin`: comparison copy, byte-identical to the existing 4 MB
  `esp32s3-ttp223` table. This is not an instruction to rewrite the table.
- `manifest.json`: artifact hashes, source fingerprint and exact build metadata.
- `validation.txt`: performed checks and unperformed physical checks.
- `piv-sdk.patch`: only this task's SDK changes, excluding existing board/BLE edits.
  The changes are already applied in this workspace. Preserve them when saving
  or transferring the SDK submodule; committing the root gitlink alone does not
  capture uncommitted SDK files.

Application SHA-256:

```text
42625de234b8e7520f21809502231037987c58b7844bcd7d7d4815b6e0546c37
```

No hardware was connected, flashed, erased, reset or provisioned. No account
pairing or system trust/authentication changes were performed. A bootloader and
automatic flashing script are deliberately absent. Confirm the actual device's
board and partition layout before planning an application update; XIAO needs its
own 8 MB board configuration.

See [PIV/macOS setup and tests](../../docs/firmware/piv-macos.md).
