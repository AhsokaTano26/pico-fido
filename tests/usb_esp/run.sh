#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
test_dir=$(mktemp -d)
trap 'rm -rf "$test_dir"' EXIT
for chip in esp32s3 single_core; do
  flags=(-DESP_PLATFORM)
  if [ "$chip" = esp32s3 ]; then flags+=(-DCONFIG_IDF_TARGET_ESP32S3); fi
  cc -std=c11 -Wall -Wextra -Werror -g -fsanitize=address,undefined \
    "${flags[@]}" -Itests/usb_esp/stubs \
    pico-keys-sdk/src/usb/card_worker_esp.c tests/usb_esp/test_worker.c -o "$test_dir/$chip"
  "$test_dir/$chip"
done
