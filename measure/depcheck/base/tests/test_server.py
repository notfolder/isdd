import json
import os
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from conftest import MOCK_ID, MOCK_SECRET
from item_store import ItemStore
from maruichi_client import MaruichiClient
from server import ApiHandler, _InvalidPrice, parse_price_body
from sync_service import SyncService


@pytest.mark.parametrize("raw,expected", [(b'{"price": null}', None), (b'{"price": 0}', 0),
                                          (b'{"price": 150}', 150), (b'{"price": 9223372036854775807}', 2**63 - 1)])
def test_parse_price_ok(raw, expected):
    assert parse_price_body(raw) == expected


@pytest.mark.parametrize("raw", [b'{"price": -1}', b'{"price": 1.5}', b'{"price": "abc"}', b'{"price": true}',
                                 b'{}', b'[1]', b'not json', b'{"price": 9223372036854775808}', b'\xff'])
def test_parse_price_invalid(raw):
    with pytest.raises(_InvalidPrice):
        parse_price_body(raw)


@pytest.fixture
def app(tmp_path, mock):
    store = ItemStore(str(tmp_path / "d"))
    store.init_schema()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
    srv.daemon_threads = True
    srv.store = store
    srv.sync_service = SyncService(MaruichiClient(mock.url, MOCK_ID, MOCK_SECRET), store)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", mock
    srv.shutdown()
    srv.server_close()


def call(url, method="GET", body=None):
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read()


def test_api_flow(app):
    base, mock = app
    mock.set_items([{"code": "MB-2", "name": "ボルト", "stock": {"available": 0, "reserved": 4}, "status": "active"},
                    {"code": "MB-1", "name": "座金", "stock": {"available": 3, "reserved": 2}, "status": "discontinued"},
                    {"code": "MB-3", "name": "ピン", "stock": {"available": 0, "reserved": 8}, "status": "discontinued"}])
    s, ct, b = call(base + "/")
    assert s == 200 and ct.startswith("text/html") and "取り込み".encode() in b
    s, ct, b = call(base + "/api/status")
    assert ct.startswith("application/json") and json.loads(b) == {"last_result": None, "last_success_at": None}
    assert json.loads(call(base + "/api/items")[2]) == []
    s, _, b = call(base + "/api/sync", "POST")
    assert s == 200 and json.loads(b) == {"result": "ok"}
    items = json.loads(call(base + "/api/items")[2])
    assert items == [{"code": "MB-1", "name": "座金", "stock": 3, "price": None},
                     {"code": "MB-2", "name": "ボルト", "stock": 0, "price": None}]
    s, _, b = call(base + "/api/items/MB-1/price", "PUT", {"price": 150})
    assert s == 200 and json.loads(b)["price"] == 150
    s, _, b = call(base + "/api/items/MB-1/price", "PUT", {"price": -1})
    assert s == 400 and json.loads(b)["error"] == "invalid_price"
    s, _, b = call(base + "/api/items/NOPE/price", "PUT", {"price": 1})
    assert s == 404
    assert call(base + "/api/unknown")[0] == 404
    assert call(base + "/api/items", "POST")[0] == 404
    mock.config(fail_503_on_calls=[len(mock.log()) + 1])
    s, _, b = call(base + "/api/sync", "POST")
    assert s == 200 and json.loads(b)["result"] == "failed"
    st = json.loads(call(base + "/api/status")[2])
    assert st["last_result"] == "failed" and st["last_success_at"]
    assert json.loads(call(base + "/api/items")[2])[0]["price"] == 150


def test_price_code_is_url_decoded(app):
    base, mock = app
    mock.set_items([{"code": "A B/1", "name": "x", "stock": {"available": 1, "reserved": 0}, "status": "active"}])
    call(base + "/api/sync", "POST")
    s, _, b = call(base + "/api/items/A%20B%2F1/price", "PUT", {"price": 5})
    assert s == 200 and json.loads(b)["code"] == "A B/1"
    mock.set_items([{"code": "A B", "name": "x", "stock": {"available": 1, "reserved": 0}, "status": "active"}])
    call(base + "/api/sync", "POST")
    s, _, b = call(base + "/api/items/A%20B/price", "PUT", {"price": 5})
    assert s == 200 and json.loads(b)["price"] == 5
