"""doc_index.py（要件定義書・設計書・対応表の行の範囲の索引）の単体テスト"""

import unittest

from helpers import TempDirMixin, run_script, write

REQ = """# 要件

## 3. 機能

| RQ-ID | 機能名 | 対応業務課題ID |
|---|---|---|
| `RQ-FT-PRINT-HELLO` | 出力 | `RQ-BK-CHECK` |

```text
# コードブロックの中は見出しにしない
```

## 7. シナリオ

| RQ-ID | 検証する要件ID |
|---|---|
| `RQ-TS-HELLO` | `RQ-FT-PRINT-HELLO` |
"""

DESIGN = """# 設計

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
| `DS-FN-PRINT_HELLO` | `RQ-FT-PRINT-HELLO` |
"""


class DocIndexTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        write(self.tmp, "docs/requirements.md", REQ)
        write(self.tmp, "docs/detail_design.md", DESIGN)

    def run_index(self, *args):
        return run_script("doc_index.py", list(args), cwd=self.tmp)

    def test_outline_lists_headings_with_line_ranges(self):
        code, out = self.run_index()
        self.assertEqual(code, 0, out)
        self.assertIn("## docs/requirements.md（17 行", out)
        self.assertIn("3-12\t  3. 機能", out)
        self.assertIn("13-17\t  7. シナリオ", out)
        self.assertNotIn("コードブロックの中", out)

    def test_ids_lists_definition_mentions_and_related_ids(self):
        code, out = self.run_index("--ids", "RQ-FT-PRINT-HELLO")
        self.assertEqual(code, 0, out)
        self.assertIn("定義する行\tdocs/requirements.md:7-7", out)
        self.assertIn("ほかに書かれた行\tdocs/requirements.md:17-17", out)
        self.assertIn("ほかに書かれた行\tdocs/detail_design.md:7-7", out)
        self.assertIn("DS-FN-PRINT_HELLO", out)

    def test_unknown_id_says_to_search_the_whole_document(self):
        code, out = self.run_index("--ids", "RQ-FT-NOTHING-HERE")
        self.assertIn("見つからない", out)
        self.assertIn("全文を検索する", out)

    def test_active_change_documents_are_included(self):
        write(self.tmp, "docs/active_change", ".history/20260101-x\n")
        write(self.tmp, ".history/20260101-x/change_requirements.md",
              "## 3. 機能\n\n| 区分 | RQ-ID | 機能名 |\n|---|---|---|\n| [追加] | `RQ-FT-NEW-ONE` | 新しい |\n")
        code, out = self.run_index("--ids", "RQ-FT-NEW-ONE")
        self.assertIn("定義する行\t.history/20260101-x/change_requirements.md:5-5", out)

    def test_nothing_is_written_and_missing_documents_fail(self):
        before = sorted(p.name for p in self.tmp.rglob("*"))
        self.run_index()
        self.assertEqual(before, sorted(p.name for p in self.tmp.rglob("*")))
        for name in ("requirements.md", "detail_design.md"):
            (self.tmp / "docs" / name).unlink()
        code, out = self.run_index()
        self.assertEqual(code, 1, out)


if __name__ == "__main__":
    unittest.main()
