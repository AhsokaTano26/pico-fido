#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
button_test_dir=$(mktemp -d)
trap 'rm -rf "$button_test_dir"' EXIT
# Compile the production file unchanged; hardware-only headers come from stubs.
cp pico-keys-sdk/src/button.c "$button_test_dir/button.c"
button_cases=(init touch_release preheld preheld_before_debounce preheld_release_bounce
    preheld_boot_release_bounce preheld_unsampled_release_bounce startup_release_bounce press_bounce release_bounce
    stuck_high_timeout cancel startup_pulse high_across_startup boot_fallback independent_inputs
    ttp_not_boot_action gpio_failure led_conflict late_press_before_deadline timeout_wrap owned_late_press)
for active_level in 1 0; do
    cc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
        -DESP_PLATFORM -DCONFIG_IDF_TARGET_ESP32S3=1 -DBUTTON_USE_TTP223=1 \
        -DBUTTON_TTP223_GPIO=7 -DBUTTON_TTP223_ACTIVE_LEVEL="$active_level" \
        -Itests/button/stubs -Ipico-keys-sdk/src \
        "$button_test_dir/button.c" tests/button/test_button.c -o "$button_test_dir/test_button"
    for test_case in "${button_cases[@]}"; do "$button_test_dir/test_button" "$test_case"; done
done
cc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -DESP_PLATFORM -DCONFIG_IDF_TARGET_ESP32S3=1 -DBUTTON_USE_TTP223=0 \
    -DBUTTON_TTP223_GPIO=7 -DBUTTON_TTP223_ACTIVE_LEVEL=1 \
    -Itests/button/stubs -Ipico-keys-sdk/src \
    "$button_test_dir/button.c" tests/button/test_button.c -o "$button_test_dir/test_native"
"$button_test_dir/test_native" native
printf 'PASS: 44 TTP223 cases (active-high/low) + native-touch regression\n'
