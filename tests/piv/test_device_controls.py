import unittest
from pathlib import Path
import test_piv as base
from emulator import tlv, untlv


def configuration(mode=0, profile=0):
    effects = [(0, 0, 0, 0, 0, 1000), (255, 255, 0, 64, 2, 1000),
               (0, 0, 255, 64, 0, 1000), (0, 255, 0, 64, 0, 1000),
               (255, 0, 0, 64, 1, 200), (128, 0, 255, 16, 2, 1500),
               (0, 255, 255, 64, 1, 800)]
    return bytes([1, mode, profile]) + b"".join(
        bytes(effect[:5]) + effect[5].to_bytes(2, "big") for effect in effects)


class DeviceControlsTest(unittest.TestCase):
    setUp = base.PIVTest.setUp
    select = base.PIVTest.select
    verify = base.PIVTest.verify
    management = base.PIVTest.management
    generate = base.PIVTest.generate
    corrupt_latest_record = base.PIVTest.corrupt_latest_record

    def configure(self, data):
        self.management()
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0xE0, 1, data=data)[1], 0x9000)

    def test_defaults_and_authenticated_atomic_settings(self):
        self.select()
        data, sw = self.emu.apdu(0xE0)
        self.assertEqual((data, sw), (configuration(), 0x9000))
        candidate = configuration(1, 1)
        self.assertEqual(self.emu.apdu(0xE0, 1, data=candidate)[1], 0x6982)
        self.management()
        self.assertEqual(self.emu.apdu(0xE0, 1, data=candidate)[1], 0x6985)
        self.assertEqual(self.emu.apdu(0xE0)[0], configuration())
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0xE0, 1, data=candidate)[1], 0x9000)
        self.assertEqual(self.emu.apdu(0xE0)[0], candidate)
        self.assertEqual(self.emu.apdu(0x20, 0, 0x80)[1], 0x63C3)
        self.assertEqual(self.emu.apdu(0xE0, 1, data=configuration())[1], 0x6982)
        self.emu.stop(); self.emu.start(); self.select()
        self.assertEqual(self.emu.apdu(0xE0), (candidate, 0x9000))

    def test_invalid_settings_do_not_partially_write(self):
        self.select(); self.management()
        valid = configuration(1, 2)
        candidates = [valid[:-1], valid + b"\0"]
        for offset, value in ((0, 2), (1, 2), (2, 3), (3+7+3, 0),
                              (3+4*7+3, 0), (3+7+4, 3), (3+7+5, 255)):
            bad = bytearray(valid); bad[offset] = value; candidates.append(bad)
        bad = bytearray(valid); bad[10:13] = b"\0\0\0"; candidates.append(bad)
        for candidate in candidates:
            self.assertEqual(self.emu.apdu(0xE0, 1, data=candidate)[1], 0x6A80)
            self.assertEqual(self.emu.apdu(0xE0)[0], configuration())

    def test_strict_requires_fresh_touch_including_pinless_9e(self):
        self.select(); self.management()
        self.generate(0x9A); self.generate(0x9E)
        self.configure(configuration(1))
        request = tlv(0x7C, tlv(0x81, b"\0" * 32))
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9E, request)[1], 0x6985)
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9E, request)[1], 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9E, request)[1], 0x6985)
        self.assertEqual(self.verify(), 0x9000)
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, request)[1], 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A, request)[1], 0x6985)
        meta, sw = self.emu.apdu(0xF7, 0, 0x9E)
        self.assertEqual(sw, 0x9000)
        self.assertEqual(untlv(meta)[2], b"\x01\x02")

    def test_settings_touch_does_not_seed_private_operation_cache(self):
        self.select(); self.management(); self.generate(0x9A)
        self.configure(configuration())
        self.assertEqual(self.verify(), 0x9000)
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9A,
                         tlv(0x7C, tlv(0x81, b"\0" * 32)))[1], 0x6985)

    def test_corrupt_settings_fail_closed_and_allow_explicit_repair(self):
        self.select(); self.management(); self.generate(0x9E)
        self.configure(configuration(1))
        self.configure(configuration(1, 1))
        self.corrupt_latest_record(12)
        self.select()
        self.assertEqual(self.emu.apdu(0xE0)[1], 0x6581)
        self.assertEqual(self.emu.apdu(0xF7, 0, 0x9E)[1], 0x6581)
        self.management()
        self.assertEqual(self.emu.apdu(0x47, 0, 0x9A, bytes.fromhex("AC03800111"))[1], 0x6581)
        request = tlv(0x7C, tlv(0x81, b"\0" * 32))
        self.emu.presence("approve")
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9E, request)[1], 0x6581)
        # No private operation consumed the approval; repair requires its own explicit event.
        (Path(self.emu.directory.name) / "piv-presence-events").write_text("")
        self.configure(configuration())
        self.assertEqual(self.emu.apdu(0xE0), (configuration(), 0x9000))
        self.assertEqual(self.emu.apdu(0x87, 0x11, 0x9E, request)[1], 0x9000)

    def test_both_corrupt_settings_slots_can_be_repaired_without_reset(self):
        self.select()
        self.configure(configuration(1))
        self.configure(configuration(1, 1))
        self.emu.stop()
        path = Path(self.emu.directory.name) / "memory.flash"
        flash = bytearray(path.read_bytes())
        changed = 0
        for offset in range(len(flash) - 64):
            if (flash[offset:offset+4] == b"PKR2" and flash[offset+8:offset+10] == b"PI"
                    and flash[offset+12:offset+16] == b"\0\0\0\x0c"):
                flash[offset + 44] ^= 1; changed += 1
        self.assertGreaterEqual(changed, 2)
        path.write_bytes(flash)
        self.emu.start(); self.select()
        self.assertEqual(self.emu.apdu(0xE0)[1], 0x6581)
        self.configure(configuration())
        self.emu.stop(); self.emu.start(); self.select()
        self.assertEqual(self.emu.apdu(0xE0), (configuration(), 0x9000))

    def test_reset_during_settings_touch_reports_conditions_not_satisfied(self):
        self.select(); self.management(); self.emu.presence("reset")
        self.assertEqual(self.emu.apdu(0xE0, 1, data=configuration())[1], 0x6985)

    def test_torn_settings_commit_does_not_restore_weaker_mode(self):
        self.select()
        self.configure(configuration())
        self.configure(configuration(1))
        self.emu.stop()
        path = Path(self.emu.directory.name) / "memory.flash"
        flash = bytearray(path.read_bytes())
        candidates = [offset for offset in range(len(flash) - 64)
                      if flash[offset:offset+4] == b"PKC2" and
                      flash[offset+8:offset+10] == b"PI" and
                      flash[offset+12:offset+16] == b"\0\0\0\x0c"]
        self.assertTrue(candidates)
        offset = max(candidates, key=lambda at: int.from_bytes(flash[at+16:at+20], "big"))
        flash[offset:offset+4] = b"\xff" * 4
        path.write_bytes(flash)
        self.emu.start(); self.select()
        self.assertEqual(self.emu.apdu(0xE0)[1], 0x6581)
        self.configure(configuration(1))
        self.assertEqual(self.emu.apdu(0xE0), (configuration(1), 0x9000))
