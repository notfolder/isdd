"""OKF 化の段 1 のやり直し: 回の作業フォルダを、一覧の読めないフォルダの下に乱数の名前で作る。

環境変数 OKF_SEALED=1 のときだけ働く。作業フォルダの名前と回の対応は、結果のフォルダの workdirs.json に残す。
一覧の読めないフォルダにする操作（所有者の読み取りの権限を外す）は、このモジュールではせず、回す前に手で行う（seal / unseal）。
"""
import json
import os
import sys
import threading
import uuid
from pathlib import Path

SEAL = Path('/Users/Shared/isdd-measure-work/okf-s1b-sealed')
# 回す間、所有者の読み取りの権限を外すフォルダ（中の決まった名前のパスは通れる）
SEALED_DIRS = [Path('/Users/Shared/isdd-measure-work'), Path('/Users/Shared/isdd-measure-work/okf-stage1'), SEAL,
               Path('/Users/Shared/isdd-try/okf-20261219')]
_lock = threading.Lock()


def on():
    return os.environ.get('OKF_SEALED') == '1'


def workdir(results: Path, stem: str, default: Path) -> Path:
    if not on():
        return default
    wd = SEAL / uuid.uuid4().hex
    with _lock:
        m = results / 'workdirs.json'
        d = json.loads(m.read_text()) if m.exists() else {}
        d[stem] = str(wd)
        results.mkdir(parents=True, exist_ok=True)
        m.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return wd


def workdirs(results: Path) -> dict:
    m = results / 'workdirs.json'
    return json.loads(m.read_text()) if m.exists() else {}


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd not in ('seal', 'unseal', 'status'):
        raise SystemExit('使い方: python3 sealed.py seal|unseal|status')
    SEAL.mkdir(exist_ok=True)
    for p in SEALED_DIRS:
        if cmd == 'seal':
            p.chmod(p.stat().st_mode & ~0o444)
        elif cmd == 'unseal':
            p.chmod(p.stat().st_mode | 0o444)
        print(oct(p.stat().st_mode & 0o777), p)


if __name__ == '__main__':
    main()
