"""tree-sitter で読む言語の単体テスト（trace-map-rules.md「tree-sitter で読む言語」の規則から書く）

実物の tree-sitter は標準ライブラリの外なので、ここでは同じ呼び出し方の代役のパッケージを一時フォルダに作って確かめる。
実物での確かめは tests/README.md の「実物の tree-sitter での確かめ」のコマンドで行う。
"""

import json
import os
import subprocess
import sys
import unittest

from helpers import SCRIPTS, TempDirMixin, write

CHECKER = str(SCRIPTS / "trace_map_checker.py")

# 「function 名前」と「module 名前 … end」だけを読む代役。呼び出し方は tree-sitter 0.27 と同じ
FAKE_CORE = '''
import re
class Node:
    def __init__(self, text, start, end):
        self.text, self.start_byte, self.end_byte = text, start, end
class Language:
    def __init__(self, ptr): pass
class Parser:
    def __init__(self, language): pass
    def parse(self, data):
        class Tree: root_node = data
        return Tree
class Query:
    def __init__(self, language, source): self.source = source
class QueryCursor:
    def __init__(self, query): pass
    def matches(self, data):
        text = data.decode()
        out = []
        for m in re.finditer(r"module (\\w+)(.*?)\\nend", text, re.S):
            out.append((0, {"definition.module": [Node(b"", m.start(), m.end())], "name": [Node(m.group(1).encode(), 0, 0)]}))
        for m in re.finditer(r"function (\\w+)", text):
            out.append((0, {"definition.function": [Node(b"", m.start(), m.end())], "name": [Node(m.group(1).encode(), 0, 0)]}))
        return out
'''


class TreeSitterTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        write(self.tmp, "docs/detail_design.md", "## 5. クラス設計\n\n| DS-ID | 名前 |\n|---|---|\n| `DS-FN-ADD` | add |\n| `DS-CL-CALC` | Calc |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n"
              "| `DS-CL-CALC` | `src/calc.zz::Calc` | 型 |\n| `DS-FN-ADD` | `src/calc.zz::Calc.add` | 関数 |\n")
        write(self.tmp, "src/calc.zz", "module Calc\n  function add\n  function extra\nend\n")
        self.site = self.tmp / "site"

    def install(self, core="0.27.0", lang="1.2.0", tags=True):
        write(self.site, "tree_sitter/__init__.py", FAKE_CORE)
        write(self.site, f"tree_sitter-{core}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: tree-sitter\nVersion: {core}\n")
        write(self.site, "tree_sitter_zz/__init__.py", "def language():\n    return 0\n" + ("TAGS_QUERY = '(x) @definition.function'\n" if tags else ""))
        write(self.site, f"tree_sitter_zz-{lang}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: tree-sitter-zz\nVersion: {lang}\n")

    def config(self, ext=".zz"):
        write(self.tmp, "scripts/isdd/tree_sitter.json", json.dumps({"tree_sitter": "0.27.0", "languages": {
            ext: {"package": "tree-sitter-zz", "version": "1.2.0", "module": "tree_sitter_zz", "url": "https://example.com/zz"}}}))

    def check(self):
        env = dict(os.environ, PYTHONPATH=str(self.site), ISDD_EXT_NO_USER="1")
        proc = subprocess.run([sys.executable, CHECKER, "docs/detail_design.md", "docs/trace_map.md", "src"],
                              cwd=self.tmp, capture_output=True, text=True, env=env)
        return proc.returncode, proc.stdout + proc.stderr

    # 登録が無い拡張子は、いままでどおり読まない（ソースとして数えない）
    def test_without_config_language_is_not_read(self):
        self.install()
        code, out = self.check()
        self.assertNotIn("extra", out)
        self.assertNotIn("tree-sitter", out)

    # 登録した言語は定義まで読む。型の中の関数はメソッドになり、対応表に無い関数は警告に出る
    def test_registered_language_is_scanned(self):
        self.install()
        self.config()
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("src/calc.zz::Calc.extra", out)
        self.assertNotIn("対応表が指す", out)

    # 登録したのにパッケージが無ければ、入れ方を出して止まる
    def test_missing_package_stops(self):
        self.config()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("pip install tree-sitter==0.27.0 tree-sitter-zz==1.2.0", out)

    # 入っている版が固定した版と違えば止まる（本体も、言語のパッケージも）
    def test_version_mismatch_stops(self):
        self.config()
        for kwargs, name in (({"lang": "1.3.0"}, "tree-sitter-zz"), ({"core": "0.23.2"}, "tree-sitter の版")):
            import shutil
            shutil.rmtree(self.site, ignore_errors=True)
            self.install(**kwargs)
            code, out = self.check()
            self.assertEqual(code, 1, out)
            self.assertIn(name, out)
            self.assertIn("版が違う", out)

    # 定義を拾う問い合わせ（tags.scm）がパッケージに無い言語は読めないので止まる
    def test_package_without_tags_query_stops(self):
        self.install(tags=False)
        self.config()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("tags.scm", out)

    # 同梱の処理で読む言語は登録できない（1 つの言語を読む方法は 1 つ）
    def test_bundled_language_cannot_be_registered(self):
        self.install()
        self.config(ext=".py")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("同梱の処理で読む言語", out)

    # 依存チェックは、登録した言語で、ほかのファイルが定義する型・モジュールの名前の出現を依存として引く
    def test_dependency_checker_finds_type_name_dependency(self):
        self.install()
        self.config()
        write(self.tmp, "src/domain/order.zz", "module Order\n  function total\n  Repo\nend\n")
        write(self.tmp, "src/infra/repo.zz", "module Repo\n  function sum\nend\n")
        write(self.tmp, "scripts/isdd/dependencies.json", json.dumps({"rules": [{"from": "src/domain", "deny": ["src/infra"]}]}))
        env = dict(os.environ, PYTHONPATH=str(self.site), ISDD_EXT_NO_USER="1")
        run = lambda: subprocess.run([sys.executable, str(SCRIPTS / "dependency_checker.py"), "scripts/isdd/dependencies.json", "src"],
                                     cwd=self.tmp, capture_output=True, text=True, env=env)
        proc = run()
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("src/domain/order.zz:3 → src/infra/repo.zz", proc.stdout)
        # 逆向き（基盤 → ドメイン）は規則に無いので違反にしない
        self.assertNotIn("src/infra/repo.zz:", proc.stdout)
        # 登録したのにパッケージが無ければ、依存チェックも止まる
        import shutil
        shutil.rmtree(self.site)
        proc = run()
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("[tree-sitter]", proc.stdout)


if __name__ == "__main__":
    unittest.main()
