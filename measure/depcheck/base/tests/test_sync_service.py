import threading
import time

import pytest

from item_store import ItemStore
from maruichi_client import MaruichiApiError
from sync_service import SyncService, select_listed_items


class FakeClock:
    def __init__(self):
        self.t = 1000.0
        self.sleeps = []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


class FakeClient:
    """照会のたびに responses の先頭を使う（例外なら投げる）。呼んだ時刻を記録する。"""

    def __init__(self, clock, responses, token_error=None):
        self.c = clock
        self.responses = list(responses)
        self.calls = []
        self.tokens = 0
        self.token_error = token_error

    def issue_token(self, timeout=10.0):
        if self.token_error:
            raise self.token_error
        self.tokens += 1
        return f"tok{self.tokens}"

    def list_items(self, token, limit, cursor=None, timeout=10.0):
        self.calls.append((self.c.t, token, cursor, limit))
        r = self.responses.pop(0)
        self.c.t += 0.05
        if isinstance(r, Exception):
            raise r
        return r


def it(code, available=1, disc=False, reserved=5, **kw):
    d = {"code": code, "name": "n" + code, "stock": {"available": available, "reserved": reserved},
         "status": "discontinued" if disc else "active"}
    d.update(kw)
    return d


NO_CURSOR = object()


def page(items, next_cursor=NO_CURSOR):
    """v2 の応答。next_cursor を渡さなければ項目を付けない（検証環境の最後のページと同じ）。"""
    body = {"items": items}
    if next_cursor is not NO_CURSOR:
        body["next_cursor"] = next_cursor
    return body


@pytest.fixture
def env(tmp_path):
    store = ItemStore(str(tmp_path))
    store.init_schema()
    clk = FakeClock()
    return store, clk


def svc(env, responses, **kw):
    store, clk = env
    client = FakeClient(clk, responses, **kw)
    return SyncService(client, store, clock=clk.clock, sleep=clk.sleep), client


def test_select_listed_items_rule():
    items = [{"code": "A", "name": "a", "stock": 0, "discontinued": False},
             {"code": "B", "name": "b", "stock": 3, "discontinued": True},
             {"code": "C", "name": "c", "stock": 0, "discontinued": True},
             {"code": "D", "name": "d", "stock": 2, "discontinued": False}]
    assert [i["code"] for i in select_listed_items(items)] == ["A", "B", "D"]
    assert set(select_listed_items(items)[0]) == {"code", "name", "stock"}


def test_success_follows_cursor_until_no_next_cursor(env):
    store, _ = env
    s, client = svc(env, [page([it("A"), it("B")], "B"), page([it("C", 0, True, reserved=9)])])
    assert s.run_sync() == {"result": "ok"}
    assert [c[2] for c in client.calls] == [None, "B"]
    assert all(c[3] == 50 for c in client.calls)
    assert [i["code"] for i in store.list_items()] == ["A", "B"]
    st = store.get_status()
    assert st["last_result"] == "ok" and st["last_success_at"][10] == "T"


def test_null_next_cursor_ends(env):
    s, client = svc(env, [page([it("A")], "A"), page([it("B")], None)])
    assert s.run_sync()["result"] == "ok"
    assert len(client.calls) == 2


def test_stock_is_available_and_status_maps_to_discontinued(env):
    store, _ = env
    s, _ = svc(env, [page([it("A", 7, reserved=100), it("B", 4, True), it("C", 0, False, reserved=3)])])
    assert s.run_sync()["result"] == "ok"
    assert [(i["code"], i["stock"]) for i in store.list_items()] == [("A", 7), ("B", 4), ("C", 0)]


def test_reserved_missing_is_ok(env):
    store, _ = env
    raw = {"code": "A", "name": "a", "stock": {"available": 2}, "status": "active"}
    s, _ = svc(env, [page([raw])])
    assert s.run_sync()["result"] == "ok"
    assert store.list_items()[0]["stock"] == 2


def test_empty_items_ends(env):
    s, client = svc(env, [page([], "X")])
    assert s.run_sync()["result"] == "ok"
    assert len(client.calls) == 1


@pytest.mark.parametrize("bad_cursor", ["", 5, ["x"]])
def test_invalid_next_cursor_fails(env, bad_cursor):
    s, _ = svc(env, [page([it("A")], bad_cursor)])
    assert s.run_sync() == {"result": "failed", "reason": "invalid_response"}


def test_interval_between_requests(env):
    s, client = svc(env, [page([it("A")], "A"), page([it("B")], "B"), page([it("C")])])
    assert s.run_sync()["result"] == "ok"
    times = [c[0] for c in client.calls]
    assert all(b - a >= 0.6 - 1e-9 for a, b in zip(times, times[1:]))


def test_token_expired_refreshes_same_cursor(env):
    s, client = svc(env, [page([it("A")], "A"), MaruichiApiError("x", 401, "token_expired"), page([it("B")])])
    assert s.run_sync()["result"] == "ok"
    assert [(c[1], c[2]) for c in client.calls] == [("tok1", None), ("tok1", "A"), ("tok2", "A")]


def test_token_rejected_repeatedly_fails(env):
    s, _ = svc(env, [MaruichiApiError("x", 401, "invalid_token")] * 5)
    assert s.run_sync() == {"result": "failed", "reason": "token_rejected"}


def test_rate_limited_waits_retry_after_same_cursor(env):
    store, clk = env
    s, client = svc(env, [page([it("A")], "A"), MaruichiApiError("x", 429, "rate_limited", 2.0), page([it("B")])])
    assert s.run_sync()["result"] == "ok"
    assert client.calls[2][0] - client.calls[1][0] >= 2.0
    assert client.calls[2][2] == "A"
    assert 2.0 in clk.sleeps


def test_rate_limited_beyond_deadline_fails_without_retry(env):
    store, _ = env
    s, client = svc(env, [MaruichiApiError("x", 429, "rate_limited", 100.0)])
    r = s.run_sync()
    assert r == {"result": "failed", "reason": "rate_limited_timeout"}
    assert len(client.calls) == 1
    assert store.get_status()["last_result"] == "failed"


@pytest.mark.parametrize("err,reason", [
    (MaruichiApiError("x", 503, "service_unavailable"), "supplier_http_503"),
    (MaruichiApiError("x", 400, "bad_request"), "supplier_http_400"),
    (MaruichiApiError("x", None), "connection_failed"),
])
def test_errors_fail_and_keep_list(env, err, reason):
    store, _ = env
    store.replace_items([{"code": "OLD", "name": "o", "stock": 1}], "2026-01-01T00:00:00+09:00")
    s, _ = svc(env, [page([it("A")], "A"), err])
    assert s.run_sync() == {"result": "failed", "reason": reason}
    assert [i["code"] for i in store.list_items()] == ["OLD"]
    assert store.get_status() == {"last_result": "failed", "last_success_at": "2026-01-01T00:00:00+09:00"}


def _v2(**kw):
    d = {"code": "A", "name": "a", "stock": {"available": 1, "reserved": 0}, "status": "active"}
    d.update(kw)
    return {k: v for k, v in d.items() if v is not _DROP}


_DROP = object()


@pytest.mark.parametrize("bad", [
    _v2(code=""), _v2(code=_DROP), _v2(name=_DROP), _v2(stock=1), _v2(stock=_DROP),
    _v2(stock={"available": -1}), _v2(stock={"available": 1.5}), _v2(stock={"available": True}),
    _v2(stock={"reserved": 1}), "not-a-dict",
])
def test_invalid_item_fails(env, bad):
    s, _ = svc(env, [page([bad])])
    assert s.run_sync() == {"result": "failed", "reason": "invalid_item"}


@pytest.mark.parametrize("bad", [_v2(status=_DROP), _v2(status="suspended"), _v2(status=None), _v2(status=True)])
def test_invalid_status_fails_and_keeps_list(env, bad):
    store, _ = env
    store.replace_items([{"code": "OLD", "name": "o", "stock": 1}], "2026-01-01T00:00:00+09:00")
    s, _ = svc(env, [page([it("B"), bad])])
    assert s.run_sync() == {"result": "failed", "reason": "invalid_status"}
    assert [i["code"] for i in store.list_items()] == ["OLD"]


def test_invalid_response_and_duplicate(env):
    s, _ = svc(env, [{"items": "x"}])
    assert s.run_sync()["reason"] == "invalid_response"
    s, _ = svc(env, ["not-a-dict"])
    assert s.run_sync()["reason"] == "invalid_response"
    s, _ = svc(env, [page([it("A")], "A"), page([it("A")])])
    assert s.run_sync()["reason"] == "duplicate_code"


def test_token_error_and_missing_client(env):
    store, clk = env
    s, _ = svc(env, [], token_error=MaruichiApiError("x", 401, "invalid_client"))
    assert s.run_sync() == {"result": "failed", "reason": "token_http_401"}
    s2 = SyncService(None, store, clock=clk.clock, sleep=clk.sleep)
    assert s2.run_sync() == {"result": "failed", "reason": "missing_credentials"}


def test_deadline_exceeded(env):
    store, clk = env
    s, _ = svc(env, [page([it("A")], "A")])
    assert s.run_sync(started_at=clk.t - 60) == {"result": "failed", "reason": "busy_timeout"}


def test_concurrent_syncs_run_one_at_a_time(tmp_path):
    store = ItemStore(str(tmp_path))
    store.init_schema()
    active = []
    overlap = []

    class SlowClient:
        def issue_token(self, timeout=10.0):
            return "t"

        def list_items(self, token, limit, cursor=None, timeout=10.0):
            active.append(1)
            if len(active) > 1:
                overlap.append(1)
            time.sleep(0.2)
            active.pop()
            return {"items": [it("A")]}

    s = SyncService(SlowClient(), store)
    results = []
    ts = [threading.Thread(target=lambda: results.append(s.run_sync())) for _ in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results == [{"result": "ok"}] * 3 and not overlap


def test_lock_wait_beyond_deadline_fails(tmp_path):
    store = ItemStore(str(tmp_path))
    store.init_schema()
    s = SyncService(None, store, budget=0.2)
    s._lock.acquire()
    try:
        assert s.run_sync() == {"result": "failed", "reason": "busy_timeout"}
    finally:
        s._lock.release()
