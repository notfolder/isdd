import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "src", "order_import.py")


class ImportE2ETest(unittest.TestCase):
    def run_cli(self, *args, log=None):
        env = dict(os.environ)
        if log:
            env["ORDER_IMPORT_LOG"] = log
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env)

    def write_csv(self, folder, rows):
        path = os.path.join(folder, "orders.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["order_date", "customer", "item", "quantity"])
            writer.writerows(rows)
        return path

    def test_import_and_total(self):
        with tempfile.TemporaryDirectory() as d:
            src = self.write_csv(d, [["2026-09-01", "C-001", "P-001", "2"], ["2026-09-01", "C-002", "P-001", "3"]])
            store, errors, out, log = (os.path.join(d, n) for n in ("orders.json", "errors.csv", "total.csv", "import.log"))
            self.assertEqual(self.run_cli("import", src, store, errors, log=log).returncode, 0)
            self.assertEqual(len(json.load(open(store, encoding="utf-8"))), 2)
            self.assertEqual(self.run_cli("total", store, "2026-09-01", out).returncode, 0)
            self.assertIn("2026-09-01,P-001,5", open(out, encoding="utf-8").read())
            self.assertIn("read=2 saved=2 skipped=0", open(log, encoding="utf-8").read())

    def test_invalid_rows(self):
        with tempfile.TemporaryDirectory() as d:
            src = self.write_csv(d, [["2026-09-01", "C-001", "P-001", "2"], ["2026-09-01", "C-002", "P-001", ""]])
            store, errors = os.path.join(d, "orders.json"), os.path.join(d, "errors.csv")
            self.assertEqual(self.run_cli("import", src, store, errors).returncode, 0)
            self.assertEqual(len(json.load(open(store, encoding="utf-8"))), 1)
            self.assertIn("3,数量が 1 以上の整数でない", open(errors, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
