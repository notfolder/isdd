#!/usr/bin/env python3
"""isdd の検査対象（ソースディレクトリの一覧・ファイル単位で載せる範囲・対応表の粒度・E2E のディレクトリ）を読む

値は scripts/isdd/targets.json にある。isdd-setup が雛形（一覧は空）を置き、
isdd-build が設計書から、isdd-reverse-engineering が既存のコードから値を入れる（isdd_setup.py --src ...）。

使い方:
  python3 scripts/isdd/isdd_targets.py gate       # check.sh の最初に呼ぶ。検査するか・通すか・止めるかを決める
  python3 scripts/isdd/isdd_targets.py get src    # 1 行に 1 つ出す（get files も同じ。get granularity / get e2e_dir は 1 行）
  python3 scripts/isdd/isdd_targets.py show       # 値を出す。一覧が空ならエラー（実装を始める前に isdd-build が呼ぶ）

gate の終了コード:
  0  一覧に値がある（ソースが無く、ファイル単位で載せる範囲だけがあるときも）。check.sh が検査を続ける（対応表が無ければ、対応表チェックがエラーにする）
  3  一覧が空で、ソースらしいファイルも無い。検査をせずに通す（設計の前の段階）
  1  一覧が空なのに、ソースらしいファイルがある。止める
"""

import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
sys.path.insert(0, str(Path(__file__).resolve().parent))
from source_scanner import LANG_BY_EXT, UNSCANNED_SOURCE_EXTS  # noqa: E402

TARGETS_PATH = Path("scripts") / "isdd" / "targets.json"
DEFAULTS = {"src": [], "files": [], "granularity": "function", "e2e_dir": "e2e"}
SKIP_EXIT = 3
SOURCE_EXTS = set(LANG_BY_EXT) | UNSCANNED_SOURCE_EXTS
# ソースらしいファイルを数えないディレクトリ（名前が . で始まるもの・external の src 以外も数えない）
SKIP_DIRS = {"docs", "node_modules", "venv", "env", "__pycache__", "vendor", "site-packages", "dist", "build", "target"}
SHOW_LIMIT = 10


def load(root: Path) -> dict:
    path = root / TARGETS_PATH
    data = dict(DEFAULTS)
    if path.exists():
        loaded = json.loads(path.read_text(encoding="utf-8"))
        data.update({k: v for k, v in loaded.items() if k in DEFAULTS})
    data["src"] = [s for s in data["src"] if str(s).strip()]
    data["files"] = [s for s in data["files"] if str(s).strip()]
    return data


def save(root: Path, data: dict) -> Path:
    path = root / TARGETS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {k: data.get(k, DEFAULTS[k]) for k in DEFAULTS if k != "files" or data.get("files")}
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _skipped_dir(parts: tuple) -> bool:
    """parts はプロジェクトのルートからのディレクトリ名の並び"""
    name = parts[-1]
    if name.startswith(".") or name in SKIP_DIRS:
        return True
    if parts[:2] == ("scripts", "isdd"):
        return True
    # 外部連携の調査（要件定義の段階 2）で作るものは数えない。連携ライブラリ external/[システム名]/src は数える
    if parts[0] == "external" and len(parts) >= 3 and parts[2] != "src":
        return True
    return False


def source_like_files(root: Path) -> list:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        parts = rel_dir.parts
        dirnames[:] = sorted(d for d in dirnames if not _skipped_dir(parts + (d,)))
        # external/[システム名]/ の直下のファイル（接続テストのスクリプトなど）も数えない
        if parts[:1] == ("external",) and len(parts) < 3:
            continue
        for name in sorted(filenames):
            if Path(name).suffix.lower() in SOURCE_EXTS:
                found.append((rel_dir / name).as_posix())
    return found


def gate(root: Path) -> int:
    data = load(root)
    if data["src"]:
        return 0
    found = source_like_files(root)
    if not found and data["files"]:
        return 0   # プログラムの無い製品（指示の文書だけなど）
    if not found:
        print(f"isdd: ソースディレクトリの一覧（{TARGETS_PATH} の src）が空で、ソースらしいファイルも無いので、検査をせずに通します（設計の前の段階）。")
        return SKIP_EXIT
    print(f"エラー: ソースディレクトリの一覧（{TARGETS_PATH} の src）が空なのに、ソースらしいファイルが {len(found)} 件あります:")
    for rel in found[:SHOW_LIMIT]:
        print(f"  - {rel}")
    if len(found) > SHOW_LIMIT:
        print(f"  - ほか {len(found) - SHOW_LIMIT} 件")
    print("直し方:")
    print("  - isdd の文書が無い既存のコードなら、isdd-reverse-engineering で一覧と文書を作る。")
    print("  - 設計の前に書いたコードなら、設計が決まるまで消すか、ユーザーに扱いを確かめる。")
    print("  - 設計が済んでいるなら、isdd-build が設計書のディレクトリ構成から isdd_setup.py --src で一覧を入れる。")
    print("isdd: ソースディレクトリの一覧が空なのに、ソースらしいファイルがあります。上の「直し方」に従ってください。", file=sys.stderr)
    return 1


def main(argv: list) -> int:
    root = Path(".").resolve()
    if not argv or argv[0] not in ("gate", "get", "show"):
        print(__doc__, file=sys.stderr)
        return 2
    if argv[0] == "gate":
        return gate(root)
    data = load(root)
    if argv[0] == "get":
        if len(argv) != 2 or argv[1] not in DEFAULTS:
            print(f"エラー: get には {', '.join(DEFAULTS)} のどれかを渡す", file=sys.stderr)
            return 2
        value = data[argv[1]]
        print("\n".join(value) if isinstance(value, list) else value)
        return 0
    print(f"ソースディレクトリ: {', '.join(data['src']) if data['src'] else '（空）'}")
    if data["files"]:
        print(f"ファイル単位で対応表に載せる範囲: {', '.join(data['files'])}")
    print(f"対応表の粒度: {data['granularity']}")
    print(f"E2E のディレクトリ: {data['e2e_dir']}")
    if not data["src"] and not data["files"]:
        print(f"エラー: ソースディレクトリの一覧（{TARGETS_PATH} の src）が空なので、実装を始められません。"
              "詳細設計書のディレクトリ構成から、isdd-setup の isdd_setup.py に --src を付けて入れてください。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
