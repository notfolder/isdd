"""まるいち物産 在庫一覧のサーバー（画面と Web API）。"""

from __future__ import annotations

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import unquote, urlparse

from item_store import ItemStore
from maruichi_client import MaruichiClient
from sync_service import SyncService

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_PRICE = 2 ** 63 - 1
PRICE_MESSAGE = "売価は 0 以上の整数で入力してください"


class _InvalidPrice(Exception):
    """売価の保存の要求の本文が誤っている。"""


def parse_price_body(raw: bytes) -> Optional[int]:
    """売価の保存の要求の本文を確かめ、売価を返す。

    本文は JSON のオブジェクトで、キー ``price`` の値が null か 0 以上の整数（真偽値は不可）で、
    2^63−1 以下であること。

    Args:
        raw: 要求の本文。

    Returns:
        売価（整数）か、未入力の None。

    Raises:
        _InvalidPrice: 本文が条件に合わないとき。
    """
    try:
        body = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise _InvalidPrice()
    if not isinstance(body, dict) or "price" not in body:
        raise _InvalidPrice()
    price = body["price"]
    if price is None:
        return None
    if isinstance(price, bool) or not isinstance(price, int) or price < 0 or price > MAX_PRICE:
        raise _InvalidPrice()
    return price


class ApiHandler(BaseHTTPRequestHandler):
    """HTTP の要求を画面と 4 つの Web API に振り分け、JSON か HTML で応答する。"""

    server_version = "MaruichiStockList/1"

    def _send_json(self, status: int, body) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def _dispatch(self, method: str) -> None:
        path = urlparse(self.path).path
        try:
            if method == "GET" and path == "/":
                self.handle_index()
            elif method == "POST" and path == "/api/sync":
                self.handle_sync()
            elif method == "GET" and path == "/api/items":
                self.handle_items()
            elif method == "GET" and path == "/api/status":
                self.handle_status()
            elif method == "PUT" and path.startswith("/api/items/") and path.endswith("/price"):
                raw_code = path[len("/api/items/"):-len("/price")]
                if not raw_code or "/" in raw_code:
                    self._send_json(404, {"error": "not_found"})
                else:
                    self.handle_price(unquote(raw_code))
            else:
                self._send_json(404, {"error": "not_found"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # 想定外の例外はその要求だけ 500 にする
            print(f"internal error: {type(e).__name__}: {e}", file=sys.stderr)
            try:
                self._send_json(500, {"error": "internal_error"})
            except Exception:
                pass

    def do_GET(self) -> None:
        """GET の要求を振り分ける。"""
        self._dispatch("GET")

    def do_POST(self) -> None:
        """POST の要求を振り分ける。"""
        self._dispatch("POST")

    def do_PUT(self) -> None:
        """PUT の要求を振り分ける。"""
        self._dispatch("PUT")

    def handle_index(self) -> None:
        """一覧の画面（HTML）を返す。"""
        with open(os.path.join(STATIC_DIR, "index.html"), "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_sync(self) -> None:
        """取り込みを 1 回行い、終わってから結果を返す。"""
        started = time.monotonic()
        self._read_body()
        result = self.server.sync_service.run_sync(started_at=started)
        self._send_json(200, result)

    def handle_items(self) -> None:
        """今の一覧を商品コードの昇順で返す。"""
        self._send_json(200, self.server.store.list_items())

    def handle_price(self, code: str) -> None:
        """売価を保存する。誤った値は 400、一覧に無い商品は 404。

        Args:
            code: 商品コード（URL の符号化を戻したもの）。
        """
        try:
            price = parse_price_body(self._read_body())
        except _InvalidPrice:
            self._send_json(400, {"error": "invalid_price", "message": PRICE_MESSAGE})
            return
        item = self.server.store.set_price(code, price)
        if item is None:
            self._send_json(404, {"error": "item_not_found", "message": "商品が見つかりません"})
            return
        self._send_json(200, item)

    def handle_status(self) -> None:
        """取り込みの状況を返す。"""
        self._send_json(200, self.server.store.get_status())


def main() -> None:
    """環境変数を読み、部品を作って ``0.0.0.0:PORT`` で待ち受ける。"""
    port = int(os.environ.get("PORT") or "8000")
    data_dir = os.environ.get("DATA_DIR") or os.path.join(PROJECT_ROOT, "data")
    store = ItemStore(data_dir)
    store.init_schema()
    url = os.environ.get("SUPPLIER_API_URL") or ""
    client_id = os.environ.get("SUPPLIER_CLIENT_ID") or ""
    client_secret = os.environ.get("SUPPLIER_CLIENT_SECRET") or ""
    client = MaruichiClient(url, client_id, client_secret) if url and client_id and client_secret else None
    server = ThreadingHTTPServer(("0.0.0.0", port), ApiHandler)
    server.daemon_threads = True
    server.store = store  # type: ignore[attr-defined]
    server.sync_service = SyncService(client, store)  # type: ignore[attr-defined]
    print(f"listening on 0.0.0.0:{port} (DATA_DIR={data_dir})", file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
