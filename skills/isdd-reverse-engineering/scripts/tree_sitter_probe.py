#!/usr/bin/env python3
"""
Tree-sitter Probe（言語のパッケージが、対応表チェックで使えるかを、入れる前に確かめる）

目的:
  対応表チェックが tree-sitter で関数とクラスを読むには、言語のパッケージに定義を拾う問い合わせ
  （queries/tags.scm か TAGS_QUERY）が入っている必要がある。入っていない言語（配布の版による）では、
  tree-sitter を選んでも使えない。設計の判断の案を出す前に、これを確かめる。

やること:
  PyPI からパッケージの配布ファイルを 1 つ取り、インストールせずに中の一覧を読む。

使用方法:
  python3 tree_sitter_probe.py <パッケージ名> [<版>]     例: python3 tree_sitter_probe.py tree-sitter-lua
  python3 tree_sitter_probe.py --file <配布ファイル>      取得済みの .whl / .tar.gz を調べる

出力:
  パッケージの名前・版・配布元の URL・要る Python の版と、「使える」「使えない」の判定。

終了コード:
  0: 定義が入っている（tree-sitter を使う案を出せる）
  1: 定義が入っていない（tree-sitter は使えない。使わないと記録する）
  2: 確かめられない（インターネットに出られない、パッケージが無いなど。「未確認」として扱う）
"""

import io
import json
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile
from typing import List, Optional, Tuple

PYPI = 'https://pypi.org/pypi'
TIMEOUT = 30


def has_tags(names_and_readers) -> bool:
    """配布ファイルの中に、定義を拾う問い合わせがあるか。names_and_readers は (名前, 中身を返す関数) の並び"""
    for name, read in names_and_readers:
        lower = name.lower()
        if lower.endswith('queries/tags.scm'):
            return True
        if lower.endswith('.py') and b'TAGS_QUERY' in read():
            return True
    return False


def inspect_archive(filename: str, data: bytes) -> Optional[bool]:
    """配布ファイル（.whl・.zip・.tar.gz）に定義があるか。読めない形式は None"""
    try:
        if filename.endswith(('.whl', '.zip')):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                return has_tags((n, (lambda n=n: z.read(n))) for n in z.namelist())
        if filename.endswith(('.tar.gz', '.tgz')):
            with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as t:
                members = [m for m in t.getmembers() if m.isfile()]
                return has_tags((m.name, (lambda m=m: t.extractfile(m).read())) for m in members)
    except (zipfile.BadZipFile, tarfile.TarError, OSError):
        return None
    return None


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'tree-sitter-probe'}), timeout=TIMEOUT) as res:
        return res.read()


def pick_file(files: List[dict]) -> Optional[dict]:
    """調べる配布ファイルを 1 つ選ぶ（小さいほうが速い。wheel を優先）"""
    wheels = [f for f in files if f.get('filename', '').endswith('.whl')]
    sdists = [f for f in files if f.get('filename', '').endswith(('.tar.gz', '.zip'))]
    for group in (wheels, sdists):
        if group:
            return min(group, key=lambda f: f.get('size') or 0)
    return None


def probe(package: str, version: str = '') -> Tuple[int, List[str]]:
    url = f"{PYPI}/{package}/{version}/json" if version else f"{PYPI}/{package}/json"
    try:
        meta = json.loads(fetch(url).decode('utf-8'))
    except urllib.error.HTTPError as e:
        return 2, [f"確かめられない: PyPI に {package}{' ' + version if version else ''} が無い（{e.code}）"]
    except (urllib.error.URLError, OSError, ValueError) as e:
        return 2, [f"確かめられない: PyPI に届かない（{e}）。案には「未確認」と書く"]
    info = meta.get('info', {})
    found_version = info.get('version', version)
    lines = [f"パッケージ: {info.get('name', package)}", f"版: {found_version}",
             f"配布元: https://pypi.org/project/{info.get('name', package)}/{found_version}/",
             f"要る Python: {info.get('requires_python') or '指定なし'}"]
    chosen = pick_file(meta.get('urls', []))
    if not chosen:
        return 2, lines + ["確かめられない: 配布ファイルが無い"]
    try:
        result = inspect_archive(chosen['filename'], fetch(chosen['url']))
    except (urllib.error.URLError, OSError) as e:
        return 2, lines + [f"確かめられない: 配布ファイルを取れない（{e}）"]
    return verdict(result, lines + [f"調べたファイル: {chosen['filename']}"])


def verdict(result: Optional[bool], lines: List[str]) -> Tuple[int, List[str]]:
    if result is None:
        return 2, lines + ["確かめられない: 配布ファイルを読めない"]
    if result:
        return 0, lines + ["✓ 使える: 定義を拾う問い合わせ（tags.scm）が入っている。tree-sitter を使う案を出せる"]
    return 1, lines + ["✗ 使えない: 定義を拾う問い合わせ（tags.scm）が入っていない。この版では対応表チェックが関数を読めないので、"
                       "tree-sitter を使う案を出さず、使わないと記録する（scripts/isdd/tree_sitter.json の unused）"]


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print(__doc__)
        return 2
    if args[0] == '--file':
        if len(args) < 2:
            print(__doc__)
            return 2
        try:
            with open(args[1], 'rb') as f:
                data = f.read()
        except OSError as e:
            print(f"確かめられない: {e}")
            return 2
        code, lines = verdict(inspect_archive(args[1], data), [f"調べたファイル: {args[1]}"])
    else:
        code, lines = probe(args[0], args[1] if len(args) > 1 else '')
    print("Tree-sitter Probe\n" + "=" * 50)
    for line in lines:
        print(line)
    return code


if __name__ == '__main__':
    sys.exit(main())
