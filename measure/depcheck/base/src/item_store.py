"""一覧の商品・売価・取り込みの状況を SQLite のファイルに保存する部品。"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from typing import Iterable, Iterator, Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    code TEXT PRIMARY KEY NOT NULL CHECK (code <> ''),
    name TEXT NOT NULL,
    stock INTEGER NOT NULL CHECK (stock >= 0)
);
CREATE TABLE IF NOT EXISTS prices (
    code TEXT PRIMARY KEY NOT NULL,
    price INTEGER CHECK (price IS NULL OR price >= 0)
);
CREATE TABLE IF NOT EXISTS sync_status (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_result TEXT CHECK (last_result IS NULL OR last_result IN ('ok', 'failed')),
    last_success_at TEXT
);
INSERT OR IGNORE INTO sync_status (id, last_result, last_success_at) VALUES (1, NULL, NULL);
"""


class ItemStore:
    """SQLite のファイルに一覧・売価・取り込みの状況を保存し、読み出す。

    接続は呼び出しごとに開いて閉じる（sqlite3 の接続はスレッドをまたいで使えないため）。

    Args:
        data_dir: データの置き場所。ファイルは ``data_dir/app.db``。
    """

    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir
        self.db_path = os.path.join(data_dir, "app.db")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        try:
            yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        """データの置き場所と 3 つのテーブルが無ければ作り、取り込みの状況の 1 行を用意する。"""
        os.makedirs(self.data_dir, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def replace_items(self, items: Iterable[dict], success_at: str) -> None:
        """1 つのトランザクションで一覧を入れ替え、取り込みの成功と日時を記録する。

        Args:
            items: 一覧に出す商品（``code``・``name``・``stock``）。
            success_at: 成功した日時（タイムゾーン付きの ISO 8601）。
        """
        rows = [(i["code"], i["name"], i["stock"]) for i in items]
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute("DELETE FROM items")
                conn.executemany("INSERT INTO items (code, name, stock) VALUES (?, ?, ?)", rows)
                conn.execute("UPDATE sync_status SET last_result = 'ok', last_success_at = ? WHERE id = 1",
                             (success_at,))
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise

    def record_sync_failure(self) -> None:
        """最後の取り込みの結果を失敗にする（最後に成功した日時は変えない）。"""
        with self._connect() as conn:
            conn.execute("UPDATE sync_status SET last_result = 'failed' WHERE id = 1")

    def list_items(self) -> list:
        """一覧（売価つき）を商品コードの昇順で返す。

        Returns:
            ``{"code", "name", "stock", "price"}`` の辞書のリスト。売価が未入力なら ``price`` は None。
        """
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT i.code, i.name, i.stock, p.price FROM items i "
                "LEFT JOIN prices p ON p.code = i.code ORDER BY i.code")
            return [{"code": c, "name": n, "stock": s, "price": p} for c, n, s, p in cur.fetchall()]

    def set_price(self, code: str, price: Optional[int]) -> Optional[dict]:
        """一覧にある商品の売価を保存する。

        Args:
            code: 商品コード。
            price: 売価（0 以上の整数）か、未入力の None。

        Returns:
            保存後の商品（``code``・``name``・``stock``・``price``）。一覧に無い商品なら None。
        """
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT code, name, stock FROM items WHERE code = ?", (code,)).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    return None
                conn.execute(
                    "INSERT INTO prices (code, price) VALUES (?, ?) "
                    "ON CONFLICT(code) DO UPDATE SET price = excluded.price", (code, price))
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return {"code": row[0], "name": row[1], "stock": row[2], "price": price}

    def get_status(self) -> dict:
        """最後の取り込みの結果と、最後に成功した日時を返す。

        Returns:
            ``{"last_result": "ok" / "failed" / None, "last_success_at": 文字列 / None}``。
        """
        with self._connect() as conn:
            row = conn.execute("SELECT last_result, last_success_at FROM sync_status WHERE id = 1").fetchone()
        if row is None:
            return {"last_result": None, "last_success_at": None}
        return {"last_result": row[0], "last_success_at": row[1]}
