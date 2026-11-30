import datetime
import hashlib
import os
import time
from pathlib import Path
import unittest
import cbor2
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers import Cipher, modes
from cryptography.hazmat.primitives.ciphers.algorithms import AES
from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
from cryptography.x509.oid import NameOID
from emulator import Emulator, tlv, untlv


class PIVTest(unittest.TestCase):
    def setUp(self):
        self.emu = Emulator()
        self.addCleanup(self.emu.close)
        self.emu.start()

    def test_select_standard_piv_aid(self):
        data, status = self.emu.select()
        self.assertEqual(status, 0x9000, "SELECT PIV must reach a registered app")
        self.assertIn(0x61, untlv(data))

    def test_select_rid_used_by_yubico_piv_tool(self):
        data, sw = self.emu.apdu(0xA4, 4, 0, bytes.fromhex("A000000308"))
        self.assertEqual(sw, 0x9000)
        self.assertIn(0x61, untlv(data))

    def test_disabled_piv_cannot_execute_after_failed_select(self):
        self.select()
        management_aid = bytes.fromhex("A000000527471117")
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, management_aid)[1], 0x9000)
        data, sw = self.emu.apdu(0x1D)
        self.assertEqual(sw, 0x9000)
        self.assertTrue(int.from_bytes(untlv(data[1:])[1], "big") & 0x10)
        self.assertEqual(self.emu.apdu(0x1C, data=bytes.fromhex("0403020223"))[1], 0x9000)
        self.assertEqual(self.emu.select()[1], 0x6A82)
        self.assertEqual(self.verify(), 0x6A82)
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, management_aid)[1], 0x9000)
        self.assertEqual(self.emu.apdu(0x1C, data=bytes.fromhex("0403020233"))[1], 0x9000)
        self.select()
        self.assertEqual(self.verify(), 0x9000)

    def select(self):
        self.assertEqual(self.emu.select()[1], 0x9000)

    def verify(self, pin=b"123456"):
        return self.emu.apdu(0x20, 0, 0x80, pin.ljust(8, b"\xff"))[1]

    def management(self):
        key = bytes.fromhex("0102030405060708" * 3)
        data, sw = self.emu.apdu(0x87, 3, 0x9B, tlv(0x7C, tlv(0x80, b"")))
        self.assertEqual(sw, 0x9000)
        cipher = Cipher(TripleDES(key), modes.ECB())
        witness = cipher.decryptor().update(untlv(untlv(data)[0x7C])[0x80])
        host = os.urandom(8)
        request = tlv(0x7C, tlv(0x80, witness) + tlv(0x81, host))
        data, sw = self.emu.apdu(0x87, 3, 0x9B, request)
        self.assertEqual(sw, 0x9000)
        self.assertEqual(untlv(untlv(data)[0x7C])[0x82], cipher.encryptor().update(host))
        return request

    def generate(self, slot):
        data, sw = self.emu.apdu(0x47, 0, slot, tlv(0xAC, tlv(0x80, b"\x11")))
        self.assertEqual(sw, 0x9000)
        point = untlv(untlv(data)[0x7F49])[0x86]
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)

    def get_data(self, obj):
        return self.emu.apdu(0xCB, 0x3F, 0xFF, tlv(0x5C, obj.to_bytes(1 if obj == 0x7E else 3, "big")))

    def cert_object(self, public):
        signer = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PIV test")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(public).serial_number(1).not_valid_before(now)
                .not_valid_after(now + datetime.timedelta(days=30))
                .add_extension(x509.KeyUsage(True, False, False, False, True, False,
                                            False, False, False), critical=True)
                .sign(signer, hashes.SHA256()))
        return tlv(0x70, cert.public_bytes(serialization.Encoding.DER)) + tlv(0x71, b"\0") + tlv(0xFE, b"")

    def test_pin_persistent_retry_block_and_puk_unblock(self):
        self.select()
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C3)
        self.assertEqual(self.verify(b"000000"), 0x63C2)
        self.select()
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C2)
        self.emu.stop()
        self.emu.start()
        self.select()
        self.assertEqual(self.verify(b"000000"), 0x63C1)
        self.assertEqual(self.verify(b"000000"), 0x63C0)
        self.assertEqual(self.verify(), 0x6983)
        self.assertEqual(self.emu.apdu(0x2C, 0, 0x80, b"12345678" + b"654321\xff\xff")[1], 0x9000)
        self.assertEqual(self.verify(b"654321"), 0x9000)

    def test_change_pin_and_clear_authorization(self):
        self.select()
        self.assertEqual(self.verify(), 0x9000)
        self.assertEqual(self.emu.apdu(0x24, 0, 0x80, b"123456\xff\xff654321\xff\xff")[1], 0x9000)
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C3)
        self.assertEqual(self.verify(b"654321"), 0x9000)
        self.assertEqual(self.emu.apdu(0x20, 0xFF, 0x80)[1], 0x9000)
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C3)

    def test_malformed_pin_does_not_spend_attempts(self):
        self.select()
        for pin in (b"1", b"12345\xff\xff\xff", b"12345X\xff\xff", b"12\xff34567"):
            self.assertEqual(self.emu.apdu(0x20, 0, 0x80, pin)[1], 0x6A80)
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C3)

    def test_puk_retries_persist_and_block(self):
        self.select()
        request = b"00000000" + b"654321\xff\xff"
        self.assertEqual(self.emu.apdu(0x2C, 0, 0x80, request)[1], 0x63C2)
        self.emu.stop()
        self.emu.start()
        self.select()
        self.assertEqual(self.emu.apdu(0x2C, 0, 0x80, request)[1], 0x63C1)
        self.assertEqual(self.emu.apdu(0x2C, 0, 0x80, request)[1], 0x63C0)
        self.assertEqual(self.emu.apdu(0x2C, 0, 0x80, b"12345678" + request[8:])[1], 0x6983)

    def test_rejected_cla_invalidates_challenge(self):
        self.select()
        data, sw = self.emu.apdu(0x87, 3, 0x9B, tlv(0x7C, tlv(0x81, b"")))
        self.assertEqual(sw, 0x9000)
        challenge = untlv(untlv(data)[0x7C])[0x81]
        encrypted = Cipher(TripleDES(bytes.fromhex("0102030405060708" * 3)), modes.ECB()).encryptor().update(challenge)
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80, cla=0x0C)[1], 0x6E00)
        self.assertEqual(self.emu.apdu(0x87, 3, 0x9B, tlv(0x7C, tlv(0x82, encrypted)))[1], 0x6984)

    def test_management_authorization_and_replay(self):
        self.select()
        self.assertEqual(self.emu.apdu(0x47, 0, 0x9A, bytes.fromhex("AC03800111"))[1], 0x6982)
        replay = self.management()
        self.assertEqual(self.emu.apdu(0x87, 3, 0x9B, replay)[1], 0x6984)
        self.assertEqual(self.emu.apdu(0x47, 0, 0x9A, bytes.fromhex("AC03800111"))[1], 0x6982)

    def test_failed_authentication_discards_outstanding_challenge(self):
        self.select()
        key = bytes.fromhex("0102030405060708" * 3)
        data, sw = self.emu.apdu(0x87, 3, 0x9B, tlv(0x7C, tlv(0x80, b"")))
        self.assertEqual(sw, 0x9000)
        witness = Cipher(TripleDES(key), modes.ECB()).decryptor().update(untlv(untlv(data)[0x7C])[0x80])
        self.assertEqual(self.emu.apdu(0x87, 3, 0x9B, b"\x7C\x03\x80")[1], 0x6A80)
        replay = tlv(0x7C, tlv(0x80, witness) + tlv(0x81, os.urandom(8)))
        self.assertEqual(self.emu.apdu(0x87, 3, 0x9B, replay)[1], 0x6984)

    def test_corruption_cannot_restore_default_management_key(self):
        self.select()
        self.management()
        new_key = os.urandom(24)
        self.assertEqual(self.emu.apdu(0xFF, 0xFF, 0xFF, b"\x03\x9B\x18" + new_key)[1], 0x9000)
        self.corrupt_latest_record(1)
        self.select()
        self.assertNotEqual(self.emu.apdu(0x87, 3, 0x9B, tlv(0x7C, tlv(0x80, b"")))[1], 0x9000)

    def test_9a_signature_requires_pin_and_reselect_clears_it(self):
        self.select()
        self.management()
        public = self.generate(0x9A)
        digest = hashlib.sha256(b"macOS login challenge").digest()
        command = tlv(0x7C, tlv(0x82, b"") + tlv(0x81, digest))
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, command)[1], 0x6982)
        self.assertEqual(self.verify(), 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, command)[1], 0x6985,
                         "PIN alone must not authorize a private operation")
        self.emu.presence("approve")
        data, sw = self.emu.apdu(0x87, 0x11, 0x9A, command)
        self.assertEqual(sw, 0x9000)
        public.verify(untlv(untlv(data)[0x7C])[0x82], digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
        self.select()
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, command)[1], 0x6982)

    def test_9d_ecdh_and_invalid_points(self):
        self.select()
        self.management()
        public = self.generate(0x9D)
        self.assertEqual(self.verify(), 0x9000)
        peer = ec.generate_private_key(ec.SECP256R1())
        point = peer.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.emu.presence("approve")
        data, sw = self.emu.apdu(0x87, 0x11, 0x9D, tlv(0x7C, tlv(0x82, b"") + tlv(0x85, point)))
        self.assertEqual(sw, 0x9000)
        self.assertEqual(untlv(untlv(data)[0x7C])[0x82], peer.exchange(ec.ECDH(), public))
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9D, tlv(0x7C, tlv(0x85, b"\x04" + b"\0" * 64)))[1], 0x6A80)

    def test_pending_ecdh_response_is_discarded_on_power_off(self):
        self.select()
        self.management()
        self.generate(0x9D)
        self.assertEqual(self.verify(), 0x9000)
        peer = ec.generate_private_key(ec.SECP256R1()).public_key()
        point = peer.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        request = tlv(0x7C, tlv(0x82, b"") + tlv(0x85, point))
        self.emu.presence("approve")
        data, sw = self.emu.raw(bytes([0, 0x87, 0x11, 0x9D, len(request)]) + request + b"\x02")
        self.assertEqual(sw >> 8, 0x61)
        self.emu.connection.sendall(b"\x00\x01\x00")
        data, sw = self.emu.raw(b"\x00\xC0\x00\x00\x00")
        self.assertEqual(data, b"", "No previous session shared secret may escape")
        self.assertNotEqual(sw, 0x9000)

    def test_aes_management_single_auth_and_cross_algorithm_rejection(self):
        self.select()
        self.management()
        key = os.urandom(32)
        self.assertEqual(self.emu.apdu(0xFF, 0xFF, 0xFF, b"\x0C\x9B\x20" + key)[1], 0x9000)
        request = tlv(0x7C, tlv(0x81, b""))
        data, sw = self.emu.apdu(0x87, 0x0C, 0x9B, request)
        self.assertEqual(sw, 0x9000)
        challenge = untlv(untlv(data)[0x7C])[0x81]
        encrypted = Cipher(AES(key), modes.ECB()).encryptor().update(challenge)
        self.assertEqual(self.emu.apdu(0x87, 0x0C, 0x9B, tlv(0x7C, tlv(0x82, encrypted)))[1], 0x9000)
        self.generate(0x9A)
        self.emu.apdu(0x87, 0x0C, 0x9B, request)
        self.assertEqual(self.emu.apdu(0x87, 0x0A, 0x9B, tlv(0x7C, tlv(0x82, encrypted)))[1], 0x6984)

    def test_management_challenge_expires(self):
        self.select()
        data, sw = self.emu.apdu(0x87, 3, 0x9B, tlv(0x7C, tlv(0x81, b"")))
        self.assertEqual(sw, 0x9000)
        challenge = untlv(untlv(data)[0x7C])[0x81]
        encrypted = Cipher(TripleDES(bytes.fromhex("0102030405060708" * 3)), modes.ECB()).encryptor().update(challenge)
        time.sleep(30.1)
        self.assertEqual(self.emu.apdu(0x87, 3, 0x9B, tlv(0x7C, tlv(0x82, encrypted)))[1], 0x6984)

    def test_discovery_and_certificate_management(self):
        self.select()
        for obj in (0x7E, 0x5FC102, 0x5FC107):
            self.assertEqual(self.get_data(obj)[1], 0x9000)
        self.assertEqual(self.get_data(0x5FC105)[1], 0x6A82)
        self.management()
        public = self.generate(0x9A)
        cert = self.cert_object(public)
        put = tlv(0x5C, bytes.fromhex("5FC105")) + tlv(0x53, cert)
        self.assertEqual(self.emu.apdu(0xDB, 0x3F, 0xFF, put)[1], 0x9000)
        data, sw = self.get_data(0x5FC105)
        self.assertEqual(sw, 0x9000)
        self.assertEqual(untlv(data)[0x53], cert)
        self.generate(0x9A)
        self.assertEqual(self.get_data(0x5FC105)[1], 0x6A82, "Old cert must not identify replacement key")
        self.assertEqual(self.emu.apdu(0xDB, 0x3F, 0xFF, put)[1], 0x6A80)

    def test_key_management_certificate_uses_standard_9d_object(self):
        self.select()
        self.management()
        certificate = self.cert_object(self.generate(0x9D))
        data = tlv(0x5C, bytes.fromhex("5FC10B")) + tlv(0x53, certificate)
        self.assertEqual(self.emu.apdu(0xDB, 0x3F, 0xFF, data)[1], 0x9000)
        response, sw = self.get_data(0x5FC10B)
        self.assertEqual(sw, 0x9000)
        self.assertEqual(untlv(response)[0x53], certificate)
        self.assertEqual(self.get_data(0x5FC10A)[1], 0x6A82)

    def test_duplicate_and_truncated_tlvs_rejected(self):
        self.select()
        self.management()
        for body in (bytes.fromhex("AC06800111800111"), bytes.fromhex("AC04800211"),
                     bytes.fromhex("AC0380011100"), bytes.fromhex("AC808001110000")):
            self.assertEqual(self.emu.apdu(0x47, 0, 0x9A, body)[1], 0x6A80)
        self.assertEqual(self.emu.apdu(0xFB)[1], 0x6D00, "No reset command")

    def test_9c_pin_must_be_verified_for_each_signature(self):
        self.select()
        self.management()
        public = self.generate(0x9C)
        self.generate(0x9A)
        digest = hashlib.sha256(b"document signature").digest()
        command = tlv(0x7C, tlv(0x82, b"") + tlv(0x81, digest))
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, command)[1], 0x6982)
        for _ in range(2):
            self.assertEqual(self.verify(), 0x9000)
            self.emu.presence("approve")
            data, sw = self.emu.apdu(0x87, 0x11, 0x9C, command)
            self.assertEqual(sw, 0x9000)
            public.verify(untlv(untlv(data)[0x7C])[0x82], digest,
                          ec.ECDSA(utils.Prehashed(hashes.SHA256())))
            self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, command)[1], 0x6982)
            self.emu.presence("approve")
            self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, command)[1], 0x9000,
                             "9C use must not invalidate A/D PIN-once")

    def test_9e_card_authentication_does_not_require_pin(self):
        self.select()
        self.management()
        public = self.generate(0x9E)
        self.select()
        digest = hashlib.sha256(b"card challenge").digest()
        data, sw = self.emu.apdu(0x87, 0x11, 0x9E, tlv(0x7C, tlv(0x81, digest)))
        self.assertEqual(sw, 0x9000)
        public.verify(untlv(untlv(data)[0x7C])[0x82], digest,
                      ec.ECDSA(utils.Prehashed(hashes.SHA256())))
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C3)

    def test_9c_9e_certificates_map_to_distinct_objects(self):
        self.select()
        self.management()
        for slot, obj in ((0x9C, 0x5FC10A), (0x9E, 0x5FC101)):
            self.assertEqual(self.get_data(obj)[1], 0x6A82)
            cert = self.cert_object(self.generate(slot))
            put = tlv(0x5C, obj.to_bytes(3, "big")) + tlv(0x53, cert)
            self.assertEqual(self.emu.apdu(0xDB, 0x3F, 0xFF, put)[1], 0x9000)
            data, sw = self.get_data(obj)
            self.assertEqual(sw, 0x9000)
            self.assertEqual(untlv(data)[0x53], cert)
            self.generate(slot)
            self.assertEqual(self.get_data(obj)[1], 0x6A82)
            self.assertEqual(self.emu.apdu(0xDB, 0x3F, 0xFF, put)[1], 0x6A80)

    def test_metadata_returns_actual_slot_key_and_pin_policy(self):
        self.select()
        self.management()
        for slot, pin_policy in ((0x9A, 2), (0x9C, 3), (0x9D, 2), (0x9E, 1)):
            self.assertEqual(self.emu.apdu(0xF7, 0, slot)[1], 0x6A88)
            public = self.generate(slot)
            data, sw = self.emu.apdu(0xF7, 0, slot)
            self.assertEqual(sw, 0x9000)
            meta = untlv(data)
            self.assertEqual(meta[1], b"\x11")
            self.assertEqual(meta[2][0], pin_policy)
            self.assertEqual(meta[2][1], 1 if slot == 0x9E else 2 if slot == 0x9C else 3)
            self.assertEqual(meta[3], b"\x01")
            self.assertEqual(untlv(meta[4])[0x86], public.public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
        self.assertEqual(self.emu.apdu(0xF7, 1, 0x9A)[1], 0x6A86)
        self.assertEqual(self.emu.apdu(0xF7, 0, 0x82)[1], 0x6A88)

    def test_new_slots_reject_incompatible_pin_policy(self):
        self.select()
        self.management()
        for slot, policy in ((0x9C, 3), (0x9E, 1)):
            body = tlv(0xAC, tlv(0x80, b"\x11") + tlv(0xAA, bytes([policy])))
            self.assertEqual(self.emu.apdu(0x47, 0, slot, body)[1], 0x9000)
            bad = tlv(0xAC, tlv(0x80, b"\x11") + tlv(0xAA, b"\x02"))
            self.assertEqual(self.emu.apdu(0x47, 0, slot, bad)[1], 0x6A80)

    def test_new_private_keys_reject_corrupt_latest_generation(self):
        self.select()
        for slot, record in ((0x9C, 8), (0x9E, 10)):
            self.management()
            self.generate(slot)
            self.generate(slot)
            self.corrupt_latest_record(record)
            self.select()
            self.assertEqual(self.verify(), 0x9000)
            request = tlv(0x7C, tlv(0x81, b"\0" * 32))
            self.assertEqual(self.emu.apdu(0x87, 0x11, slot, request)[1], 0x6A88)

    def test_daily_9a_9d_share_only_real_touch(self):
        self.select()
        self.management()
        self.generate(0x9A)
        public = self.generate(0x9D)
        self.assertEqual(self.verify(), 0x9000)
        sign = tlv(0x7C, tlv(0x81, b"\0" * 32))
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, sign)[1], 0x9000)
        peer = ec.generate_private_key(ec.SECP256R1())
        point = peer.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        exchange = tlv(0x7C, tlv(0x85, point))
        data, sw = self.emu.apdu(0x87, 0x11, 0x9D, exchange)
        self.assertEqual(sw, 0x9000, "A/D must share one approved touch")
        self.assertEqual(untlv(untlv(data)[0x7C])[0x82], peer.exchange(ec.ECDH(), public))
        self.assertEqual(self.verify(b"000000"), 0x63C2)
        self.assertEqual(self.verify(), 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9D, exchange)[1], 0x6985)

    def test_9c_confirmation_does_not_seed_9a_cache(self):
        self.select()
        self.management()
        self.generate(0x9C)
        self.generate(0x9A)
        request = tlv(0x7C, tlv(0x81, b"\0" * 32))
        self.assertEqual(self.verify(), 0x9000)
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, request)[1], 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, request)[1], 0x6985)
        self.assertEqual(self.verify(), 0x9000)
        self.emu.presence("reject")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, request)[1], 0x6985)
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, request)[1], 0x6982,
                         "Cancelled 9C attempt consumes its one-use VERIFY")

    def test_reset_during_touch_discards_result_and_authorization(self):
        self.select()
        self.management()
        self.generate(0x9A)
        self.assertEqual(self.verify(), 0x9000)
        request = tlv(0x7C, tlv(0x81, b"\0" * 32))
        self.emu.presence("reset")
        data, sw = self.emu.apdu(0x87, 0x11, 0x9A, request)
        self.assertEqual((data, sw), (b"", 0x6985))
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, request)[1], 0x6982)
        self.assertEqual(self.verify(), 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, request)[1], 0x6985)

    def test_9c_requires_new_touch_even_after_fresh_pin(self):
        self.select()
        self.management()
        self.generate(0x9C)
        request = tlv(0x7C, tlv(0x81, b"\0" * 32))
        self.assertEqual(self.verify(), 0x9000)
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, request)[1], 0x9000)
        self.assertEqual(self.verify(), 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, request)[1], 0x6985)

    def test_malformed_9c_attempt_consumes_single_verify(self):
        self.select(); self.management(); self.generate(0x9C)
        valid = tlv(0x7C, tlv(0x81, b"\0" * 32))
        for algorithm, data in ((0x11, b"\x7c\x03\x81"), (0x12, valid)):
            self.assertEqual(self.verify(), 0x9000)
            self.assertNotEqual(self.emu.apdu(0x87, algorithm, 0x9C, data)[1], 0x9000)
            self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9C, valid)[1], 0x6982)

    def test_private_material_is_not_stored_plaintext(self):
        self.select()
        self.management()
        self.generate(0x9A)
        flash = (Path(self.emu.directory.name) / "memory.flash").read_bytes()
        self.assertNotIn(bytes.fromhex("0102030405060708" * 3), flash)
        self.assertNotIn(b"123456\xff\xff", flash)

    def test_emulated_power_cycle_invalidates_pin(self):
        self.select()
        self.assertEqual(self.verify(), 0x9000)
        self.emu.connection.sendall(b"\x00\x01\x00")  # vpcd power-off, no response
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C3)

    def test_corrupt_latest_retry_record_cannot_restore_attempts(self):
        self.select()
        self.assertEqual(self.verify(b"000000"), 0x63C2)
        self.corrupt_latest_record(0)
        self.assertNotEqual(self.emu.select()[1], 0x9000)
        self.assertNotEqual(self.emu.select()[1], 0x9000, "Reselect cannot conceal initialization failure")
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x6581)

    def corrupt_latest_record(self, object_id):
        self.emu.stop()
        path = Path(self.emu.directory.name) / "memory.flash"
        flash = bytearray(path.read_bytes())
        candidates = []
        for offset in range(len(flash) - 32):
            if flash[offset:offset+4] == b"PKR2" and flash[offset+8:offset+10] == b"PI" and flash[offset+12:offset+16] == object_id.to_bytes(4, "big"):
                candidates.append((int.from_bytes(flash[offset+16:offset+20], "big"), offset))
        self.assertTrue(candidates)
        _, offset = max(candidates)
        flash[offset + 44] ^= 1
        path.write_bytes(flash)
        self.emu.start()

    def test_existing_applications_remain_selectable(self):
        self.select()
        for aid in ("A0000006472F0001", "A0000005271002", "A0000005272101", "A0000005272001"):
            self.assertEqual(self.emu.apdu(0xA4, 4, 0, bytes.fromhex(aid))[1], 0x9000, aid)
            self.select()

    def test_existing_u2f_key_survives_piv_provisioning_and_restart(self):
        aid = bytes.fromhex("A0000005271002")
        # The firmware initializes FIDO's device-key handles on FIDO selection.
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, bytes.fromhex("A0000006472F0001"))[1], 0x9000)
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, aid)[1], 0x9000)
        app = hashlib.sha256(b"piv-u2f-regression.test").digest()
        registration, sw = self.emu.apdu(1, data=os.urandom(32) + app, extended=True)
        self.assertEqual(sw, 0x9000)
        public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), registration[1:66])
        handle = registration[67:67+registration[66]]
        self.select()
        self.management()
        self.generate(0x9A)
        self.emu.stop()
        self.emu.start()
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, bytes.fromhex("A0000006472F0001"))[1], 0x9000)
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, aid)[1], 0x9000)
        challenge = os.urandom(32)
        signed, sw = self.emu.apdu(2, 3, data=challenge + app + bytes([len(handle)]) + handle, extended=True)
        self.assertEqual(sw, 0x9000)
        public.verify(signed[5:], app + signed[:5] + challenge, ec.ECDSA(hashes.SHA256()))

    def test_existing_fido2_resident_key_survives_piv_provisioning(self):
        aid = bytes.fromhex("A0000006472F0001")
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, aid)[1], 0x9000)
        make = {1: os.urandom(32), 2: {"id": "piv-regression.test", "name": "PIV Regression"},
                3: {"id": b"piv-regression-user", "name": "regression"},
                4: [{"type": "public-key", "alg": -7}], 7: {"rk": True}}
        data, sw = self.emu.apdu(0x10, data=b"\x01" + cbor2.dumps(make), extended=True)
        self.assertEqual(sw, 0x9000)
        self.assertEqual(data[0], 0)
        auth = cbor2.loads(data[1:])[2]
        key_length = int.from_bytes(auth[53:55], "big")
        key = cbor2.loads(auth[55+key_length:])
        point = b"\x04" + key[-2] + key[-3]
        public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
        self.select()
        self.management()
        self.generate(0x9D)
        self.emu.stop()
        self.emu.start()
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, aid)[1], 0x9000)
        challenge = os.urandom(32)
        assertion = {1: "piv-regression.test", 2: challenge}
        data, sw = self.emu.apdu(0x10, data=b"\x02" + cbor2.dumps(assertion), extended=True)
        self.assertEqual(sw, 0x9000)
        self.assertEqual(data[0], 0)
        result = cbor2.loads(data[1:])
        public.verify(result[3], result[2] + challenge, ec.ECDSA(hashes.SHA256()))

    def test_existing_oath_hotp_survives_piv_provisioning(self):
        aid = bytes.fromhex("A0000005272101")
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, aid)[1], 0x9000)
        name = tlv(0x71, b"PIV regression HOTP")
        self.assertEqual(self.emu.apdu(1, data=name + tlv(0x73, b"\x11\x06" + b"12345678901234567890"))[1], 0x9000)
        data, sw = self.emu.apdu(0xA2, 0, 1, name + tlv(0x74, b"\0" * 8))
        self.assertEqual(sw, 0x9000)
        self.assertEqual(int.from_bytes(untlv(data)[0x76][1:], "big") % 1000000, 755224)
        self.select()
        self.management()
        self.generate(0x9A)
        self.emu.stop()
        self.emu.start()
        self.assertEqual(self.emu.apdu(0xA4, 4, 0, aid)[1], 0x9000)
        data, sw = self.emu.apdu(0xA2, 0, 1, name + tlv(0x74, b"\0" * 8))
        self.assertEqual(sw, 0x9000)
        self.assertEqual(int.from_bytes(untlv(data)[0x76][1:], "big") % 1000000, 287082)


if __name__ == "__main__":
    unittest.main()
