"""まるいち物産 在庫照会 API の薄いクライアント。

外部 API のエンドポイントを 1 対 1 でメソッドにしたもの。トークンの取り直し、待ち、
ページ送りなどの業務の処理は持たない（呼び出し側が行う）。
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional


class MaruichiApiError(Exception):
    """まるいち物産の呼び出しの失敗。

    Attributes:
        status: HTTP の状態コード。接続できない・時間切れ・応答が読めないときは None。
        error: 応答の JSON の ``error`` の値（無ければ None）。
        retry_after: ``Retry-After`` ヘッダーの秒数（無い・読めなければ None）。
    """

    def __init__(self, message: str, status: Optional[int] = None,
                 error: Optional[str] = None, retry_after: Optional[float] = None) -> None:
        super().__init__(message)
        self.status = status
        self.error = error
        self.retry_after = retry_after


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    try:
        seconds = float(value.strip())
    except ValueError:
        return None
    if seconds < 0:
        return None
    return seconds


class MaruichiClient:
    """まるいち物産 在庫照会 API（v2）を HTTP で呼ぶ。

    Args:
        base_url: 接続先の URL（末尾の ``/`` と ``/v2`` を含まない）。
        client_id: クライアント ID。
        client_secret: クライアントシークレット。
    """

    def __init__(self, base_url: str, client_id: str, client_secret: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret

    def _request(self, method: str, path: str, timeout: float,
                 body: Optional[dict] = None, token: Optional[str] = None) -> Any:
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            error_code = None
            try:
                payload = json.loads(e.read() or b"{}")
                if isinstance(payload, dict) and isinstance(payload.get("error"), str):
                    error_code = payload["error"]
            except (ValueError, OSError):
                pass
            raise MaruichiApiError(
                f"HTTP {e.code}", status=e.code, error=error_code,
                retry_after=_parse_retry_after(e.headers.get("Retry-After") if e.headers else None),
            ) from None
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
            raise MaruichiApiError(f"connection failed: {type(e).__name__}") from None
        try:
            return json.loads(raw)
        except ValueError:
            raise MaruichiApiError("response is not JSON", status=200) from None

    def issue_token(self, timeout: float = 10.0) -> str:
        """``POST /v2/auth/token`` でアクセストークンを取る。

        Args:
            timeout: 時間切れの秒数。

        Returns:
            アクセストークン。

        Raises:
            MaruichiApiError: 200 以外、接続できない、応答に ``access_token`` が無いとき。
        """
        payload = self._request("POST", "/v2/auth/token", timeout,
                                body={"client_id": self.client_id, "client_secret": self.client_secret})
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(token, str) or not token:
            raise MaruichiApiError("access_token missing", status=200)
        return token

    def list_items(self, token: str, limit: int, cursor: Optional[str] = None,
                   timeout: float = 10.0) -> Any:
        """``GET /v2/items`` で商品を 1 回照会する。

        Args:
            token: アクセストークン。
            limit: 1 回の件数。
            cursor: 前の応答の ``next_cursor``。None なら ``cursor`` を付けない（最初の照会）。
            timeout: 時間切れの秒数。

        Returns:
            応答の JSON（``items``・``next_cursor``）をそのまま返す。

        Raises:
            MaruichiApiError: 200 以外、接続できない、応答が JSON でないとき。
        """
        params = {"limit": limit}
        if cursor is not None:
            params["cursor"] = cursor
        query = urllib.parse.urlencode(params)
        return self._request("GET", "/v2/items?" + query, timeout, token=token)
