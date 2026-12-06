import pytest

from conftest import MOCK_ID, MOCK_SECRET, free_port
from maruichi_client import MaruichiApiError, MaruichiClient


def items(n):
    return [{"code": f"MB-{i:05d}", "name": f"商品{i}", "stock": {"available": i, "reserved": 1}, "status": "active"}
            for i in range(1, n + 1)]


def test_issue_token_and_list_items_with_cursor(mock):
    mock.set_items(items(60))
    c = MaruichiClient(mock.url + "/", MOCK_ID, MOCK_SECRET)
    tok = c.issue_token()
    first = c.list_items(tok, 50)
    assert len(first["items"]) == 50 and first["next_cursor"] == "MB-00050"
    assert first["items"][0] == {"code": "MB-00001", "name": "商品1", "stock": {"available": 1, "reserved": 1},
                                 "status": "active"}
    import time
    time.sleep(0.6)
    second = c.list_items(tok, 50, first["next_cursor"])
    assert [i["code"] for i in second["items"]] == [f"MB-{i:05d}" for i in range(51, 61)]
    assert "next_cursor" not in second
    log = mock.log()
    assert [e["cursor"] for e in log] == [None, "MB-00050"]


def test_v1_is_gone(mock):
    import urllib.request
    import urllib.error
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(mock.url + "/v1/items", timeout=5)
    assert e.value.code == 410


def test_invalid_client(mock):
    with pytest.raises(MaruichiApiError) as e:
        MaruichiClient(mock.url, MOCK_ID, "wrong").issue_token()
    assert e.value.status == 401 and e.value.error == "invalid_client"


def test_invalid_and_expired_token(mock):
    c = MaruichiClient(mock.url, MOCK_ID, MOCK_SECRET)
    with pytest.raises(MaruichiApiError) as e:
        c.list_items("bogus", 10)
    assert e.value.status == 401 and e.value.error == "invalid_token"
    mock.config(token_max_uses=1)
    tok = c.issue_token()
    c.list_items(tok, 10)
    with pytest.raises(MaruichiApiError) as e:
        c.list_items(tok, 10)
    assert e.value.error == "token_expired"


def test_rate_limited_has_retry_after(mock):
    mock.config(force_429_on_calls=[1], force_retry_after=2)
    c = MaruichiClient(mock.url, MOCK_ID, MOCK_SECRET)
    with pytest.raises(MaruichiApiError) as e:
        c.list_items(c.issue_token(), 10)
    assert e.value.status == 429 and e.value.retry_after == 2.0


def test_service_unavailable(mock):
    mock.config(fail_503_on_calls=[1])
    c = MaruichiClient(mock.url, MOCK_ID, MOCK_SECRET)
    with pytest.raises(MaruichiApiError) as e:
        c.list_items(c.issue_token(), 10)
    assert e.value.status == 503 and e.value.error == "service_unavailable"


def test_connection_failed():
    c = MaruichiClient(f"http://127.0.0.1:{free_port()}", MOCK_ID, MOCK_SECRET)
    with pytest.raises(MaruichiApiError) as e:
        c.issue_token(timeout=2)
    assert e.value.status is None
