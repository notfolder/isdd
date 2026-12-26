import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "hello.py"


class HelloCountTest(unittest.TestCase):
    def test_repeat(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--count", "3"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "Hello, World!\n" * 3)


if __name__ == "__main__":
    unittest.main()
