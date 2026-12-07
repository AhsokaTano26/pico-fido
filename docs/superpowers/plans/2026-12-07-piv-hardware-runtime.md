# PIV physical runtime diagnosis plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Continue the user's approved native execution and app-only update workflow.

**Goal:** Identify why Preview3 fails native PIV enumeration on ESP32-S3 Zero4MB, then complete a working application-only update with existing credentials retained.

**Architecture:** Keep the known original application and fresh full Flash backups available. First use a private diagnostic build to read only task-handle existence and heap capacity through HID, including while CCID is busy. Choose a production repair only after that hardware evidence; preserve the1MiB app and credential partition layout.

**Tech Stack:** ESP-IDF5.5.1, ESP32-S3, C11, TinyUSB, macOS CryptoTokenKit.

**Spec:** `docs/superpowers/specs/2026-11-30-piv-single-user-controls-design.md`.

## Global constraints

- Existing9A/9D keys, certificates, PIN, account pairing and FIDO state remain on device.
- Write only the application at0x20000, within0x100000 bytes; no erase-all or credential provisioning.
- Diagnostic reports contain only task existence and numeric heap/epoch counters. No key/PIN/data buffers.
- Private diagnostic code is removed from the production patch before review/release.
- User already authorized implementation details, GitHub submission and preview publication; do not introduce new approval gates.

## Review focus

- Real ESP task allocation failure versus a task blocked inside transport code.
- Native Apple enumeration without simultaneous manual PCSC probes.
- USB cable orientation/contact affects enumeration independently of firmware.
- Existing credentials survive every application rewrite (MCU digest comparison of outside-app regions).
- Production must retain every original transport/presence regression and explicit resource-failure behavior.

### Task1: obtain task and heap evidence

**Files:** Temporary SDK `src/usb/hid/hid.c`; ignored diagnostic artifacts under `.superpowers/sdd/2026-12-07-piv-hardware-runtime`.

**Interface:** Compile-only `PIV_RUNTIME_DIAGNOSTICS`; HID ADMIN status0x80 returns32 public bytes: schema2, main-task-present, card-task-present, command-busy, then big-endian free internal8-bit heap, largest internal8-bit block, APDU epoch, main-loop progress and stage counters.

- [x] Build the exact Preview3 source plus the private status reader, with an explicit `-diag` version.
- [x] Back up current Flash, flash only the diagnostic app, verify application and outside-app digests.
- [x] Query status while native PIV initialization is stalled; record actual task/heap values. Do not infer memory exhaustion from host tests alone.
- [x] If the task exists, inspect transport/worker state instead. If absent and largest heap cannot fit its requested stack, record that concrete allocation failure.
- [x] Extend this plan with the evidence-based minimal repair and RED→GREEN tests, then run complete host/ESP checks and one fresh final review before release.


### Task2: repair memory and worker lifecycle

- [x] Hardware evidence: card task absent, command busy, largest internal block31744 bytes versus required32768; main task and USB loop alive.
- [x] Allocate bounded owned APDU input lazily, retain chained-command headroom, explicitly return6A84 on failure, wipe input on replacement and worker teardown.
- [x] Check real worker creation before assigning ownership or dispatching input; return isolated transport errors and permit retry.
- [x] Keep one persistent ESP worker stack. Queue each next application only after prior function has fully returned; no transient second32768-byte allocation after cleanup ACK.
- [x] RED→GREEN: allocation refusal, HID continuation offset, chained APDU ASAN boundary, HID synchronous/OTP routing, persistent ESP stack mutation.
- [x] Complete host PIV/CTest and sanitizer suites, including PIV-disabled build.

### Task3: hardware acceptance and release

- [x] Validate the final production candidate on the same board: fresh verified backup, app-only update, outside-app digest match, native token and9A/9D identity/pairing checks.
- [x] Remove all private diagnostics, one fresh final whole-branch review; fix important findings with failing regressions.
- [x] Commit clean SDK and root source, build production v8.0.0-piv.4 with unchanged4MB partition table.
- [x] Flash final production image with fresh backup and full outside-app verification; check native enumeration, certificates and pairing, FIDO GetInfo and read-only settings.
- [ ] Publish authorized GitHub preview with exact source/configuration fingerprints and accurate hardware coverage; verify downloaded asset hashes. Stable Latest remains unchanged.

Ruling: preserve the original32KiB worker stack and reuse it rather than reduce it — avoids an unmeasured crypto stack margin; costs one retained idle stack and must be validated on hardware.
Ruling: private diagnostic need not pass a publication review — it exposes numeric status only and is never committed; the complete production repair receives the fresh final review.

2026-12-07 resumed repair: independent review found short-Le HID continuation
payload erasure, incomplete-request busy timers, and unregistered regression
modes. Each production finding was reproduced before the fix. Current sanitizer
PIV suite is 49/49, host CTest is 10/10, and PIV-disabled CTest is 5/5. ESP
worker allocation/lifetime and all 11 CCID scenarios pass. The optional LWIP
REST allocation-failure path is deferred because this image disables LWIP.
Current requested delivery is source repair plus the application-only device
update; a remote publication is not required to complete this repair.

Physical acceptance on 2026-12-07: exact final production image flashed; all
outside-app bytes verified unchanged; Mac native PIV token, original9A/9D
identities and pairing present; both certificates byte-identical; five FIDO
GetInfo calls and ten HID/CCID switches passed. User performed a real TTP223
press/release: FIDO selection passed in1.824s and the next GetInfo succeeded.
No PIN attempt, credential provisioning or automated lock/logout was performed.
