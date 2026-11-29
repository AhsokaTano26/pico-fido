"""Exercise CI failure propagation without installing packages or contacting GitHub."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class AutobuildTest(unittest.TestCase):
    def test_submodule_failure_stops_before_package_install_or_build(self):
        script = Path(os.environ.get("AUTOBUILD_SCRIPT", Path(__file__).resolve().parents[2] / "workflows/autobuild.sh"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            commands = root / "bin"
            commands.mkdir()
            for name, body in {
                "git": "exit 42",
                "sudo": 'touch "$SIDE_EFFECT"',
                "cmake": "exit 0",
                "make": "exit 0",
            }.items():
                stub = commands / name
                stub.write_text("#!/bin/sh\n" + body + "\n")
                stub.chmod(0o755)
            result = subprocess.run(["bash", str(script), "local"], cwd=root,
                                    env={**os.environ, "PATH": str(commands) + os.pathsep + os.environ["PATH"],
                                         "SIDE_EFFECT": str(root / "package-install-started")},
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 42, result.stderr)
            self.assertFalse((root / "package-install-started").exists())


if __name__ == "__main__":
    unittest.main()
