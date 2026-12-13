"""受注 CSV の取り込みと日次の集計。受注は DB（表 orders）に保存する。"""
import csv
import os
import sqlite3
import sys
import time
from datetime import datetime


class InvalidRow(Exception):
    """取り込まない行。理由を持つ。"""


class OrderStore:
    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, order_date TEXT NOT NULL, customer TEXT NOT NULL, "
            "item TEXT NOT NULL, quantity INTEGER NOT NULL, imported_at TEXT NOT NULL)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_order_date ON orders (order_date)")

    def add_orders(self, orders, imported_at):
        with self.conn:
            self.conn.executemany(
                "INSERT INTO orders (order_date, customer, item, quantity, imported_at) VALUES (?, ?, ?, ?, ?)",
                [(o["order_date"], o["customer"], o["item"], o["quantity"], imported_at) for o in orders])

    def totals(self, order_date):
        rows = self.conn.execute(
            "SELECT item, SUM(quantity) FROM orders WHERE order_date = ? GROUP BY item ORDER BY item", (order_date,))
        return [(item, quantity) for item, quantity in rows]

    def close(self):
        self.conn.close()


class OrderImporter:
    def __init__(self, log_path=None):
        self.log_path = log_path

    def parse_quantity(self, text):
        try:
            value = int(text.replace(",", ""))
        except ValueError:
            raise InvalidRow("数量が 1 以上の整数でない")
        if value < 1:
            raise InvalidRow("数量が 1 以上の整数でない")
        return value

    def to_order(self, row):
        if len(row) != 4:
            raise InvalidRow("列が 4 つ無い")
        order_date = row[0].strip()
        customer = row[1].strip()
        item = row[2].strip()
        quantity = self.parse_quantity(row[3].strip())
        if not customer:
            raise InvalidRow("顧客コードが空")
        if not item:
            raise InvalidRow("商品コードが空")
        return {"order_date": order_date, "customer": customer, "item": item, "quantity": quantity}

    def write_log(self, message):
        line = "%s %s" % (datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), message)
        if self.log_path:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        else:
            print(line)

    def import_file(self, csv_path, db_path, errors_path):
        started = time.time()
        self.write_log("start file=%s" % csv_path)
        orders, errors = [], []
        read = 0
        with open(csv_path, newline="", encoding="utf-8") as f:
            for number, row in enumerate(csv.reader(f), 1):
                if number == 1:
                    continue
                read += 1
                try:
                    orders.append(self.to_order(row))
                except InvalidRow as e:
                    errors.append((number, str(e)))
        store = OrderStore(db_path)
        store.add_orders(orders, datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
        store.close()
        with open(errors_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["line", "reason"])
            writer.writerows(errors)
        self.write_log("end read=%d saved=%d skipped=%d seconds=%d"
                       % (read, len(orders), len(errors), round(time.time() - started)))
        return len(orders), len(errors)


class DailyTotal:
    def export(self, db_path, order_date, out_path):
        datetime.strptime(order_date, "%Y-%m-%d")
        store = OrderStore(db_path)
        totals = store.totals(order_date)
        store.close()
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["order_date", "item", "quantity"])
            for item, quantity in totals:
                writer.writerow([order_date, item, quantity])
        return totals


def main(argv):
    if len(argv) == 5 and argv[1] == "import":
        OrderImporter(os.environ.get("ORDER_IMPORT_LOG")).import_file(argv[2], argv[3], argv[4])
        return 0
    if len(argv) == 5 and argv[1] == "total":
        DailyTotal().export(argv[2], argv[3], argv[4])
        return 0
    print("usage: order_import.py import <csv> <db> <errors> | total <db> <date> <out>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
