"""design_carryover_checker.py の単体テスト（spec-requirements.md「設計へ回す事項」、spec-design.md）"""

import unittest

from helpers import TempDirMixin, run_script, write

CARRYOVER = """
# 設計へ回す事項

| 番号 | 事項 | 出どころ（問いと回答） | 設計の場所 |
|---|---|---|---|
| 1 | 保存はファイル 1 つにまとめ、書き込みは一時ファイルを経て置き換える | 問い 4 の回答 A | {first} |
| 2 | 版を出す前の検査は、ビルドの道具の最初に置く | 問い 7 の回答「ビルドの前に」 | {second} |
"""

DESIGN = """
## 5. クラス設計

| DS-ID | クラス |
|---|---|
| `DS-CL-TASK-STORE` | 保存 |

## 9. 運用設計

版を出す前の検査の手順。
"""


class DesignCarryoverCheckerTest(TempDirMixin, unittest.TestCase):
    def test_count_and_link_are_printed(self):
        # 要件定義書の確認を求める応答に写す行
        project = self.tmp / "my project"
        write(project, ".history/20261213-todo/design_carryover.md", CARRYOVER.format(first="", second=""))
        code, out = run_script("design_carryover_checker.py", [".history/20261213-todo/design_carryover.md"], cwd=project)
        self.assertEqual(code, 0, out)
        target = str(project.resolve() / ".history" / "20261213-todo" / "design_carryover.md").replace(" ", "%20")
        self.assertIn(f"設計へ回す事項: 2 件 [.history/20261213-todo/design_carryover.md]({target})", out)

    def test_missing_file_is_not_an_issue(self):
        design = write(self.tmp, "detail_design.md", DESIGN)
        for args in ([], ["--design", str(design)]):
            code, out = run_script("design_carryover_checker.py", [str(self.tmp / "design_carryover.md")] + args)
            self.assertEqual(code, 0, out)
            self.assertIn("設計へ回す事項: 無し", out)

    def test_empty_place_fails(self):
        path = write(self.tmp, "design_carryover.md", CARRYOVER.format(first="`DS-CL-TASK-STORE`", second=""))
        design = write(self.tmp, "detail_design.md", DESIGN)
        code, out = run_script("design_carryover_checker.py", [str(path), "--design", str(design)])
        self.assertEqual(code, 1, out)
        self.assertIn("設計の場所が空: 2", out)

    def test_design_id_missing_from_design_fails(self):
        path = write(self.tmp, "design_carryover.md",
                     CARRYOVER.format(first="`DS-CL-TASK-WRITER`", second="9. 運用設計"))
        design = write(self.tmp, "detail_design.md", DESIGN)
        code, out = run_script("design_carryover_checker.py", [str(path), "--design", str(design)])
        self.assertEqual(code, 1, out)
        self.assertIn("設計書に無い設計 ID: 1", out)
        self.assertIn("DS-CL-TASK-WRITER", out)

    def test_filled_rows_pass_and_section_only_rows_are_listed(self):
        path = write(self.tmp, "design_carryover.md",
                     CARRYOVER.format(first="`DS-CL-TASK-STORE`", second="9. 運用設計"))
        design = write(self.tmp, "detail_design.md", DESIGN)
        code, out = run_script("design_carryover_checker.py", [str(path), "--design", str(design)])
        self.assertEqual(code, 0, out)
        self.assertIn("節の名前だけの行: 1 件", out)
        self.assertIn("2（版を出す前の検査", out)

    def test_design_id_in_canonical_design_is_found_in_change_flow(self):
        # 変更フロー: 変更設計書と正本の設計書の両方を渡す
        path = write(self.tmp, "design_carryover.md",
                     CARRYOVER.format(first="`DS-CL-TASK-STORE`", second="`DS-FN-CHECK-BEFORE-BUILD`"))
        canonical = write(self.tmp, "docs/detail_design.md", DESIGN)
        change = write(self.tmp, "change_detail_design.md",
                       "| 区分 | DS-ID | 関数 |\n|---|---|---|\n| [追加] | `DS-FN-CHECK-BEFORE-BUILD` | 検査 |\n")
        code, out = run_script("design_carryover_checker.py", [str(path), "--design", str(change), str(canonical)])
        self.assertEqual(code, 0, out)

    def test_table_without_place_column_fails(self):
        path = write(self.tmp, "design_carryover.md", "| 番号 | 事項 |\n|---|---|\n| 1 | 何か |\n")
        code, out = run_script("design_carryover_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("設計の場所", out)


if __name__ == "__main__":
    unittest.main()
