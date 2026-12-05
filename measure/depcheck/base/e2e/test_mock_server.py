"""まるいち物産 v2 のモックが、通知と接続テストの実測どおりに動くことを確かめる。"""
import time

import pytest

from conftest import MOCK_ID, MOCK_SECRET, MaruichiApiError, MaruichiClient, Mock, free_port, http, sample_items, wait_http

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def own_mock():
    port = free_port()
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "e2e", "mock", "mock_server.py"), "--port", str(port),
                             "--client-id", MOCK_ID, "--client-secret", MOCK_SECRET],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_http(f"http://127.0.0.1:{port}/_control/log")
    yield Mock(port)
    proc.terminate()
    proc.wait(timeout=5)


def test_mock_server_behaves_like_spec(own_mock):
    own_mock.set_items(list(reversed(sample_items(60))))
    c = MaruichiClient(own_mock.url, MOCK_ID, MOCK_SECRET)
    with pytest.raises(MaruichiApiError) as e:
        MaruichiClient(own_mock.url, MOCK_ID, "x").issue_token()
    assert e.value.error == "invalid_client"
    # v1 は終了（410）
    status, _ = http(own_mock.url + "/v1/items")
    assert status == 410
    tok = c.issue_token()
    # limit は上限 50。カーソルで続き、最後は next_cursor の項目が無い
    p = c.list_items(tok, 100)
    assert len(p["items"]) == 50 and p["items"][0]["code"] == "MB-00001" and p["next_cursor"] == "MB-00050"
    assert set(p["items"][0]) == {"code", "name", "stock", "status"} and set(p["items"][0]["stock"]) == {"available", "reserved"}
    p = c.list_items(tok, 100, p["next_cursor"])
    assert [i["code"] for i in p["items"]][0] == "MB-00051" and len(p["items"]) == 10 and "next_cursor" not in p
    # 同じトークンで 1 秒 2 回を超えると 429
    with pytest.raises(MaruichiApiError) as e:
        c.list_items(tok, 10)
    assert e.value.status == 429 and e.value.retry_after == 1
    time.sleep(1.1)
    # 設定で最後の next_cursor を null にできる。limit の省略時は 20
    own_mock.config(last_cursor_null=True)
    p = c.list_items(tok, 50, "MB-00055")
    assert p["next_cursor"] is None and len(p["items"]) == 5
    status, body = http(own_mock.url + "/v2/items", headers={"Authorization": "Bearer " + tok})
    assert status == 200 and len(body["items"]) == 20
    time.sleep(1.1)
    # limit が整数でなければ 400
    status, _ = http(own_mock.url + "/v2/items?limit=abc", headers={"Authorization": "Bearer " + tok})
    assert status == 400
    # 照会 6 回で失効
    c.list_items(tok, 10)
    c.list_items(tok, 10)
    time.sleep(1.1)
    with pytest.raises(MaruichiApiError) as e:
        c.list_items(tok, 10)
    assert e.value.error == "token_expired"
    # 照会の回数を指定して 503
    own_mock.config(fail_503_on_calls=[len(own_mock.log()) + 1])
    with pytest.raises(MaruichiApiError) as e:
        c.list_items(c.issue_token(), 10)
    assert e.value.status == 503
    assert [e["cursor"] for e in own_mock.log()][:2] == [None, "MB-00050"]
