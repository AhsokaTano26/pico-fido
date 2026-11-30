# Single-user PIV and device controls implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Deliver four P-256 PIV slots, isolated physical confirmation, configurable RGB status effects, and daily/strict modes while retaining enrolled credentials.

**Architecture:** Extend the existing PIV application using table-driven slot descriptions and appended authenticated records. Keep timing/policy and LED rendering in small modules, with hardware-only confirmation and RGB capabilities in the SDK. Add authenticated settings and a local CLI; exercise production modules through host tests and the real CCID path.

**Tech Stack:** C11, PicoKeys SDK, mbedTLS 3.6.7, ESP-IDF, Python unittest/pyscard.

**Spec:** `docs/superpowers/specs/2026-11-30-piv-single-user-controls-design.md` (approved; user authorized direct completion and delegated implementation choices).

## Global Constraints

- Single owner; no user profiles. PIV and FIDO authorization stay separate.
- Four P-256 slots: 9A/9C/9D/9E; 9C PIN every signature, 9E PIN never.
- Daily A/D shared touch window 15000 ms, no sliding refresh; strict every operation; C always fresh; E fresh only in strict.
- Fresh press and release, 30000 ms maximum wait, epoch validation, fail closed on reset/cancel; existing BOOT OTP/BLE gestures retained.
- Existing IDs 0–7 and cryptographic domains unchanged; append C key/cert 8/9, E key/cert 10/11, settings 12; count 13.
- Settings require management authentication and fresh touch; corrupt settings prohibit private operations and permit explicit authenticated repair.
- App partition 0x20000, size 0x100000; no credential partition relocation. No automatic key generation, erase, pairing change or lock-screen action.
- SDK and root get separate commits; published gitlink must be fetchable. No private recovery or enrollment files enter artifacts.

## Review Focus

- A valid certificate left behind after key replacement must not expose mismatched public identity.
- An epoch change while waiting or computing must discard output and all pending confirmation.
- A corrupt settings record must not enable daily mode or stop authenticated repair.
- A configuration change concurrent with LED rendering must not show torn settings or change authentication policy midway.
- A GET RESPONSE after TX-buffer recycling must preserve every continuation byte and use the current CCID sequence.

## Files and boundaries

- `src/piv/piv.c`, `piv.h`, `piv_store.c`: APDU validation, slot map, PIN authorization, authenticated persistence.
- New `src/piv/piv_policy.{c,h}`: pure session-bound cache decisions, no FIDO state.
- New `src/piv/piv_device.{c,h}`: fixed settings codec/persistence and status rendering hook; boot initialization after filesystem ready.
- SDK `src/usb/usb.{c,h}`, `src/button.c`: card-worker confirmation that leaves USB responsive and validates epoch; button wraparound.
- SDK `src/led/led.{c,h}`, `led_neopixel.c`: optional RGB callback and semantic rendering hook with existing-driver fallback.
- SDK `src/usb/ccid/ccid.c`, `src/apdu.c`: physical CCID continuation regression/fix.
- `tools/piv/device_settings.py`: local PC/SC settings CLI, secure management key entry.
- Tests under `tests/piv`, `tests/button`, `tests/led`, new `tests/piv_controls`, `tests/ccid`; docs and firmware staging follow existing release layout.

### Task 1: Four slots, metadata, and storage compatibility

**Files:** Modify `src/piv/{piv.c,piv.h,piv_store.c}`, `tests/piv/test_piv.py`.

**Interfaces:** Produce slot lookups for key/cert IDs and fixed PIN policy; `GET METADATA 00 F7 00 <slot>` returns tags 01 algorithm, 02 two policy bytes, 03 generated origin, 04 public key template. Existing IDs and signatures of store functions remain unchanged.

- [x] Add failing integration tests: C/E generate, certificate objects `5FC10A`/`5FC101`, C signature denied without a fresh VERIFY for every operation, E signature succeeds without PIN, all generated public keys verify signatures, C/E missing cert returns 6A82 rather than CCC, stale cert after regeneration rejected, corrupt latest C/E key cannot fall back.
- [x] Run `/private/tmp/fido-piv-env/bin/python -m unittest discover -s tests/piv -v`; expect new cases to fail with unsupported slots before changes.
- [x] Add table-driven four-slot dispatch and metadata; replace numerical certificate/default/secret-state ranges with explicit classifications; consume C single-use VERIFY independently of A/D PIN-once. Accept default and matching explicit generation policies only.
- [x] Rebuild host and run PIV suite plus CTest; expect all green. Commit exact files.

### Task 2: Session-bound touch policy and explicit test boundary

**Files:** Create `src/piv/piv_policy.{c,h}`, `tests/piv_controls/{test_policy.c,run.sh}`; modify CMake sources.

**Interfaces:** `piv_policy_t` owns valid/start/epoch; `piv_policy_clear(piv_policy_t *)`, `piv_policy_needs_touch(piv_policy_t *, uint8_t slot, bool strict, uint32_t now, uint32_t epoch)`, `piv_policy_touched(piv_policy_t *, uint8_t slot, bool strict, uint32_t now, uint32_t epoch)`.

- [x] Write C assertions for daily A/D sharing at 0/14999/15000 ms, reuse not extending, epoch mismatch, strict, C/E non-seeding, E daily bypass, uint32 wraparound. A wrong cache boundary or seeding branch must fail.
- [x] Run `bash tests/piv_controls/run.sh`; expect missing production policy module failure, then implement pure policy and rerun under ASAN/UBSAN until all assertions pass.
- [x] Commit module and tests; do not yet attach policy to the APDU path.

### Task 3: Real confirmation and PIV authorization integration

**Files:** SDK `src/usb/usb.{c,h}`, `src/button.c`; root `src/piv/piv.c`; tests button and PIV.

**Interfaces:** SDK `int usb_wait_for_presence(uint32_t timeout_ms, uint32_t epoch)` returns 0 success, 1 timeout, 2 cancel/reset. Root `piv_wait_for_presence(epoch)` calls it for 30000 ms. A test executable replaces only that hardware boundary with queued explicit results; production emulation denies confirmation rather than silently approving it.

- [x] Add failing button cases for timer wrap and a release after 15 sec but before the 30 sec deadline. Add PIV integration scenarios with explicit touch approval/rejection: A/D cached, strict fresh, C fresh, reset/failed PIN clears cache, denied touch yields 6985 and no signature, late approval cannot authorize a later request.
- [x] Run tests to see expected failures. Implement queue request on the card thread with timed nonblocking receives, epoch checks, cancellation/drain handshake and monotonic elapsed subtraction; keep USB task polling time extensions. Do not call the FIDO helper or emit FIDO presence events.
- [x] Validate input/key/peer before requesting presence; recheck epoch before and after private computation; clear policy on unload, PIN failure/change, key replacement and failed/cancelled touch.
- [x] Build a test-only PIV host executable with the hardware boundary override and explicit fixture controls, never compile those controls into production. Run all PIV, policy and button suites; commit SDK separately, pin it in root commit.

### Task 4: Authenticated settings and semantic RGB effects

**Files:** Create root `src/piv/piv_device.{c,h}` and tests; SDK LED files; root `src/fido/fido.c`, PIV and CMake.

**Interfaces:** Settings wire format is exactly 52 bytes: version=1, security mode 0=daily/1=strict, profile 0=normal/1=quiet/2=custom, then seven 7-byte effects (RGB[3], brightness[1], style[1] 0=steady/1=blink/2=breathe, period_ms[2] big-endian), in order idle/touch/processing/success/failure/cache/pairing. Proprietary APDU `00 E0 00 00` reads, `00 E0 01 00 <52 bytes>` writes. `piv_device_init()`, `piv_device_strict()`, `piv_device_ready()`, `piv_device_event(event,duration_ms)`, `piv_device_cache(start,epoch)` expose runtime state. `led_driver_t` appends optional `set_rgb(uint32_t rgb,uint8_t brightness)`; weak SDK `picokey_led_frame(uint32_t now, led_frame_t *)` renders semantic frames when root supplies one.

- [x] Add failing codec/APDU tests: defaults on absence only, exact length/version/enums/ranges, touch/error nonzero, management+fresh touch required for writes, no partial update, unauthorized no write, corrupt settings deny private keys, explicit repair succeeds, restart retains complete configuration. Include torn newest generation and key/policy integrity.
- [x] Add failing real LED module tests for RGB intensity/breathe/blink, priority touch>failure>processing>success>pairing>cache>idle, quiet minimum indications, legacy mono fallback, no PHY dimming override for explicitly configured effects. Include concurrent settings snapshot coverage using the module's atomic publication boundary.
- [x] Implement codec and bounded snapshot publication to LED thread (no filesystem reads there); initialize after FIDO filesystem scan. Settings changes validated before waiting and committed atomically to ID12, clear authorization after success. Repair writes must replace corrupt record history only after valid management+fresh touch and never repair key/auth records implicitly.
- [x] Defaults: touch yellow breathe1000, processing blue, success green150, failure red3x100/100, cache purple breathe1500, pairing cyan400/400, idle off. Add RGB capability to ESP NeoPixel; fallback via closest palette plus brightness. Normal FIDO presence and BLE display use the same renderer without sharing confirmation caches.
- [x] Run PIV, policy, button, LED, CTest and BLE suites; commit SDK and root changes separately.

### Task 5: Local configuration CLI and user documentation

**Files:** Create `tools/piv/device_settings.py`, `tests/piv/test_device_settings.py`; update PIV/board docs.

**Interfaces:** `show`; `set --mode daily|strict --led-profile normal|quiet|custom [--effects FILE] [--management-key-file FILE]`. Omitted credentials use `getpass`; no key/PIN command-line values, secret output or auto discovery writes. JSON event names follow Task4 order; round-trip reads display actual mode and effects.

- [x] Write failing CLI tests for codec interoperability, invalid JSON/extra fields/oversize configs, secure prompt and sanitized exceptions. Use a test transport below real CLI APDU construction; assertions observe payloads/output without logging credentials.
- [x] Run CLI tests, implement parser/PCSC mutual management authentication and explicit touch guidance, rerun. Document modes, LEDs, E PIN-never, C PIN-always, current key retention, no user switching, hardware configuration and recovery.
- [x] Commit CLI/tests/docs; no real card mutation during automated tests.

### Task 6: CCID continuation safety

**Files:** Create `tests/ccid/{run.sh,test_ccid.c,stubs/...}`; SDK `src/usb/ccid/ccid.c`, `src/apdu.c` as root cause demands.

**Interfaces:** Existing public transport API unchanged; production CCID headers/TX pointer behavior exercised, not TCP emulation forwarding.

- [x] Reproduce a >256-byte response then GET RESPONSE after prior TX drains and buffer recycling, multiple continuations, current sequence, USB packet boundaries, reset, stale continuation. Assert byte-exact reassembly with ASAN/UBSAN.
- [x] Run to see the real failure, then fix ownership/offset handling with a bounded continuation buffer or appropriate copy; use current sequence and discard pending state at epoch changes. No unverified pointer arithmetic or silent truncation.
- [x] Run CCID and all existing host tests. Commit SDK fix and root regression/gitlink.

### Task 7: Firmware, independent review and GitHub prerelease

**Files:** Firmware in `firmware/esp32s3-piv`, manifest/validation/docs using existing release scripts/layout.

**Interfaces:** Candidate prerelease tag proposed `v8.0.0-piv.3`; change if already present. Validation receipts distinguish automated, real USB and user-interactive checks.

- [ ] Run host PIV/CTest, button, LED, BLE, policy, CCID and CLI suites; verify PIV-disabled build. Build ESP32-S3 Zero 4MB candidate with existing IDF environment and no partition changes; assert size <=1048576.
- [ ] Dispatch one fresh whole-branch reviewer per executing-plans/requesting-code-review, including spec, plan, ledger and SDK diff. Fix important findings with RED→GREEN regressions; record any remaining limits truthfully.
- [ ] Preserve current on-device credentials with a fresh full backup before application-only flashing; verify SHA and untouched sectors. Physical presence/PIN entry and download-mode activation may require user actions; leave these pending rather than fabricate acceptance or modify lock screen automatically.
- [ ] Push SDK commit to fetchable feature branch, root commit and tag as authorized; create prerelease, upload binaries/manifest/checksums/validation and re-download to verify hashes. Clearly label any physical tests pending; do not claim candidate is on the board if not flashed.
- [ ] Report working functions, verification, release URL and any required remaining manual device action.

Execution note (2026-12-01): fresh independent whole-branch review completed; all Important/Critical findings fixed with regressions. User selected candidate publication without a connected board. Flashing, native Mac unlock, real BLE timing and on-device credential retention are explicitly pending and are excluded from candidate acceptance claims.
