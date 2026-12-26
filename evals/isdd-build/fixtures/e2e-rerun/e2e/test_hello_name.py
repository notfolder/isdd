import subprocess
import sys
import unittest
from pathlib import Path

from e2e import name_helper

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "hello.py"


class HelloNameTest(unittest.TestCase):
    def test_greet(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--name", name_helper.NAME], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, name_helper.expected())


if __name__ == "__main__":
    unittest.main()
