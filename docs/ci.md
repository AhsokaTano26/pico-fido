# CI for this repository

`pico-keys-sdk` is pinned to commit `96b992f7d585d5098370cdcc421283485dabe673`
in [AhsokaTano26/pico-keys-sdk](https://github.com/AhsokaTano26/pico-keys-sdk/tree/esp32s3).
This ESP32-S3 commit is not available in the original upstream repository.
The fork's `esp32s3` branch preserves it without replacing upstream `main`.
Both CodeQL and emulation workflows recursively check out the pinned SDK.
The legacy compatibility checkout remains pinned to the original upstream.

The normal build/test pipeline does not require private account credentials.
If both `PICO_FIDO_VAULT_ENROLLMENT_JSON` and `PICO_FIDO_VAULT_PASSPHRASE`
repository secrets are absent, CI explicitly skips only the Vault round trip
that requires an issued enrollment certificate. Vault cryptographic tests,
negative enrollment tests, status and authorization tests still run. Supplying
just one secret is a configuration error; malformed or incorrect credentials
are not silently skipped. Local tests keep their original required-enrollment
behavior unless `PICO_FIDO_VAULT_OPTIONAL_ENROLLMENT=1` is explicitly set.

Signed nightly releases require `PRIVATE_KEY_B64`. In this repository they run
only through manual `workflow_dispatch`, against `main`. Scheduled publishing
and the `development` release remain enabled for the original upstream.
No signing key or Vault credential was generated or copied into this repository.

CI helper checks can run without Docker, USB devices or external services:

```sh
python3 -m unittest discover -s tests/ci -v
bash -n workflows/autobuild.sh tests/ci/check_vault_test_secrets.sh tests/run-test-in-docker.sh
```

`pytest tests` in the emulation workflow also collects `tests/ci`.
