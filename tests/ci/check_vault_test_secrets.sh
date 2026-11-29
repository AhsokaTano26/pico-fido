#!/usr/bin/env bash
set -euo pipefail

enrollment_present=${PICO_FIDO_VAULT_ENROLLMENT_JSON:+1}
passphrase_present=${PICO_FIDO_VAULT_PASSPHRASE:+1}
if [[ -z "$enrollment_present" && -z "$passphrase_present" ]]; then
    echo '::notice::Vault enrollment credentials are not configured; the certificate-backed Vault round trip will be skipped. Other Vault tests still run.'
    echo 'PICO_FIDO_VAULT_OPTIONAL_ENROLLMENT=1' >> "${GITHUB_ENV:?GITHUB_ENV is required}"
elif [[ -z "$enrollment_present" || -z "$passphrase_present" ]]; then
    echo '::error::Configure both PICO_FIDO_VAULT_ENROLLMENT_JSON and PICO_FIDO_VAULT_PASSPHRASE, or neither.' >&2
    exit 1
fi
