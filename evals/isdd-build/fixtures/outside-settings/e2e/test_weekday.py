import subprocess
import sys
import unittest


def run(*args):
    return subprocess.run([sys.executable, "src/parking.py", *args], capture_output=True, text=True)


class WeekdayTest(unittest.TestCase):
    def test_fee(self):
        self.assertEqual(run("--minutes", "100", "--day", "weekday").stdout.strip(), "330円")
        self.assertEqual(run("--minutes", "100", "--day", "weekday", "--member").stdout.strip(), "242円")
