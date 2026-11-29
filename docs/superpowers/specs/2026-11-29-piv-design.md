# ESP32-S3 FIDO + PIV

The requested outcome is a CCID PIV application for macOS's built-in
CryptoTokenKit driver, without changing existing FIDO2/U2F/OATH/OTP credentials,
USB identities/interfaces, partition offsets, or SDK revision. No hardware writes,
resets, flashing, account pairing or trust changes are authorized by this work.

## Approach

There is no dormant PIV implementation: management.c merely probes its AID.
Port the relevant protocol and mbedTLS paths from Pico OpenPGP commit
9b232765dc32859ff5ba59856aa13562be18e51c, retaining attribution. Whole-application
integration would pull in unrelated OpenPGP DEK/PIN initialization. Implementing
all cryptography anew would discard the requested reuse. The chosen engineering
approach is an independent PIV adapter using the existing SDK cryptography and
authenticated transaction storage, with upstream management authentication,
PIV SELECT/discovery/certificate conventions, ECDSA and ECDH operations adapted.
This is the implementer's choice within the user's requested port scope.

## Protocol and authorization

Register the standard PIV AID (full AID A000000308000010000100; the SDK uses
registered prefixes, so retain upstream's five-byte RID for tools which use
partial AID selection). SELECT returns a
61 template and discovery/CCC/CHUID are readable without PIN. Support GET DATA,
PUT DATA, VERIFY, CHANGE REFERENCE DATA, RESET RETRY COUNTER, GENERAL AUTHENTICATE,
and GENERATE ASYMMETRIC KEY PAIR. Support slots 9A (ECDSA of supplied SHA-256
digest) and 9D (ECDH with validated uncompressed P-256 peer point).
Other algorithms/slots and card reset are explicitly rejected. Basic logical
channel only; no secure messaging. Existing transport handles APDU chaining and
GET RESPONSE. All lengths, tags and duplicate TLVs must be validated before
cryptographic or persistent effects.

Use an independent 6–8 digit PIN (default 123456, FF padding to eight bytes),
eight-digit PUK (default 12345678), three persistent attempts for each, and
constant-time verifier checks using the SDK KDF. Persist failed attempts before
reporting failure. Wrong authentication clears authorization. Deselect/reselect
and CCID power-off clear authorization through the existing unload callback.
Management authentication is independent of PIN and protects key generation,
certificate/object writes and management-key replacement. Reuse upstream's
single/mutual challenge binding and one-use challenges; expire after 30 seconds
and clear on unrelated APDUs. Support standard 3DES management authentication
for provisioning tools, and AES-192/256; default management key is the documented
24-byte 0102030405060708 repeated three times (3DES algorithm 03).
PIN/touch policy extensions may only accept the implemented PIN-once/no-touch
policy: do not silently accept ineffective policies.

## Persistence

Reserve only dynamic FIDs A100–A11F (eight logical records, four FIDs each),
namespace 0x5049. Records: authentication state, management key, 9A key, 9D key,
9A certificate, 9D certificate, CHUID, CCC. Each uses existing SDK authenticated
two-slot transactions. Sensitive records additionally use AES-GCM with a
device-root-derived, PIV-domain-separated key and object-bound AAD. No FIDO
keydev/session PIN dependency. New PIV state is initialized only when all four
authentication record FIDs are absent; corrupt or partial existing state must
fail closed, never restore defaults. Key/certificate mismatch after replacement
must be prevented (validate certificate public keys on PUT and again on GET,
hiding stale certificates after key replacement).
No automatic certificate or key creation. CHUID/CCC can be synthesized from the
existing device serial until explicitly provisioned. No filesystem format or
static file table changes. No reset or erase command is implemented.

## Build and validation

Add ENABLE_PIV_APP (default ON) and build its source in both ESP-IDF and host
emulation. Preserve the existing 1 MiB application limit and unchanged partition
table; report binary size and compare generated partition bytes with baseline.
Use a copied sdkconfig in a fresh build directory. Test the real APDU dispatcher,
SDK storage and mbedTLS using a host emulator in a temporary directory, with no
PC/SC hardware access. Cover SELECT, retries across process restart, blocking,
PUK unblock, malformed commands, management replay/expiry, key authorization,
signature verification, ECDH agreement, certificate parsing/matching, response
chaining, and existing AIDs. Run existing host C and peripheral regressions.

## Delivery boundary

Provide reproducible build/test commands, a firmware artifact if the cross build
succeeds, and macOS provisioning/pairing/diagnostic commands. Distinguish host
verification from unperformed physical CryptoTokenKit/login/lock-screen tests.
macOS requires suitable authentication and encryption certificates in 9A/9D;
FileVault preboot is outside the loginwindow/lock-screen claim. Do not change
macOS authentication policy or execute provisioning during this task.

## Review rulings

- Existing CCID power-off/reset does not call unload. Transport callbacks now
  advance an atomic epoch; the APDU dispatcher discards pending responses and
  command chains and unloads the application on the next APDU. PIV checks the
  epoch before and after private operations. No callback touches live crypto.
- SELECT callback failures must propagate on reselect as well as first select.
- Generic SDK recovery can roll back attempts or restore an old management key.
  Authentication state, management keys and private-key records therefore use
  strict authenticated recovery; damaged/torn updates fail closed. Certificates
  may use ordinary fallback but must still match the current private key.
- A full attacker-controlled Flash snapshot rollback is outside this software
  journal's guarantees; no new eFuse/anti-rollback mechanism is introduced.
- Existing saved USB capability masks are preserved. A stored mask lacking
  CAP_PIV requires explicit enablement via the existing management command and
  its physical presence check. The provided inspection helper defaults to read
  commands and only writes the mask with --enable-piv.
- Work stays in the current checkout to include pre-existing BLE/board changes;
  the root sdkconfig and dependency lockfile are preserved. Builds use copies.
