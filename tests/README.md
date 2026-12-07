# Tests Documentation

This directory contains Pico Fido test code and conformance-related documentation.

## PIV host regression

See [the PIV guide](../docs/firmware/piv-macos.md). The test harness starts the
real firmware emulator with an isolated temporary Flash file, connects through
local TCP, and never enumerates USB/PC/SC devices. It covers APDU registration,
PIN/PUK persistence, authorization, management authentication, P-256 ECDSA/ECDH,
certificates, malformed requests and transport session invalidation:

```sh
cmake -S . -B build-piv-host -DENABLE_EMULATION=ON -DENABLE_PIV_APP=ON \
  -DPIV_BUILD_TEST_HARNESS=ON -DFORCE_BUTTON_WAIT=OFF
cmake --build build-piv-host -j
python3 -m pip install -r tests/piv/requirements.txt
python3 -m unittest discover -s tests/piv -v
ctest --test-dir build-piv-host --output-on-failure
bash tests/usb_esp/run.sh
```

Run from the repository root. The suite exclusively uses local ports 35962/35963;
do not run multiple emulator suites concurrently. `PIV_EMULATOR` can name another
emulator binary. One expiry test intentionally waits 30 seconds. The separate
macOS native smoke program requires an explicitly provisioned physical card and
is not run by these host tests. Existing device pytest suites may mutate cards;
they are not included in this hardware-free workflow.

## Local browser FIDO validation

See [tools/fido-local](../tools/fido-local/README.md) for a localhost registration
and signed-login tool. It verifies UP and optional UV, saves test public keys
locally, and includes protocol tests (`cd tools/fido-local && npm ci && npm test`).
The optional browser suite uses a virtual USB CTAP2 authenticator; real ESP32-S3
and TTP223 confirmation still require the documented physical checks.

## ESP32-S3 confirmation input tests

The [XIAO ESP32S3 firmware guide](../docs/firmware/xiao-esp32s3-ttp223.md)
includes its separate build and wiring. Run `bash tests/led/run.sh` for the
single-color GPIO LED (active-low/high, saved settings and generic regression),
and `python3 -m unittest discover -s tests/firmware -p 'test_*.py'` for isolated
8MB configuration generation.

Run `bash tests/button/run.sh` to exercise the production button state machine
with GPIO/clock doubles under AddressSanitizer and UndefinedBehaviorSanitizer.
The suite covers the TTP223 digital backend (both polarities), native-touch
regression, pre-held/release-bounce boundaries, startup, cancellation, timeout,
and BOOT fallback. It does not replace tests on a real ESP32-S3/TTP223 module.
See [the firmware guide](../docs/firmware/esp32s3-ttp223.md) for configuration and flashing.

## Windows launchers

The top-level test and Docker workflows have `.bat` launchers for Windows.
They use Docker Desktop and mount the checkout at `/workspace` in the Linux
test container. The `.sh` counterparts remain available for Linux and the
Ubuntu GitHub Actions jobs.

## FIDO Alliance conformance results

The current FIDO Alliance Conformance Test App results are documented in
[`fido-alliance-conformance-results.md`](./fido-alliance-conformance-results.md).

Those results show that the tested Pico Fido firmware passed the conformance
tests captured in that report.

## Important limitation

Passing the FIDO Alliance conformance tests does **not** mean Pico Fido is
FIDO Alliance certified.

Official certification requires the separate FIDO Alliance certification
process and any corresponding approval/listing from the FIDO Alliance. This
documentation only states that the firmware passed the conformance tests that
would be used as part of that certification path.
