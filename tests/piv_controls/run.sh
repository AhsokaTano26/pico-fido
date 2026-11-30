#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
controls_test_dir=$(mktemp -d)
trap 'rm -rf "$controls_test_dir"' EXIT
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -Isrc/piv src/piv/piv_policy.c tests/piv_controls/test_policy.c \
    -o "$controls_test_dir/test_policy"
"$controls_test_dir/test_policy"
cp pico-keys-sdk/src/presence.c "$controls_test_dir/presence.c"
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -DESP_PLATFORM -Itests/piv_controls/stubs -Ipico-keys-sdk/src \
    "$controls_test_dir/presence.c" tests/piv_controls/test_presence.c \
    -o "$controls_test_dir/test_presence"
"$controls_test_dir/test_presence"
cp src/piv/piv_device.c "$controls_test_dir/piv_device.c"
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -Itests/piv_controls/stubs -Isrc/piv -Ipico-keys-sdk/src \
    "$controls_test_dir/piv_device.c" tests/piv_controls/test_device.c -pthread \
    -o "$controls_test_dir/test_device"
"$controls_test_dir/test_device"
cp pico-keys-sdk/src/usb/command.c "$controls_test_dir/command.c"
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -Itests/piv_controls/stubs -Ipico-keys-sdk/src/usb \
    "$controls_test_dir/command.c" tests/piv_controls/test_command.c \
    -o "$controls_test_dir/test_command"
"$controls_test_dir/test_command"
