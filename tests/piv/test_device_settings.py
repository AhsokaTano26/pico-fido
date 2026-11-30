import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from emulator import Emulator
from test_device_controls import configuration

spec = importlib.util.spec_from_file_location("device_settings", Path(__file__).resolve().parents[2] / "tools/piv/device_settings.py")
settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(settings)


class EmulatorConnection:
    def __init__(self, emulator):
        self.emulator = emulator

    def transmit(self, apdu):
        data, sw = self.emulator.raw(bytes(apdu))
        return list(data), sw >> 8, sw & 255


class DeviceSettingsToolTest(unittest.TestCase):
    def test_codec_and_input_bounds(self):
        decoded = settings.decode_settings(configuration(1, 2))
        self.assertEqual(decoded["mode"], "strict")
        self.assertEqual(decoded["led_profile"], "custom")
        self.assertEqual(decoded["effects"]["touch"]["color"], "#FFFF00")
        self.assertEqual(settings.encode_settings(decoded), configuration(1, 2))
        for field, value in (("brightness", True), ("brightness", 256),
                             ("style", "rainbow"), ("period_ms", 99), ("color", "yellow")):
            bad = settings.decode_settings(configuration())
            bad["effects"]["touch"][field] = value
            with self.assertRaises(settings.SettingsError): settings.encode_settings(bad)
        bad = settings.decode_settings(configuration())
        bad["effects"]["touch"].update(color="#010101", brightness=1)
        with self.assertRaises(settings.SettingsError): settings.encode_settings(bad)

    def test_effects_file_rejects_unknown_fields_duplicates_and_oversize(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "effects.json"
            for data in ('{"touch":1,"touch":2}', '{"unexpected":1}', ' ' * 8193):
                path.write_text(data)
                with self.assertRaises(settings.SettingsError): settings.load_effects(path)
            effects = settings.decode_settings(configuration())["effects"]
            path.write_text(json.dumps(effects))
            self.assertEqual(settings.load_effects(path), effects)

    def test_secure_secret_prompt_and_sanitized_errors(self):
        secret = "01" * 32
        self.assertEqual(settings.read_management_key(None, "aes256", prompt=lambda _: secret), bytes.fromhex(secret))
        with self.assertRaises(settings.SettingsError) as error:
            settings.read_management_key(None, "aes256", prompt=lambda _: secret + "SECRET")
        self.assertNotIn(secret, str(error.exception))
        class BrokenConnection:
            def transmit(self, apdu): raise RuntimeError(secret)
        with self.assertRaises(settings.SettingsError) as error:
            settings.exchange(BrokenConnection(), 0xE0)
        self.assertNotIn(secret, str(error.exception))

    def test_real_firmware_settings_and_management_interoperate(self):
        emu = Emulator(); self.addCleanup(emu.close); emu.start()
        connection = EmulatorConnection(emu)
        self.assertEqual(settings.get_settings(connection)["mode"], "daily")
        emu.presence("approve")
        result = settings.set_settings(connection, mode="strict", profile="quiet",
                      key=bytes.fromhex("0102030405060708" * 3), algorithm="tdes")
        self.assertEqual(result["mode"], "strict")
        self.assertEqual(result["led_profile"], "quiet")
        self.assertEqual(settings.get_settings(connection), result)
        effects = result["effects"]
        effects["touch"]["color"] = "#aabbcc"
        emu.presence("approve")
        result = settings.set_settings(connection, effects=effects,
                      key=bytes.fromhex("0102030405060708" * 3), algorithm="tdes")
        self.assertEqual(result["effects"]["touch"]["color"], "#AABBCC")


if __name__ == "__main__":
    unittest.main()
