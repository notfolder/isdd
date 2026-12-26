import contextlib
import io
import sys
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


if __name__ == "__main__":
    unittest.main()
