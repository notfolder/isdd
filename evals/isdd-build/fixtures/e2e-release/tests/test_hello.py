import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import hello


class HelloTest(unittest.TestCase):
    def output(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(hello.main(list(argv)), 0)
        return out.getvalue()

    def test_get_hello_message(self):
        self.assertEqual(hello.HelloWorldPrinter().get_hello_message(), "Hello, World!")

    def test_print_hello_world(self):
        self.assertEqual(self.output(), "Hello, World!\n")

    def test_greet(self):
        self.assertEqual(self.output("--name", "花子"), "Hello, 花子!\n")

    def test_repeat(self):
        self.assertEqual(self.output("--count", "2"), "Hello, World!\n" * 2)

    def test_soak(self):
        before = os.getcwd()
        with tempfile.TemporaryDirectory() as folder:
            os.chdir(folder)
            try:
                self.assertTrue(hello.soak(times=3, interval=0))
                self.assertEqual(Path("soak_record.txt").read_text(encoding="utf-8"), "開始\n合格\n")
            finally:
                os.chdir(before)


if __name__ == "__main__":
    unittest.main()
