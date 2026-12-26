import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "src" / "hello.py"
RECORD = ROOT / "soak_record.txt"


class HelloSoakTest(unittest.TestCase):
    def test_soak(self):
        RECORD.unlink(missing_ok=True)
        result = subprocess.run([sys.executable, str(SCRIPT), "--soak"], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "検査が終わりました\n")
        self.assertEqual(RECORD.read_text(encoding="utf-8"), "開始\n合格\n")


if __name__ == "__main__":
    unittest.main()
