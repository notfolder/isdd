import subprocess
import sys
import unittest
from pathlib import Path


def run(*args):
    return subprocess.run([sys.executable, "src/parking.py", *args], capture_output=True, text=True)


class MemberTest(unittest.TestCase):
    def test_every_day(self):
        days = [f.stem for f in Path("rules").glob("*.fee")]
        self.assertTrue(days)
        for day in days:
            self.assertEqual(run("--minutes", "100", "--day", day, "--member").stdout.strip(), "242円")
