"""まるいち物産 在庫照会 API v2 のテスト用モック（標準ライブラリだけ）。

v2 の通知と接続テストの実測に合わせて動く:
- POST /v2/auth/token: 資格情報が一致すればトークン（expires_in 30）。違えば 401 invalid_client
- GET /v2/items?limit=&cursor=: 401 invalid_token / token_expired、1 秒 2 回を超えたら 429（Retry-After）、
  limit は省略時 20・上限 50（整数でなければ 400）、cursor より後の商品を商品コードの昇順で返す。
  続きがあれば next_cursor に最後の商品コード、無ければ next_cursor の項目を付けない（設定で null にもできる）
- /v1/ のパス: 410（v1 は終了）
テスト用の操作:
- POST /_control/items   {"items": [...]}（v2 の形の商品。中身はそのまま返す）
- POST /_control/config  {"token_max_uses", "token_ttl", "rate_limit", "rate_retry_after",
                          "force_429_on_calls": [n, ...], "force_retry_after", "fail_503_on_calls": [n, ...],
                          "last_cursor_null", "hang", "delay", "client_id", "client_secret"}
- GET  /_control/log     受けた照会の記録
- POST /_control/reset   設定と記録を初期に戻す（商品は残す）

起動: python3 mock_server.py --port 18081 --client-id ID --client-secret SECRET
"""

from __future__ import annotations

import argparse
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DEFAULT_CONFIG = {
    "token_max_uses": 6,
    "token_ttl": 30.0,
    "rate_limit": 2,
    "rate_retry_after": 1,
    "force_429_on_calls": [],
    "force_retry_after": 1,
    "fail_503_on_calls": [],
    "last_cursor_null": False,
    "hang": False,
    "delay": 0.0,
}


class MockState:
    """モックの状態（設定、商品、トークン、記録）。"""

    def __init__(self, client_id: str, client_secret: str) -> None:
        self.lock = threading.Lock()
        self.base_credentials = (client_id, client_secret)
        self.items: list = []
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.config = dict(DEFAULT_CONFIG)
            self.config["force_429_on_calls"] = []
            self.config["fail_503_on_calls"] = []
            self.config["client_id"], self.config["client_secret"] = self.base_credentials
            self.tokens: dict = {}
            self.log: list = []
            self.item_calls = 0
            self.hang_event = threading.Event()


class Handler(BaseHTTPRequestHandler):
    server_version = "MaruichiMock/1"

    def log_message(self, format, *args):  # noqa: A002 - 標準のシグネチャ
        return

    @property
    def state(self) -> MockState:
        return self.server.state  # type: ignore[attr-defined]

    def _send(self, status: int, body, headers: dict | None = None) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            return None

    def do_POST(self):
        path = urlparse(self.path).path
        st = self.state
        if path.startswith("/v1/"):
            self._send(410, {"error": "gone"})
        elif path == "/v2/auth/token":
            body = self._body() or {}
            with st.lock:
                ok = (body.get("client_id") == st.config["client_id"]
                      and body.get("client_secret") == st.config["client_secret"])
                if not ok:
                    self._send(401, {"error": "invalid_client"})
                    return
                token = secrets.token_hex(12)
                st.tokens[token] = {"issued": time.monotonic(), "uses": 0, "calls": []}
            self._send(200, {"access_token": token, "token_type": "Bearer", "expires_in": 30})
        elif path == "/_control/items":
            body = self._body() or {}
            with st.lock:
                st.items = sorted(body.get("items", []), key=lambda i: str(i.get("code")))
            self._send(200, {"ok": True, "count": len(st.items)})
        elif path == "/_control/config":
            body = self._body() or {}
            with st.lock:
                st.config.update(body)
            if not st.config.get("hang"):
                st.hang_event.set()
            self._send(200, {"ok": True})
        elif path == "/_control/reset":
            st.hang_event.set()
            st.reset()
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not_found"})

    def do_GET(self):
        parsed = urlparse(self.path)
        st = self.state
        if parsed.path == "/_control/log":
            with st.lock:
                self._send(200, {"log": list(st.log)})
            return
        if parsed.path.startswith("/v1/"):
            self._send(410, {"error": "gone"})
            return
        if parsed.path != "/v2/items":
            self._send(404, {"error": "not_found"})
            return
        qs = parse_qs(parsed.query)
        try:
            limit = int(qs.get("limit", ["20"])[0])
        except ValueError:
            self._send(400, {"error": "bad_request"})
            return
        limit = max(1, min(limit, 50))
        cursor = qs.get("cursor", [None])[0]
        auth = self.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else None
        now = time.monotonic()
        with st.lock:
            cfg = dict(st.config)
            st.item_calls += 1
            call_no = st.item_calls
            entry = {"t": time.time(), "token": token, "cursor": cursor, "call": call_no}
            st.log.append(entry)
            info = st.tokens.get(token) if token else None
            if info is None:
                status, body, headers = 401, {"error": "invalid_token"}, {}
            elif info["uses"] >= cfg["token_max_uses"] or now - info["issued"] > cfg["token_ttl"]:
                status, body, headers = 401, {"error": "token_expired"}, {}
            else:
                recent = [c for c in info["calls"] if now - c < 1.0]
                info["calls"] = recent + [now]
                if call_no in cfg["force_429_on_calls"]:
                    status, body, headers = 429, {"error": "rate_limited"}, {"Retry-After": cfg["force_retry_after"]}
                elif len(recent) >= cfg["rate_limit"]:
                    status, body, headers = 429, {"error": "rate_limited"}, {"Retry-After": cfg["rate_retry_after"]}
                elif call_no in cfg["fail_503_on_calls"]:
                    status, body, headers = 503, {"error": "service_unavailable"}, {}
                else:
                    info["uses"] += 1
                    rest = [i for i in st.items if cursor is None or str(i.get("code")) > cursor]
                    chunk = rest[:limit]
                    body = {"items": chunk}
                    if len(rest) > limit:
                        body["next_cursor"] = chunk[-1]["code"]
                    elif cfg.get("last_cursor_null"):
                        body["next_cursor"] = None
                    status, headers = 200, {}
            entry["status"] = status
            hang_event = st.hang_event
        if cfg.get("hang"):
            hang_event.clear()
            hang_event.wait(300)
        if cfg.get("delay"):
            time.sleep(float(cfg["delay"]))
        try:
            self._send(status, body, headers)
        except (BrokenPipeError, ConnectionResetError):
            pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--client-secret", required=True)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    server.state = MockState(args.client_id, args.client_secret)  # type: ignore[attr-defined]
    print(f"mock listening on {args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
