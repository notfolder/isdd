import os

from item_store import ItemStore


def make(tmp_path):
    s = ItemStore(str(tmp_path / "data"))
    s.init_schema()
    return s


def test_init_creates_dir_and_empty_state(tmp_path):
    s = make(tmp_path)
    assert os.path.exists(tmp_path / "data" / "app.db")
    assert s.list_items() == []
    assert s.get_status() == {"last_result": None, "last_success_at": None}
    s.init_schema()  # 2 回目も壊れない


def test_replace_and_status(tmp_path):
    s = make(tmp_path)
    s.replace_items([{"code": "B", "name": "b", "stock": 0}, {"code": "A", "name": "a", "stock": 5}], "2026-11-23T10:00:00+09:00")
    assert [i["code"] for i in s.list_items()] == ["A", "B"]
    assert s.get_status() == {"last_result": "ok", "last_success_at": "2026-11-23T10:00:00+09:00"}
    s.record_sync_failure()
    assert s.get_status() == {"last_result": "failed", "last_success_at": "2026-11-23T10:00:00+09:00"}
    assert len(s.list_items()) == 2


def test_price_kept_across_replace_and_reopen(tmp_path):
    s = make(tmp_path)
    s.replace_items([{"code": "A", "name": "a", "stock": 1}], "t1")
    assert s.set_price("A", 150)["price"] == 150
    assert s.set_price("ZZZ", 1) is None
    s.replace_items([], "t2")
    assert s.list_items() == []
    assert s.set_price("A", 1) is None
    s.replace_items([{"code": "A", "name": "a", "stock": 3}], "t3")
    assert s.list_items()[0]["price"] == 150
    s.set_price("A", None)
    assert s.list_items()[0]["price"] is None
    s.set_price("A", 0)
    s2 = ItemStore(str(tmp_path / "data"))
    s2.init_schema()
    assert s2.list_items() == [{"code": "A", "name": "a", "stock": 3, "price": 0}]
