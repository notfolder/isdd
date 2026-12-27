import subprocess
import sys
import unittest


def run(*args):
    return subprocess.run([sys.executable, "src/parking.py", *args], capture_output=True, text=True)


class HolidayTest(unittest.TestCase):
    def test_max_fee(self):
        self.assertEqual(run("--minutes", "571", "--day", "holiday").stdout.strip(), "1800円")
