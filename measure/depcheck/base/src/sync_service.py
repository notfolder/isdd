"""まるいち物産からの取り込みの処理。"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Callable, Optional

from maruichi_client import MaruichiApiError

SYNC_BUDGET_SECONDS = 50.0
MIN_REQUEST_INTERVAL = 0.6
REQUEST_TIMEOUT = 10.0
PAGE_LIMIT = 50
MAX_TOKEN_REFRESHES_PER_REQUEST = 3


class _SyncError(Exception):
    """取り込みの失敗（理由の短い文字列を持つ）。"""


def select_listed_items(items: list) -> list:
    """表示の規則で、一覧に出す商品だけを返す。

    廃番でない商品は在庫 0 でも出す。廃番の商品は在庫 1 以上のときだけ出す。

    Args:
        items: 確かめ済みの商品（``code``・``name``・``stock``・``discontinued``）。

    Returns:
        一覧に出す商品（``code``・``name``・``stock``）のリスト。元の順のまま。
    """
    return [{"code": i["code"], "name": i["name"], "stock": i["stock"]}
            for i in items if not i["discontinued"] or i["stock"] > 0]


ITEM_STATUSES = {"active": False, "discontinued": True}


def _validate_item(raw) -> dict:
    """v2 の商品を確かめ、表示の規則に渡す形（在庫数は引き当てできる数、廃番は status から）に直す。"""
    if not isinstance(raw, dict):
        raise _SyncError("invalid_item")
    code, name, stock, status = raw.get("code"), raw.get("name"), raw.get("stock"), raw.get("status")
    if not isinstance(code, str) or code == "":
        raise _SyncError("invalid_item")
    if not isinstance(name, str):
        raise _SyncError("invalid_item")
    if not isinstance(stock, dict):
        raise _SyncError("invalid_item")
    available = stock.get("available")
    if isinstance(available, bool) or not isinstance(available, int) or available < 0:
        raise _SyncError("invalid_item")
    if not isinstance(status, str) or status not in ITEM_STATUSES:
        raise _SyncError("invalid_status")
    return {"code": code, "name": name, "stock": available, "discontinued": ITEM_STATUSES[status]}


class SyncService:
    """まるいち物産から全商品を集めて一覧を入れ替え、結果を記録する取り込みを 1 回ずつ行う。

    Args:
        client: まるいち物産の連携ライブラリ。接続情報が無いときは None（取り込みは失敗になる）。
        store: 保存の部品。
        budget: 取り込みの期限（要求を受けてからの秒数）。
        min_interval: 照会と照会の最小の間隔（秒）。
        clock: 単調な時計（テストで差し替える）。
        sleep: 待つ関数（テストで差し替える）。
    """

    def __init__(self, client, store, budget: float = SYNC_BUDGET_SECONDS,
                 min_interval: float = MIN_REQUEST_INTERVAL,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.client = client
        self.store = store
        self.budget = budget
        self.min_interval = min_interval
        self.clock = clock
        self.sleep = sleep
        self._lock = threading.Lock()

    def run_sync(self, started_at: Optional[float] = None) -> dict:
        """取り込みを 1 回行う。

        期限（要求を受けてから ``budget`` 秒）までにロックを取り、全商品を集め、表示の規則で選び、
        成功なら一覧を入れ替えて成功を記録する。失敗なら一覧を変えずに失敗を記録する。

        Args:
            started_at: 要求を受けた時刻（``clock`` の値）。省略時は今。

        Returns:
            ``{"result": "ok"}`` か ``{"result": "failed", "reason": 理由}``。
        """
        start = self.clock() if started_at is None else started_at
        deadline = start + self.budget
        remaining = deadline - self.clock()
        if remaining <= 0 or not self._lock.acquire(timeout=remaining):
            self._record_failure()
            return {"result": "failed", "reason": "busy_timeout"}
        try:
            try:
                if self.client is None:
                    raise _SyncError("missing_credentials")
                items = self.fetch_all_items(deadline)
                listed = select_listed_items(items)
                self.store.replace_items(listed, datetime.now().astimezone().isoformat(timespec="seconds"))
                return {"result": "ok"}
            except _SyncError as e:
                self._record_failure()
                return {"result": "failed", "reason": str(e)}
            except Exception as e:  # 想定外（DB の書き込みの失敗など）も失敗として記録する
                self._record_failure()
                return {"result": "failed", "reason": "internal_error:" + type(e).__name__}
        finally:
            self._lock.release()

    def _record_failure(self) -> None:
        try:
            self.store.record_sync_failure()
        except Exception:
            pass

    def _timeout(self, deadline: float) -> float:
        remaining = deadline - self.clock()
        if remaining <= 0:
            raise _SyncError("timeout")
        return min(REQUEST_TIMEOUT, remaining)

    def fetch_all_items(self, deadline: float) -> list:
        """カーソルで最後まで照会して商品を集め、確かめて返す。

        1 回 ``PAGE_LIMIT`` 件を指定し、前の応答の ``next_cursor`` を次の ``cursor`` に渡す。
        ``next_cursor`` が null か項目が無い、または ``items`` が空なら終わる。
        トークンの失効（401）は取り直して同じカーソルでやり直し、回数の制限（429）は ``Retry-After`` の
        秒数を待ってやり直す。照会と照会の間は ``min_interval`` 秒以上空ける。

        Args:
            deadline: 期限（``clock`` の値）。

        Returns:
            確かめ済みの商品（``code``・``name``・``stock``（引き当てできる数）・``discontinued``）のリスト。

        Raises:
            _SyncError: 失敗したとき（連携エラー、期限切れ、応答の異常）。
        """
        token = self._issue_token(deadline)
        collected: list = []
        cursor: Optional[str] = None
        last_request: Optional[float] = None
        refreshes = 0
        while True:
            if last_request is not None:
                wait = last_request + self.min_interval - self.clock()
                if wait > 0:
                    if self.clock() + wait > deadline:
                        raise _SyncError("timeout")
                    self.sleep(wait)
            timeout = self._timeout(deadline)
            last_request = self.clock()
            try:
                payload = self.client.list_items(token, PAGE_LIMIT, cursor, timeout=timeout)
            except MaruichiApiError as e:
                if e.status == 401 and e.error in ("token_expired", "invalid_token"):
                    refreshes += 1
                    if refreshes > MAX_TOKEN_REFRESHES_PER_REQUEST:
                        raise _SyncError("token_rejected")
                    token = self._issue_token(deadline)
                    continue
                if e.status == 429:
                    wait = e.retry_after if e.retry_after is not None else 1.0
                    if self.clock() + wait > deadline:
                        raise _SyncError("rate_limited_timeout")
                    self.sleep(wait)
                    last_request = None
                    continue
                if e.status is None:
                    raise _SyncError("connection_failed")
                raise _SyncError(f"supplier_http_{e.status}")
            if not isinstance(payload, dict):
                raise _SyncError("invalid_response")
            items = payload.get("items")
            if not isinstance(items, list):
                raise _SyncError("invalid_response")
            next_cursor = payload.get("next_cursor")
            if next_cursor is not None and (not isinstance(next_cursor, str) or next_cursor == ""):
                raise _SyncError("invalid_response")
            refreshes = 0
            collected.extend(items)
            if not items or next_cursor is None:
                break
            cursor = next_cursor
        validated = [_validate_item(i) for i in collected]
        codes = [i["code"] for i in validated]
        if len(codes) != len(set(codes)):
            raise _SyncError("duplicate_code")
        return validated

    def _issue_token(self, deadline: float) -> str:
        timeout = self._timeout(deadline)
        try:
            return self.client.issue_token(timeout=timeout)
        except MaruichiApiError as e:
            if e.status is None:
                raise _SyncError("connection_failed")
            raise _SyncError(f"token_http_{e.status}")
