#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
led_test_dir=$(mktemp -d)
trap 'rm -rf "$led_test_dir"' EXIT
cp pico-keys-sdk/src/led/led.c pico-keys-sdk/src/led/led_pico.c "$led_test_dir/"
for active_level in 0 1; do
    cc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
        -DESP_PLATFORM -DCONFIG_IDF_TARGET_ESP32S3=1 \
        -DPICOKEYS_ESP_GPIO_LED_PIN=21 -DPICOKEYS_ESP_GPIO_LED_ACTIVE_LEVEL="$active_level" \
        -Itests/led/stubs -Ipico-keys-sdk/src \
        "$led_test_dir/led.c" "$led_test_dir/led_pico.c" tests/led/test_led.c -o "$led_test_dir/test_led"
    "$led_test_dir/test_led" fresh
    "$led_test_dir/test_led" persisted
done
cc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -DESP_PLATFORM -DCONFIG_IDF_TARGET_ESP32S3=1 \
    -Itests/led/stubs -Ipico-keys-sdk/src \
    "$led_test_dir/led.c" "$led_test_dir/led_pico.c" tests/led/test_led.c -o "$led_test_dir/test_generic"
"$led_test_dir/test_generic" generic
cp pico-keys-sdk/src/led/led_neopixel.c "$led_test_dir/led_neopixel.c"
cc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -DESP_PLATFORM -DNEOPIXEL_PIN=21 -Itests/led/stubs -Ipico-keys-sdk/src \
    "$led_test_dir/led_neopixel.c" tests/led/test_neopixel.c -o "$led_test_dir/test_neopixel"
"$led_test_dir/test_neopixel"
printf 'PASS: GPIO LED polarity/state/persisted-config and generic NeoPixel regression\n'
