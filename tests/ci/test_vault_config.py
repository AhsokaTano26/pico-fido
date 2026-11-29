import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class VaultCIConfigTest(unittest.TestCase):
    def run_check(self, enrollment, passphrase):
        script = Path(__file__).resolve().parent / "check_vault_test_secrets.sh"
        with tempfile.TemporaryDirectory() as directory:
            export = Path(directory) / "environment"
            result = subprocess.run(["bash", str(script)], capture_output=True, text=True,
                                    env={**os.environ, "GITHUB_ENV": str(export),
                                         "PICO_FIDO_VAULT_ENROLLMENT_JSON": enrollment,
                                         "PICO_FIDO_VAULT_PASSPHRASE": passphrase})
            return result, export.read_text() if export.exists() else ""

    def test_no_credentials_explicitly_marks_only_enrollment_optional(self):
        result, exported = self.run_check("", "")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(exported, "PICO_FIDO_VAULT_OPTIONAL_ENROLLMENT=1\n")

    def test_complete_credentials_keep_enrollment_required(self):
        result, exported = self.run_check("fixture-json", "fixture-passphrase")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(exported, "")
        self.assertNotIn("fixture-passphrase", result.stdout + result.stderr)

    def test_partial_configuration_is_an_error(self):
        for enrollment, passphrase in (("fixture-json", ""), ("", "fixture-passphrase")):
            with self.subTest(enrollment=bool(enrollment)):
                result, exported = self.run_check(enrollment, passphrase)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(exported, "")


if __name__ == "__main__":
    unittest.main()
