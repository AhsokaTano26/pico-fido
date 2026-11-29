# CI for this repository

`pico-keys-sdk` is pinned to commit `158d129d1d003ae71c0cc468b520569168e0fddd`
in [AhsokaTano26/pico-keys-sdk](https://github.com/AhsokaTano26/pico-keys-sdk/tree/piv).
The fork's `piv` branch adds only APDU session/selection fixes on top of
ESP32-S3 base `96b992f7d585d5098370cdcc421283485dabe673`. The base is
preserved on `esp32s3`; the original upstream `main` is unchanged.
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

PIV APDU tests run in independent normal and ASan/UBSan jobs. They launch their
own emulator, virtual-card listener and temporary Flash directory, so the
Docker pytest invocation excludes `tests/piv` to avoid socket collisions with
its already-running FIDO/PCSC emulation. Both PIV jobs execute all 25 APDU tests,
including FIDO2/U2F/OATH credential persistence, plus the original CTest targets.
