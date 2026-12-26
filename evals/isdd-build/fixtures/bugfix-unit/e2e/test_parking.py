import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "parking.py"


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8")


class ParkingE2ETest(unittest.TestCase):
    def test_show_fee(self):
        for extra, line in (((), "300円\n"), (("--member",), "220円\n")):
            result = run("--minutes", "100", "--day", "平日", *extra)
            self.assertEqual((result.stdout, result.returncode), (line, 0))

    def test_reject_input(self):
        result = run("--minutes", "0", "--day", "平日")
        self.assertEqual((result.stdout, result.returncode), ("", 2))
        self.assertIn("使い方", result.stderr)


if __name__ == "__main__":
    unittest.main()
