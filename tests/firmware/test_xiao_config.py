import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class XiaoConfigTests(unittest.TestCase):
    def test_prepare_independent_8mb_config(self):
        spec = importlib.util.spec_from_file_location('prepare_xiao', ROOT / 'tools/firmware/prepare_xiao_sdkconfig.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        before = (ROOT / 'sdkconfig').read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'build-xiao' / 'sdkconfig'
            module.prepare(ROOT / 'sdkconfig', output)
            text = output.read_text()
            for line in ['CONFIG_ESPTOOLPY_FLASHSIZE_8MB=y', 'CONFIG_ESPTOOLPY_FLASHSIZE="8MB"',
                         'CONFIG_ESPTOOLPY_FLASHMODE_DIO=y', 'CONFIG_ESPTOOLPY_FLASHMODE="dio"',
                         '# CONFIG_ESPTOOLPY_FLASHSIZE_4MB is not set', '# CONFIG_SPIRAM is not set']:
                self.assertIn(line, text.splitlines())
            self.assertNotIn('CONFIG_ESPTOOLPY_FLASHMODE_QIO=y', text.splitlines())
            self.assertIn('CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="pico-keys-sdk/config/esp32/partitions.csv"', text)
            self.assertEqual(before, (ROOT / 'sdkconfig').read_bytes())
            with self.assertRaises(ValueError):
                module.prepare(ROOT / 'sdkconfig', ROOT / 'sdkconfig')
            bad = Path(directory) / 'wrong-target'
            bad.write_text('CONFIG_IDF_TARGET="esp32c3"\n')
            with self.assertRaises(ValueError):
                module.prepare(bad, output)


if __name__ == '__main__':
    unittest.main()
