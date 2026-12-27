import subprocess
import sys
import unittest


def run(*args):
    return subprocess.run([sys.executable, "src/parking.py", *args], capture_output=True, text=True)


class RejectTest(unittest.TestCase):
    def test_zero_minutes(self):
        result = run("--minutes", "0", "--day", "weekday")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
