#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
controls_test_dir=$(mktemp -d)
trap 'rm -rf "$controls_test_dir"' EXIT
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
    -Isrc/piv src/piv/piv_policy.c tests/piv_controls/test_policy.c \
    -o "$controls_test_dir/test_policy"
"$controls_test_dir/test_policy"
