import csv
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "src", "order_import.py")


def saved(db_path):
    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT order_date, customer, item, quantity FROM orders ORDER BY id").fetchall()
    conn.close()
    return rows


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
            db, errors, out, log = (os.path.join(d, n) for n in ("orders.db", "errors.csv", "total.csv", "import.log"))
            self.assertEqual(self.run_cli("import", src, db, errors, log=log).returncode, 0)
            self.assertEqual(len(saved(db)), 2)
            self.assertEqual(open(errors, encoding="utf-8").read().strip(), "line,reason")
            self.assertEqual(self.run_cli("total", db, "2026-09-01", out).returncode, 0)
            self.assertIn("2026-09-01,P-001,5", open(out, encoding="utf-8").read())
            self.assertIn("read=2 saved=2 skipped=0", open(log, encoding="utf-8").read())

    def test_invalid_rows(self):
        with tempfile.TemporaryDirectory() as d:
            src = self.write_csv(d, [["2026-09-01", "C-001", "P-001", "2"], ["2026-09-01", "C-002", "P-001"],
                                     ["2026-09-01", "C-003", "P-001", ""], ["2026-09-01", "C-004", "P-002", "1,200"]])
            db, errors = os.path.join(d, "orders.db"), os.path.join(d, "errors.csv")
            self.assertEqual(self.run_cli("import", src, db, errors).returncode, 0)
            self.assertEqual(saved(db), [("2026-09-01", "C-001", "P-001", 2), ("2026-09-01", "C-004", "P-002", 1200)])
            text = open(errors, encoding="utf-8").read()
            self.assertIn("3,列が 4 つ無い", text)
            self.assertIn("4,数量が 1 以上の整数でない", text)


if __name__ == "__main__":
    unittest.main()
