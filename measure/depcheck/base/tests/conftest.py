import os
import socket
import subprocess
import sys
import time
import json
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "external", "maruichi", "src"))

MOCK_ID = "test-client"
MOCK_SECRET = "test-secret"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"port {port} not ready")


class Mock:
    def __init__(self, port):
        self.port = port
        self.url = f"http://127.0.0.1:{port}"

    def post(self, path, body):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())

    def set_items(self, items):
        return self.post("/_control/items", {"items": items})

    def config(self, **kw):
        return self.post("/_control/config", kw)

    def reset(self):
        return self.post("/_control/reset", {})

    def log(self):
        with urllib.request.urlopen(self.url + "/_control/log", timeout=5) as r:
            return json.loads(r.read())["log"]


@pytest.fixture(scope="session")
def mock_server():
    port = free_port()
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "external", "maruichi", "mock", "mock_server.py"),
                             "--port", str(port), "--client-id", MOCK_ID, "--client-secret", MOCK_SECRET],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_port(port)
        yield Mock(port)
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@pytest.fixture
def mock(mock_server):
    mock_server.reset()
    mock_server.set_items([])
    yield mock_server
    mock_server.reset()
