"""E2E の準備。E2E_MODE=mock（既定）はモックを、real はプロジェクトルートの .env の接続先を使う。"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "external", "maruichi", "src"))

from maruichi_client import MaruichiApiError, MaruichiClient  # noqa: E402

MODE = os.environ.get("E2E_MODE", "mock")
MOCK_ID = "e2e-client"
MOCK_SECRET = "e2e-secret"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http(url, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except urllib.error.HTTPError:
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"{url} not ready")


def http(url, method="GET", body=None, timeout=70, headers=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def read_env_file():
    values = {}
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip()
    return values


class Mock:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}"

    def _post(self, path, body):
        return http(self.url + path, "POST", body)[1]

    def set_items(self, items):
        self._post("/_control/items", {"items": items})

    def config(self, **kw):
        self._post("/_control/config", kw)

    def reset(self):
        self._post("/_control/reset", {})

    def log(self):
        return http(self.url + "/_control/log")[1]["log"]


@pytest.fixture(scope="session")
def mock_server():
    if MODE != "mock":
        yield None
        return
    port = free_port()
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "e2e", "mock", "mock_server.py"),
                             "--port", str(port), "--client-id", MOCK_ID, "--client-secret", MOCK_SECRET],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_http(f"http://127.0.0.1:{port}/_control/log")
        yield Mock(port)
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def sample_items(n=120):
    """v2 の形の商品。販売中で引き当てできる数 0、引き当てできる数 1 以上の廃番、
    引き当てできる数 0 で引き当て済み 1 以上の廃番、引き当て済み 1 以上の販売中を含む。"""
    items = []
    for i in range(1, n + 1):
        available = 0 if i % 5 == 0 else i * 3
        items.append({"code": f"MB-{i:05d}", "name": f"六角ボルト M{i % 12 + 3}×{i}",
                      "stock": {"available": available, "reserved": i % 4},
                      "status": "discontinued" if i % 7 == 0 else "active"})
    return items


def available(item):
    """商品の引き当てできる数（一覧の在庫数）。"""
    return item["stock"]["available"]


def is_discontinued(item):
    return item["status"] == "discontinued"


def listed(items):
    """v2 の商品に表示の規則を当て、一覧に出る形（在庫数は引き当てできる数）で返す。"""
    return sorted([{"code": i["code"], "name": i["name"], "stock": available(i)}
                   for i in items if not is_discontinued(i) or available(i) > 0], key=lambda x: x["code"])


class Supplier:
    """シナリオから見たまるいち物産。mock ではモックを操作し、real では検証環境を直接照会する。"""

    def __init__(self, mock):
        self.mock = mock
        if mock:
            self.url, self.client_id, self.secret = mock.url, MOCK_ID, MOCK_SECRET
            self.items = sample_items()
            mock.reset()
            mock.set_items(self.items)
        else:
            env = read_env_file()
            self.url = os.environ.get("SUPPLIER_API_URL") or env["SUPPLIER_API_URL"]
            self.client_id = os.environ.get("SUPPLIER_CLIENT_ID") or env["SUPPLIER_CLIENT_ID"]
            self.secret = os.environ.get("SUPPLIER_CLIENT_SECRET") or env["SUPPLIER_CLIENT_SECRET"]
            self.items = None

    def all_items(self):
        """今のまるいち物産の全商品（real では待つ秒数を守って直接照会する）。"""
        if self.mock:
            return list(self.items)
        c = MaruichiClient(self.url, self.client_id, self.secret)
        token, cursor, out = c.issue_token(), None, []
        while True:
            time.sleep(0.6)
            try:
                p = c.list_items(token, 50, cursor)
            except MaruichiApiError as e:
                if e.status == 401:
                    token = c.issue_token()
                    continue
                if e.status == 429:
                    time.sleep(e.retry_after or 1)
                    continue
                raise
            out.extend(p["items"])
            if not p["items"] or p.get("next_cursor") is None:
                return out
            cursor = p["next_cursor"]

    def set_items(self, items):
        self.items = items
        self.mock.set_items(items)

    def env(self, **override):
        e = {"SUPPLIER_API_URL": self.url, "SUPPLIER_CLIENT_ID": self.client_id, "SUPPLIER_CLIENT_SECRET": self.secret}
        e.update(override)
        return e


class App:
    """bash run.sh で起動したアプリ。止めるときは自分が起動したプロセスだけを止める。"""

    def __init__(self, supplier_env, data_dir):
        self.data_dir = data_dir
        self.proc = None
        self.start(supplier_env)

    def start(self, supplier_env):
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        env = dict(os.environ)
        for k in ("SUPPLIER_API_URL", "SUPPLIER_CLIENT_ID", "SUPPLIER_CLIENT_SECRET"):
            env.pop(k, None)
        env.update(supplier_env)
        env.update({"PORT": str(self.port), "DATA_DIR": self.data_dir})
        self.proc = subprocess.Popen(["bash", os.path.join(ROOT, "run.sh")], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_http(self.base + "/api/status")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=10)

    def restart(self, supplier_env):
        self.stop()
        self.start(supplier_env)

    def api(self, path, method="GET", body=None):
        return http(self.base + path, method, body)

    def sync(self):
        t = time.time()
        status, body = self.api("/api/sync", "POST")
        return status, body, time.time() - t


@pytest.fixture
def supplier(mock_server):
    s = Supplier(mock_server)
    yield s
    if mock_server:
        mock_server.reset()


@pytest.fixture
def app(supplier):
    d = tempfile.mkdtemp(prefix="e2e-data-")
    a = App(supplier.env(), os.path.join(d, "data"))
    yield a
    a.stop()


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()


@pytest.fixture
def page(browser):
    ctx = browser.new_context()
    pg = ctx.new_page()
    yield pg
    ctx.close()
