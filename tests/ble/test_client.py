import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[2] / "tools/ble/fido_ble_client.py"
spec = importlib.util.spec_from_file_location("fido_ble_client", path)
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)


class FramingTests(unittest.TestCase):
    def test_roundtrip_boundaries(self):
        for size in [0, 1, 17, 18, 20, 36, 37, 1024]:
            with self.subTest(size=size):
                data = bytes(i % 256 for i in range(size))
                response = client.Response()
                packets = list(client.fragments(client.PING, data))
                for packet in packets[:-1]:
                    self.assertIsNone(response.feed(packet))
                self.assertEqual(response.feed(packets[-1]), (client.PING, data))

    def test_invalid_sequence(self):
        response = client.Response()
        response.feed(bytes([client.MSG, 0, 20]) + bytes(17))
        with self.assertRaises(ValueError):
            response.feed(b"\x01abc")

    def test_overlong_message(self):
        with self.assertRaises(ValueError):
            list(client.fragments(client.MSG, bytes(1025)))

    def test_response_length_mismatch(self):
        with self.assertRaises(ValueError):
            client.Response().feed(bytes([client.MSG, 0, 1, 1, 2]))


if __name__ == "__main__":
    unittest.main()
