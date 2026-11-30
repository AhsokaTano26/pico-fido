#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
ccid_test_dir=$(mktemp -d)
trap 'rm -rf "$ccid_test_dir"' EXIT
cp pico-keys-sdk/src/apdu.c pico-keys-sdk/src/usb/ccid/ccid.c "$ccid_test_dir/"
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -DENABLE_EMULATION -DUSB_ITF_CCID -DUSB_ITF_HID \
    -Itests/ccid/stubs -I"$ccid_test_dir" -Ipico-keys-sdk/src -Ipico-keys-sdk/src/usb/ccid -Ipico-keys-sdk/src/usb \
    tests/ccid/test_ccid.c pico-keys-sdk/src/usb/command.c -o "$ccid_test_dir/test_ccid"
"$ccid_test_dir/test_ccid" "$@"
