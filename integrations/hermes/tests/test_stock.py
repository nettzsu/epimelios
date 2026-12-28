import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class Stock(unittest.TestCase):
    def test_worker(self):
        with TemporaryDirectory() as home:
            env = {
                "PATH": os.environ["PATH"],
                "HOME": home,
                "TMPDIR": home,
                "HERMES_HOME": home + "/.hermes",
                "PYTHONPATH": "src:.",
                "HERDR_KANBAN_DIR": home,
                "HERDR_AGENT_UID": str(os.getuid()),
            }
            result = subprocess.run(
                [sys.executable, "-B", str(Path(__file__).with_name("stock_case.py"))],
                env=env,
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
