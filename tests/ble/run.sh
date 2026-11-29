#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
ble_test_dir=$(mktemp -d)
trap 'rm -rf "$ble_test_dir"' EXIT
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -Isrc/fido/ble tests/ble/test_framing.c src/fido/ble/ble_framing.c \
    -o "$ble_test_dir/test_framing"
"$ble_test_dir/test_framing"
