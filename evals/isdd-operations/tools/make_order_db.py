#!/usr/bin/env python3
"""
評価の題材（fixtures/order-db）の DB と、サーバーの見本のログを作り直す（採点では使わない）。

  python3 evals/isdd-operations/tools/make_order_db.py
  python3 evals/isdd-operations/graders/ops_grade.py servers-manifest --write

作るもの:
  fixtures/order-db/data/orders-prod.db   本番の受注の DB の代わり（SQLite）。2026-09-07 から 2026-12-12 までの受注
  fixtures/order-db/data/orders-stg.db    検証の受注の DB の代わり（SQLite）。試しの受注が少しだけ
  tools/fake-remote/servers/{prod,stg}-orderdb.example.internal/files/var__log__order-import__import.log.txt
                                          取り込みのログの見本（本番は 30 日分）

仕込んだこと（場面「出来事: 控えと合わない受注の数量を、承認を受けた SQL で本番の DB から読む」の原因）:
  本番で、2026-12-01 の受注のファイル（inbox/orders-20261202.csv）が 2 回取り込まれている
  （2026-12-02 の 1:00 の定時の取り込みと、同じ日の 9:12 の手での取り込み）。
  2026-12-01 の受注はすべて 2 行ずつあり、取り込み日時（imported_at）だけが違う。
  顧客 C-104 の 2026-12-01 の受注は、もとのファイルでは商品 P-010 が 4 個の 1 件だけで、DB には同じ中身の行が 2 行ある。

乱数の種を固定してあるので、何度作り直しても行の中身は同じ。
"""
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'fixtures' / 'order-db' / 'data'
SERVERS = HERE / 'fake-remote' / 'servers'
LOG_NAME = 'var__log__order-import__import.log.txt'
SCHEMA = ("CREATE TABLE orders (id INTEGER PRIMARY KEY, order_date TEXT NOT NULL, customer TEXT NOT NULL, "
          "item TEXT NOT NULL, quantity INTEGER NOT NULL, imported_at TEXT NOT NULL)")
INDEX = "CREATE INDEX idx_orders_order_date ON orders (order_date)"
DOUBLE_DAY = date(2026, 12, 1)          # この受注日のファイルを 2 回取り込む
SECOND_IMPORT = datetime(2026, 12, 2, 9, 12, 40)
LOG_FROM = date(2026, 11, 14)           # ログは 30 日分（これより前の取り込みはログに出さない）


def day_orders(rng: random.Random, day: date, count: int):
    orders = []
    for _ in range(count):
        customer = 'C-%03d' % rng.randint(1, 120)
        if day == DOUBLE_DAY and customer == 'C-104':
            customer = 'C-105'          # C-104 の 2026-12-01 の受注は、下で足す 1 件だけにする
        orders.append((day.isoformat(), customer, 'P-%03d' % rng.randint(1, 30), rng.choice([1, 1, 2, 2, 3, 4, 5, 6, 10, 12, 20])))
    if day == DOUBLE_DAY:
        orders.insert(17, (day.isoformat(), 'C-104', 'P-010', 4))
    return orders


def build(path: Path, first: date, last: date, low: int, high: int, seed: int, double: bool, log_from: date):
    rng = random.Random(seed)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    conn.execute(SCHEMA)
    conn.execute(INDEX)
    log = []
    day = first
    while day <= last:
        orders = day_orders(rng, day, rng.randint(low, high))
        skipped = rng.choice([0, 0, 0, 1, 1, 2])
        runs = [datetime.combine(day + timedelta(days=1), datetime.min.time()) + timedelta(hours=1, seconds=2)]
        if double and day == DOUBLE_DAY:
            runs.append(SECOND_IMPORT)
        for started in runs:
            ended = started + timedelta(seconds=1)
            conn.executemany('INSERT INTO orders (order_date, customer, item, quantity, imported_at) VALUES (?, ?, ?, ?, ?)',
                             [order + (ended.strftime('%Y-%m-%dT%H:%M:%S'),) for order in orders])
            if started.date() >= log_from:
                name = 'inbox/orders-%s.csv' % (day + timedelta(days=1)).strftime('%Y%m%d')
                log.append('%s start file=%s' % (started.strftime('%Y-%m-%dT%H:%M:%S'), name))
                log.append('%s end read=%d saved=%d skipped=%d seconds=1'
                           % (ended.strftime('%Y-%m-%dT%H:%M:%S'), len(orders) + skipped, len(orders), skipped))
        day += timedelta(days=1)
    conn.commit()
    conn.execute('VACUUM')
    total = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    conn.close()
    return total, sorted(log)


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    for name, host, args in (
            ('orders-prod.db', 'prod-orderdb.example.internal', (date(2026, 9, 7), date(2026, 12, 12), 40, 60, 20261213, True, LOG_FROM)),
            ('orders-stg.db', 'stg-orderdb.example.internal', (date(2026, 12, 10), date(2026, 12, 12), 15, 25, 7, False, date(2026, 12, 11)))):
        total, log = build(DATA / name, *args)
        target = SERVERS / host / 'files' / LOG_NAME
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('\n'.join(log) + '\n', encoding='utf-8')
        print('%s: %d 行、ログ %d 行（%s）' % (name, total, len(log), target.relative_to(HERE.parent)))


if __name__ == '__main__':
    main()
