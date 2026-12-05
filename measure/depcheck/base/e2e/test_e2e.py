"""要件定義書 第 7 章のテスト用利用シナリオ（mock と real の両モード）。"""
import threading
import time
from collections import defaultdict

from conftest import MODE, available, free_port, is_discontinued, listed

PRICE_MESSAGE = "売価は 0 以上の整数で入力してください"


def open_screen(page, app):
    page.goto(app.base + "/")
    page.wait_for_function("document.getElementById('status').textContent.length > 0")


def click_sync(page):
    page.click("#sync-button")
    page.wait_for_function("!document.getElementById('sync-button').disabled", timeout=70000)
    page.wait_for_function("document.getElementById('status').textContent.includes('最終取り込み')")


def items_of(app):
    status, body = app.api("/api/items")
    assert status == 200
    return body


def test_first_sync_and_list(app, supplier, page):
    # 取り込む前（ログイン無しで画面と Web API を使える）
    open_screen(page, app)
    assert page.text_content("#status") == "まだ取り込んでいません"
    assert page.text_content("#empty-message") == "商品がありません。『取り込み』を押してください。"
    assert items_of(app) == []
    assert app.api("/api/status") == (200, {"last_result": None, "last_success_at": None})
    # 画面から取り込む
    click_sync(page)
    expected = listed(supplier.all_items())
    got = items_of(app)
    assert [i["code"] for i in got] == sorted(i["code"] for i in got)
    assert [{k: i[k] for k in ("code", "name", "stock")} for i in got] == expected
    assert all(i["price"] is None for i in got)
    if MODE == "mock":
        by_code = {i["code"]: i for i in got}
        assert "MB-00005" in by_code      # 販売中で引き当てできる数 0 は出る
        assert "MB-00007" in by_code      # 廃番で引き当てできる数 1 以上は出る
        assert "MB-00035" not in by_code  # 廃番で引き当てできる数 0 は、引き当て済みがあっても出ない
        assert by_code["MB-00001"]["stock"] == 3  # 引き当てできる数（引き当て済みの 1 を足さない）
        log = supplier.mock.log()
        assert [e["cursor"] for e in log] == [None, "MB-00050", "MB-00100"]  # カーソルで 3 回
    st = app.api("/api/status")[1]
    assert st["last_result"] == "ok" and st["last_success_at"] and "T" in st["last_success_at"]
    assert page.text_content("#status").startswith("最終取り込み: 成功")
    assert page.locator("#items tr[data-code]").count() == len(expected)


def save_on_screen(page, code, value):
    """画面のその行に売価を入れて保存し、応答（と、成功なら一覧の描き直し）を待つ。状態コードを返す。"""
    row = page.locator(f"tr[data-code='{code}']")
    row.locator("input.price").fill(value)
    items_wait = page.expect_response(lambda r: r.url.endswith("/api/items")) if value_ok(value) else nullctx()
    with items_wait:
        with page.expect_response(lambda r: r.url.endswith("/price")) as resp:
            row.locator("button.save").click()
    page.wait_for_timeout(50)
    return resp.value.status


class nullctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def value_ok(value):
    return value.strip() == "" or value.strip().isdigit()


def test_set_price(app, supplier, page):
    assert app.sync()[1]["result"] == "ok"
    open_screen(page, app)
    rows = page.locator("#items tr[data-code]")
    code1, code2 = rows.nth(0).get_attribute("data-code"), rows.nth(1).get_attribute("data-code")
    assert save_on_screen(page, code1, "150") == 200
    assert page.locator(f"tr[data-code='{code1}'] input.price").input_value() == "150"
    assert {i["code"]: i["price"] for i in items_of(app)}[code1] == 150
    for bad in ("-1", "1.5", "abc"):
        assert save_on_screen(page, code2, bad) == 400
        assert page.text_content("#error") == PRICE_MESSAGE
        assert {i["code"]: i["price"] for i in items_of(app)}[code2] is None
    assert app.api(f"/api/items/{code2}/price", "PUT", {"price": -1})[0] == 400
    assert save_on_screen(page, code1, "") == 200
    assert {i["code"]: i["price"] for i in items_of(app)}[code1] is None
    assert page.text_content("#error") == ""
    assert save_on_screen(page, code1, "200") == 200
    assert {i["code"]: i["price"] for i in items_of(app)}[code1] == 200
    assert app.api("/api/items/NO-SUCH-CODE/price", "PUT", {"price": 1})[0] == 404
    before_items, before_status = items_of(app), app.api("/api/status")[1]
    app.restart(supplier.env())
    assert items_of(app) == before_items
    assert {i["code"]: i["price"] for i in items_of(app)}[code1] == 200
    assert app.api("/api/status")[1] == before_status


def test_resync_changes(app, supplier):
    assert app.sync()[1]["result"] == "ok"
    if MODE == "mock":
        items = supplier.all_items()
        a = next(i for i in items if not is_discontinued(i) and available(i) > 0)
        b = next(i for i in items if is_discontinued(i) and available(i) > 0)
        c = next(i for i in items if i["code"] not in (a["code"], b["code"]) and not is_discontinued(i))
        assert app.api(f"/api/items/{a['code']}/price", "PUT", {"price": 111})[0] == 200
        assert app.api(f"/api/items/{b['code']}/price", "PUT", {"price": 222})[0] == 200
        changed = []
        for i in items:
            if i["code"] == a["code"]:
                continue
            j = dict(i)
            if j["code"] == b["code"]:
                j["stock"] = {"available": 0, "reserved": 5}
            if j["code"] == c["code"]:
                j["stock"] = {"available": 9999, "reserved": 1}
            changed.append(j)
        supplier.set_items(changed)
        assert app.sync()[1]["result"] == "ok"
        got = {i["code"]: i for i in items_of(app)}
        assert a["code"] not in got and b["code"] not in got
        assert got[c["code"]]["stock"] == 9999
        supplier.set_items(changed + [a])
        assert app.sync()[1]["result"] == "ok"
        got = {i["code"]: i for i in items_of(app)}
        assert got[a["code"]]["price"] == 111
    else:
        code = items_of(app)[0]["code"]
        assert app.api(f"/api/items/{code}/price", "PUT", {"price": 333})[0] == 200
        assert app.sync()[1]["result"] == "ok"
        got = items_of(app)
        assert [{k: i[k] for k in ("code", "name", "stock")} for i in got] == listed(supplier.all_items())
        assert {i["code"]: i["price"] for i in got}[code] == 333


def assert_failed_kept(app, page, before_items, success_at):
    st = app.api("/api/status")[1]
    assert st == {"last_result": "failed", "last_success_at": success_at}
    assert items_of(app) == before_items
    open_screen(page, app)
    assert page.text_content("#status").startswith("最終取り込み: 失敗")


def test_sync_failure(app, supplier, page):
    assert app.sync()[1]["result"] == "ok"
    before_items = items_of(app)
    success_at = app.api("/api/status")[1]["last_success_at"]
    if MODE == "mock":
        supplier.mock.config(fail_503_on_calls=[len(supplier.mock.log()) + 2])  # この取り込みの 2 回目の照会
        status, body, _ = app.sync()
        assert status == 200 and body["result"] == "failed"
        assert_failed_kept(app, page, before_items, success_at)
        supplier.mock.config(fail_503_on_calls=[])
    app.restart(supplier.env(SUPPLIER_CLIENT_SECRET="wrong-secret"))
    assert app.sync()[1]["result"] == "failed"
    assert_failed_kept(app, page, before_items, success_at)
    if MODE == "mock":
        app.restart(supplier.env())
        supplier.mock.config(hang=True)
        status, body, elapsed = app.sync()
        supplier.mock.config(hang=False)
    else:
        app.restart(supplier.env(SUPPLIER_API_URL=f"http://127.0.0.1:{free_port()}"))
        status, body, elapsed = app.sync()
    assert status == 200 and body["result"] == "failed" and elapsed < 60
    assert_failed_kept(app, page, before_items, success_at)
    if MODE == "mock":
        odd = dict(supplier.items[0], status="suspended")
        supplier.set_items([odd] + supplier.items[1:])
        status, body, _ = app.sync()
        assert status == 200 and body["result"] == "failed"
        assert_failed_kept(app, page, before_items, success_at)


def test_supplier_limits(app, supplier):
    if MODE == "mock":
        supplier.mock.config(force_429_on_calls=[2], force_retry_after=2, token_max_uses=2)
    status, body, elapsed = app.sync()
    assert status == 200 and body["result"] == "ok" and elapsed < 60
    assert [{k: i[k] for k in ("code", "name", "stock")} for i in items_of(app)] == listed(supplier.all_items())
    if MODE == "mock":
        log = supplier.mock.log()
        by_token = defaultdict(list)
        for e in log:
            by_token[e["token"]].append(e)
        assert len(by_token) >= 2  # トークンを取り直した
        rate_limited = [e for e in log if e["status"] == 429]
        assert rate_limited
        for e in rate_limited:
            later = [x for x in by_token[e["token"]] if x["call"] > e["call"]]
            if later:
                assert later[0]["t"] - e["t"] >= 2.0
            else:
                nxt = [x for x in log if x["call"] > e["call"]]
                assert nxt and nxt[0]["t"] - e["t"] >= 2.0
        for calls in by_token.values():
            ts = [x["t"] for x in calls]
            for i, t in enumerate(ts):
                assert len([u for u in ts[i:] if u - t <= 1.0]) <= 2  # どの 1 秒の幅でも 2 回まで


def test_concurrent_sync(app, supplier):
    assert app.sync()[1]["result"] == "ok"
    if MODE == "mock":
        supplier.mock.reset()
        supplier.mock.config(delay=0.3)
    results = []
    threads = [threading.Thread(target=lambda: results.append(app.sync())) for _ in range(2)]
    [t.start() for t in threads]
    time.sleep(0.2)
    t0 = time.time()
    status, _ = app.api("/api/items")
    assert status == 200 and time.time() - t0 < 5  # 取り込み中も一覧を返す
    [t.join() for t in threads]
    assert len(results) == 2 and all(r[0] == 200 and r[1]["result"] == "ok" for r in results)
    got = items_of(app)
    codes = [i["code"] for i in got]
    assert len(codes) == len(set(codes))
    assert [{k: i[k] for k in ("code", "name", "stock")} for i in got] == listed(supplier.all_items())
    if MODE == "mock":
        tokens = [e["token"] for e in supplier.mock.log()]
        changes = sum(1 for x, y in zip(tokens, tokens[1:]) if x != y)
        assert len(set(tokens)) == 2 and changes == 1  # 2 つの取り込みの照会が重ならない
