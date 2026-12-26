import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "hello.py"


class HelloOutputTest(unittest.TestCase):
    def test_hello_output(self):
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "Hello, World!\n")


if __name__ == "__main__":
    unittest.main()
