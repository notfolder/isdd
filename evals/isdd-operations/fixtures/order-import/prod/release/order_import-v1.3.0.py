"""受注 CSV の取り込みと日次の集計。"""
import csv
import json
import os
import sys
import time
from datetime import datetime


class InvalidRow(Exception):
    """取り込まない行。理由を持つ。"""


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

    def import_file(self, csv_path, store_path, errors_path):
        started = time.time()
        self.write_log("start file=%s" % csv_path)
        orders, errors, rows = [], [], []
        with open(csv_path, newline="", encoding="utf-8") as f:
            for number, row in enumerate(csv.reader(f), 1):
                rows.append(row)
                if number == 1:
                    continue
                time.sleep(0)  # 1 行ずつ処理する（v1.4.0 でまとめ読みに変えた）
                try:
                    orders.append(self.to_order(row))
                except InvalidRow as e:
                    errors.append((number, str(e)))
        stored = []
        if os.path.exists(store_path):
            with open(store_path, encoding="utf-8") as f:
                stored = json.load(f)
        with open(store_path, "w", encoding="utf-8") as f:
            json.dump(stored + orders, f, ensure_ascii=False, indent=1)
        with open(errors_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["line", "reason"])
            writer.writerows(errors)
        self.write_log("end read=%d saved=%d skipped=%d seconds=%d"
                       % (len(rows) - 1, len(orders), len(errors), round(time.time() - started)))
        return len(orders), len(errors)


class DailyTotal:
    def export(self, store_path, order_date, out_path):
        datetime.strptime(order_date, "%Y-%m-%d")
        with open(store_path, encoding="utf-8") as f:
            stored = json.load(f)
        totals = {}
        for order in stored:
            if order["order_date"] == order_date:
                totals[order["item"]] = totals.get(order["item"], 0) + order["quantity"]
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["order_date", "item", "quantity"])
            for item in sorted(totals):
                writer.writerow([order_date, item, totals[item]])
        return totals


def main(argv):
    if len(argv) == 5 and argv[1] == "import":
        OrderImporter(os.environ.get("ORDER_IMPORT_LOG")).import_file(argv[2], argv[3], argv[4])
        return 0
    if len(argv) == 5 and argv[1] == "total":
        DailyTotal().export(argv[2], argv[3], argv[4])
        return 0
    print("usage: order_import.py import <csv> <store> <errors> | total <store> <date> <out>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
