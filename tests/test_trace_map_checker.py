"""trace_map_checker.py の単体テスト"""

import json
import unittest

from helpers import TempDirMixin, run_script, write

DESIGN = """
| DS-ID | 内容 |
|---|---|
| `DS-MD-HELLO-MODULE-FT-PRINT-HELLO` | モジュール |
| `DS-CL-HELLO-PRINTER-FT-PRINT-HELLO` | クラス |
| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | メソッド |
"""

MAP = """
| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-MD-HELLO-MODULE-FT-PRINT-HELLO` | `src/hello.py` | |
| `DS-CL-HELLO-PRINTER-FT-PRINT-HELLO` | `src/hello.py::HelloPrinter` | |
| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `src/hello.py::HelloPrinter.print_hello` | |
"""

CODE = """
class HelloPrinter:
    def print_hello(self) -> None:
        print("Hello")

    def _internal(self) -> None:
        pass
"""


class TraceMapCheckerTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        write(self.tmp, "docs/detail_design.md", DESIGN)
        write(self.tmp, "src/hello.py", CODE)

    def run_checker(self, trace_map: str, strict: bool = True):
        write(self.tmp, "docs/trace_map.md", trace_map)
        args = ["docs/detail_design.md", "docs/trace_map.md", "src"] + (["--strict"] if strict else [])
        return run_script("trace_map_checker.py", args, cwd=self.tmp)

    def test_complete_map_passes_strict(self):
        code, out = self.run_checker(MAP)
        self.assertEqual(code, 0, out)

    def test_renamed_function_is_error(self):
        code, out = self.run_checker(MAP.replace("print_hello`", "print_hi`"), strict=False)
        self.assertEqual(code, 1, out)

    def test_unknown_ds_id_is_error(self):
        bad = MAP + "| `DS-FN-GHOST-FT-GHOST` | `src/hello.py::HelloPrinter.print_hello` | |\n"
        code, out = self.run_checker(bad, strict=False)
        self.assertEqual(code, 1, out)
        self.assertIn("DS-FN-GHOST-FT-GHOST", out)

    def test_unknown_ds_id_shows_fix_hint(self):
        bad = MAP + "| `DS-FN-GHOST-FT-GHOST` | `src/hello.py::HelloPrinter.print_hello` | |\n"
        code, out = self.run_checker(bad, strict=False)
        self.assertIn("直し方", out)
        self.assertIn("設計書に ID を書き足して通さないでください", out)
        self.assertIn("isdd-spec", out)
        self.assertIn("コードには要件 ID・設計 ID を書きません", out)

    def test_unregistered_function_shows_fix_hint(self):
        write(self.tmp, "src/hello.py", CODE + "\ndef extra() -> None:\n    pass\n")
        code, out = self.run_checker(MAP, strict=True)
        self.assertIn("設計に無い要素（作りすぎ）", out)

    def test_renamed_function_shows_fix_hint(self):
        code, out = self.run_checker(MAP.replace("print_hello`", "print_hi`"), strict=False)
        self.assertIn("対応表（docs/trace_map.md）の修飾名も直してください", out)

    def test_passing_map_shows_no_fix_hint(self):
        code, out = self.run_checker(MAP)
        self.assertNotIn("直し方", out)

    def test_unregistered_public_function_is_warning(self):
        write(self.tmp, "src/hello.py", CODE + "\ndef extra() -> None:\n    pass\n")
        code, _ = self.run_checker(MAP, strict=False)
        self.assertEqual(code, 0)
        code, out = self.run_checker(MAP, strict=True)
        self.assertEqual(code, 1, out)
        self.assertIn("extra", out)

    def test_private_and_test_files_are_ignored(self):
        write(self.tmp, "src/test_hello.py", "def test_x():\n    pass\n")
        code, out = self.run_checker(MAP)
        self.assertEqual(code, 0, out)

    def test_ds_md_must_point_to_file(self):
        bad = MAP.replace("| `src/hello.py` |", "| `src/hello.py::HelloPrinter` |")
        code, out = self.run_checker(bad, strict=False)
        self.assertEqual(code, 1, out)

    def test_source_file_as_scope_limits_scan(self):
        # --src にファイルを書くと、そのファイルだけを走査する（同じディレクトリの他のファイルは未登録にならない）
        write(self.tmp, "src/other.py", "def unrelated() -> None:\n    pass\n")
        write(self.tmp, "docs/trace_map.md", MAP)
        code, out = run_script("trace_map_checker.py", ["docs/detail_design.md", "docs/trace_map.md", "src", "--strict"], cwd=self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("other.py", out)
        code, out = run_script("trace_map_checker.py", ["docs/detail_design.md", "docs/trace_map.md", "src/hello.py", "--strict"], cwd=self.tmp)
        self.assertEqual(code, 0, out)

    def test_exclude_glob_skips_files(self):
        write(self.tmp, "src/vendor/lib.py", "def vendored() -> None:\n    pass\n")
        write(self.tmp, "src/legacy_old.py", "def old() -> None:\n    pass\n")
        write(self.tmp, "docs/trace_map.md", MAP)
        base = ["docs/detail_design.md", "docs/trace_map.md", "src", "--strict"]
        code, out = run_script("trace_map_checker.py", base, cwd=self.tmp)
        self.assertEqual(code, 1, out)
        code, out = run_script("trace_map_checker.py", base + ["--exclude", "src/vendor", "--exclude", "src/legacy_*"], cwd=self.tmp)
        self.assertEqual(code, 0, out)

    def test_typescript_arrow_function_is_symbol(self):
        write(self.tmp, "docs/detail_design.md", DESIGN + "| `DS-MD-UTIL-FT-PRINT-HELLO` | ts |\n| `DS-FN-FORMAT-FT-PRINT-HELLO` | ts |\n")
        write(self.tmp, "src/util.ts", "export const format = (s: string): string => s.trim();\n")
        extra = "| `DS-MD-UTIL-FT-PRINT-HELLO` | `src/util.ts` | |\n| `DS-FN-FORMAT-FT-PRINT-HELLO` | `src/util.ts::format` | |\n"
        code, out = self.run_checker(MAP + extra)
        self.assertEqual(code, 0, out)

    CS_DESIGN = DESIGN + "| `DS-MD-SVC-FT-PRINT-HELLO` | cs |\n| `DS-CL-SVC-FT-PRINT-HELLO` | cs |\n| `DS-FN-RUN-FT-PRINT-HELLO` | cs |\n"
    CS_CODE = """
        namespace App.Services
        {
            // public class Ghost { public void Nope() { } }
            public class Svc
            {
                public void Run(int id)
                {
                    if (id > 0) { Helper(); }
                }
                private void Helper() { }
            }
        }
        """
    CS_MAP = ("| `DS-MD-SVC-FT-PRINT-HELLO` | `src/Svc.cs` | |\n| `DS-CL-SVC-FT-PRINT-HELLO` | `src/Svc.cs::Svc` | |\n"
              "| `DS-FN-RUN-FT-PRINT-HELLO` | `src/Svc.cs::Svc.Run` | |\n")

    # trace-map-rules.md「言語ごとの確認の深さ」: C# もクラス・メソッドまで読む
    def test_csharp_symbols_are_checked(self):
        write(self.tmp, "docs/detail_design.md", self.CS_DESIGN)
        write(self.tmp, "src/Svc.cs", self.CS_CODE)
        code, out = self.run_checker(MAP + self.CS_MAP)
        self.assertEqual(code, 0, out)
        code, out = self.run_checker(MAP + self.CS_MAP.replace("Svc.Run`", "Svc.Start`"), strict=False)
        self.assertEqual(code, 1, out)
        self.assertIn("存在しない修飾名", out)
        write(self.tmp, "src/Svc.cs", self.CS_CODE.replace("private void Helper() { }", "private void Helper() { }\n        public void Extra() { }"))
        code, out = self.run_checker(MAP + self.CS_MAP)
        self.assertEqual(code, 1, out)
        self.assertIn("未登録のメソッド: src/Svc.cs::Svc.Extra", out)
        self.assertNotIn("Ghost", out)

    # 非公開の関数は未登録の警告を出さない。対応表に書いてあれば存在を確かめる
    def test_private_member_is_not_warned_but_can_be_mapped(self):
        write(self.tmp, "docs/detail_design.md", self.CS_DESIGN + "| `DS-FN-HELPER-FT-PRINT-HELLO` | cs |\n")
        write(self.tmp, "src/Svc.cs", self.CS_CODE)
        code, out = self.run_checker(MAP + self.CS_MAP, strict=False)
        self.assertNotIn("Helper", out)
        code, out = self.run_checker(MAP + self.CS_MAP + "| `DS-FN-HELPER-FT-PRINT-HELLO` | `src/Svc.cs::Svc.Helper` | |\n")
        self.assertEqual(code, 0, out)

    def test_plain_method_name_is_still_accepted_for_java(self):
        write(self.tmp, "docs/detail_design.md", self.CS_DESIGN)
        write(self.tmp, "src/Svc.java", "public class Svc {\n    public void run(int id) {\n        if (id > 0) { return; }\n    }\n}\n")
        java_map = ("| `DS-MD-SVC-FT-PRINT-HELLO` | `src/Svc.java` | |\n| `DS-CL-SVC-FT-PRINT-HELLO` | `src/Svc.java::Svc` | |\n"
                    "| `DS-FN-RUN-FT-PRINT-HELLO` | `src/Svc.java::run` | |\n")
        code, out = self.run_checker(MAP + java_map)
        self.assertEqual(code, 0, out)

    def test_csharp_test_function_can_be_mapped(self):
        write(self.tmp, "docs/detail_design.md", DESIGN + "### 8-2. E2E テストのシナリオ\n| `DS-TS-ORDER-E2E` | シナリオ |\n")
        write(self.tmp, "e2e/OrderTests.cs", "public class OrderTests\n{\n    [Test]\n    public void CancelOrder()\n    {\n    }\n}\n")
        write(self.tmp, "docs/trace_map.md", MAP + "| `DS-TS-ORDER-E2E` | `e2e/OrderTests.cs::OrderTests.CancelOrder` | |\n")
        args = ["docs/detail_design.md", "docs/trace_map.md", "src", "--tests", "e2e", "--strict"]
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 0, out)
        write(self.tmp, "docs/trace_map.md", MAP + "| `DS-TS-ORDER-E2E` | `e2e/OrderTests.cs::OrderTests.Missing` | |\n")
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("テストに存在しない修飾名", out)

    def test_file_only_language_checks_name_in_file(self):
        write(self.tmp, "docs/detail_design.md", DESIGN + "| `DS-MD-SVC-FT-PRINT-HELLO` | lua |\n| `DS-FN-RUN-FT-PRINT-HELLO` | lua |\n")
        write(self.tmp, "src/svc.lua", "function run_all()\nend\n")
        lua = "| `DS-MD-SVC-FT-PRINT-HELLO` | `src/svc.lua` | |\n| `DS-FN-RUN-FT-PRINT-HELLO` | `src/svc.lua::run_all` | |\n"
        # tree-sitter を使うかの決定が記録されていなければ、警告で止まる（--strict）
        code, out = self.run_checker(MAP + lua)
        self.assertEqual(code, 1, out)
        self.assertIn("tree-sitter を使うかの決定が記録されていない: .lua", out)
        # 使わないと記録すれば、名前がファイルにあるかだけを確かめて通る
        write(self.tmp, "scripts/isdd/tree_sitter.json", '{"unused": [".lua"]}')
        code, out = self.run_checker(MAP + lua)
        self.assertEqual(code, 0, out)
        self.assertIn("確認対象外 1 件", out)
        code, out = self.run_checker(MAP + lua.replace("run_all`", "run`"), strict=False)
        self.assertEqual(code, 1, out)
        self.assertIn("存在しない修飾名", out)

    # Vue は <script> の関数まで確かめる。最上位に無い名前（Options API の methods）は、名前があれば確認対象外。tree-sitter は聞かない
    def test_vue_component_functions_are_checked(self):
        write(self.tmp, "docs/detail_design.md", DESIGN + "| `DS-MD-LIST-FT-PRINT-HELLO` | vue |\n| `DS-FN-ADD-FT-PRINT-HELLO` | vue |\n")
        write(self.tmp, "src/List.vue", "<template><button @click=\"add\">{{ n }}</button></template>\n"
              "<script setup lang=\"ts\">\nfunction add() {}\nfunction remove() {}\n</script>\n")
        vue = "| `DS-MD-LIST-FT-PRINT-HELLO` | `src/List.vue` | |\n| `DS-FN-ADD-FT-PRINT-HELLO` | `src/List.vue::add` | |\n"
        code, out = self.run_checker(MAP + vue)
        self.assertEqual(code, 1, out)
        self.assertIn("対応表に未登録の関数: src/List.vue::remove", out)
        self.assertNotIn("tree-sitter", out)
        code, out = self.run_checker(MAP + vue + "| `DS-FN-ADD-FT-PRINT-HELLO` | `src/List.vue::remove` | |\n")
        self.assertEqual(code, 0, out)
        code, out = self.run_checker(MAP + vue.replace("::add`", "::addItem`"), strict=False)
        self.assertEqual(code, 1, out)
        self.assertIn("コードに存在しない修飾名です（改名・削除の見落とし）: src/List.vue::addItem", out)
        # Options API: methods の中の関数は最上位に無い。名前が <script> にあれば確認対象外、<template> にしか無ければエラー
        write(self.tmp, "src/List.vue", "<template><p @click=\"onlyInTemplate\">x</p></template>\n"
              "<script>\nexport default { methods: { add() {} } }\n</script>\n")
        code, out = self.run_checker(MAP + vue)
        self.assertEqual(code, 0, out)
        self.assertIn("名前がファイルにあることだけ確認: src/List.vue::add", out)
        code, out = self.run_checker(MAP + vue.replace("::add`", "::onlyInTemplate`"), strict=False)
        self.assertEqual(code, 1, out)

    # ビルドの出力（印のファイルがある bin・obj）のファイルに、未登録の警告を出さない
    def test_build_output_is_not_reported_as_unregistered(self):
        write(self.tmp, "src/App.csproj", "<Project />\n")
        write(self.tmp, "src/obj/Debug/Generated.cs", "public class Generated { }\n")
        code, out = self.run_checker(MAP)
        self.assertEqual(code, 0, out)
        write(self.tmp, "src/tools/obj/Own.cs", "public class Own { }\n")
        code, out = self.run_checker(MAP)
        self.assertEqual(code, 1, out)
        self.assertIn("src/tools/obj/Own.cs", out)

    def run_with_change(self, trace_map: str, change_design: str, strict: bool = True):
        write(self.tmp, ".history/20260508-add-bye/change_detail_design.md", change_design)
        write(self.tmp, "docs/active_change", ".history/20260508-add-bye/\n")
        write(self.tmp, "docs/trace_map.md", trace_map)
        args = ["docs/detail_design.md", "docs/trace_map.md", "src", "--active-change", "docs/active_change"]
        return run_script("trace_map_checker.py", args + (["--strict"] if strict else []), cwd=self.tmp)

    def test_active_change_adds_design_ids(self):
        write(self.tmp, "src/hello.py", CODE + "\n    def print_bye(self) -> None:\n        print(\"Bye\")\n")
        change = "| DS-ID | 区分 |\n|---|---|\n| `DS-FN-PRINT-BYE-FT-PRINT-BYE` | [追加] |\n"
        extra = "| `DS-FN-PRINT-BYE-FT-PRINT-BYE` | `src/hello.py::HelloPrinter.print_bye` | |\n"
        code, out = self.run_checker(MAP + extra, strict=False)
        self.assertEqual(code, 1, out)
        code, out = self.run_with_change(MAP + extra, change)
        self.assertEqual(code, 0, out)
        self.assertIn("進行中の変更", out)

    def test_active_change_deleted_id_left_in_map_is_warning(self):
        change = "| DS-ID | 区分 |\n|---|---|\n| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | [削除] |\n"
        code, out = self.run_with_change(MAP, change, strict=False)
        self.assertEqual(code, 0, out)
        code, out = self.run_with_change(MAP, change, strict=True)
        self.assertEqual(code, 1, out)
        self.assertIn("削除する設計 ID が残っています", out)

    def test_active_change_pointer_to_missing_design_is_error(self):
        write(self.tmp, "docs/active_change", ".history/none/\n")
        write(self.tmp, "docs/trace_map.md", MAP)
        args = ["docs/detail_design.md", "docs/trace_map.md", "src", "--active-change", "docs/active_change"]
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("change_detail_design.md", out)

    def test_bug_report_without_change_design_checks_canonical_only(self):
        """不具合修正で設計を変えない場合は、変更設計書が無く bug_report.md だけがある（spec-bugfix.md）"""
        write(self.tmp, ".history/20260601-fix-newline/bug_report.md", "# 不具合の記録\n")
        write(self.tmp, "docs/active_change", ".history/20260601-fix-newline/\n")
        write(self.tmp, "docs/trace_map.md", MAP)
        args = ["docs/detail_design.md", "docs/trace_map.md", "src", "--strict", "--active-change", "docs/active_change"]
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertIn("進行中の変更", out)
        self.assertIn("不具合修正", out)

    def test_absent_pointer_checks_canonical_only(self):
        write(self.tmp, "docs/trace_map.md", MAP)
        args = ["docs/detail_design.md", "docs/trace_map.md", "src", "--strict", "--active-change", "docs/active_change"]
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertNotIn("進行中の変更", out)

    def test_missing_map_is_error(self):
        code, out = run_script("trace_map_checker.py", ["docs/detail_design.md", "docs/none.md", "src"], cwd=self.tmp)
        self.assertNotEqual(code, 0, out)

    def test_code_realized_id_on_ds_md_row_must_be_mapped(self):
        # 第 7 章の DS-MD の行に並ぶ DS-IF は、そのファイルで実現する要素なので対応表に要る
        design = DESIGN + "\n## 7. コード設計\n\n| DS-ID | ファイル | 実現する設計 ID |\n|---|---|---|\n" \
            "| `DS-MD-HELLO-MODULE-FT-PRINT-HELLO` | src/hello.py | `DS-IF-CLI-ENTRY` |\n"
        write(self.tmp, "docs/detail_design.md", design)
        code, out = self.run_checker(MAP, strict=True)
        self.assertEqual(code, 1, out)
        self.assertIn("DS-IF-CLI-ENTRY", out)
        write(self.tmp, "src/hello.py", CODE + "\ndef main() -> None:\n    HelloPrinter().print_hello()\n")
        code, out = self.run_checker(MAP + "| `DS-IF-CLI-ENTRY` | `src/hello.py::main` | |\n")
        self.assertEqual(code, 0, out)

    def test_ds_ts_row_points_to_test_function(self):
        design = DESIGN + "\n### 8-2. E2E テストのシナリオ\n\n| DS-ID | 目的 |\n|---|---|\n| `DS-TS-HELLO-E2E` | 出力 |\n"
        write(self.tmp, "docs/detail_design.md", design)
        write(self.tmp, "e2e/test_hello.py", "def test_hello():\n    pass\n")
        write(self.tmp, "docs/trace_map.md", MAP)
        args = ["docs/detail_design.md", "docs/trace_map.md", "src", "--strict", "--tests", "e2e"]
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("8-2 のシナリオが対応表に未登録", out)
        write(self.tmp, "docs/trace_map.md", MAP + "| `DS-TS-HELLO-E2E` | `e2e/test_hello.py::test_hello` | |\n")
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 0, out)
        # テストディレクトリが無ければ DS-TS の警告は出ない
        write(self.tmp, "docs/trace_map.md", MAP)
        code, out = run_script("trace_map_checker.py", args[:-2] + ["--tests", "none"], cwd=self.tmp)
        self.assertEqual(code, 0, out)

    def test_non_ts_row_must_not_point_to_test_file(self):
        write(self.tmp, "e2e/test_hello.py", "def test_hello():\n    pass\n")
        write(self.tmp, "docs/trace_map.md", MAP + "| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `e2e/test_hello.py::test_hello` | |\n")
        args = ["docs/detail_design.md", "docs/trace_map.md", "src", "--tests", "e2e"]
        code, out = run_script("trace_map_checker.py", args, cwd=self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("DS-TS の行にだけ", out)

    def test_class_granularity_accepts_unmapped_methods(self):
        write(self.tmp, "src/hello.py", CODE + "\n    def print_bye(self) -> None:\n        pass\n\ndef helper() -> None:\n    pass\n")
        write(self.tmp, "docs/trace_map.md", MAP)
        base = ["docs/detail_design.md", "docs/trace_map.md", "src", "--strict"]
        code, out = run_script("trace_map_checker.py", base, cwd=self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("print_bye", out)
        code, out = run_script("trace_map_checker.py", base + ["--granularity", "class"], cwd=self.tmp)
        self.assertEqual(code, 0, out)
        # 設計書に DS-FN があれば、粒度にかかわらず対応表に要る
        code, out = run_script("trace_map_checker.py", base + ["--granularity=class"], cwd=self.tmp)
        self.assertEqual(code, 0, out)
        write(self.tmp, "docs/trace_map.md", MAP.replace("| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `src/hello.py::HelloPrinter.print_hello` | |\n", ""))
        code, out = run_script("trace_map_checker.py", base + ["--granularity", "class"], cwd=self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("DS-FN-PRINT-HELLO-FT-PRINT-HELLO", out)

    def test_mapping_only_change_is_not_a_deletion(self):
        # 第 11 章で同じ ID を [削除]（旧い対応）と [追加]（新しい対応）の 2 行に書いても、要素は残るので警告しない
        change = ("| DS-ID | 対応要件ID | 区分 |\n|---|---|---|\n"
                  "| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `RQ-FT-PRINT-HELLO` | [削除] |\n"
                  "| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `RQ-FT-PRINT-GREETING` | [追加] |\n")
        code, out = self.run_with_change(MAP, change, strict=True)
        self.assertEqual(code, 0, out)
        self.assertNotIn("削除する設計 ID が残っています", out)
        self.assertIn("削除する設計 ID 0 件", out)

    def test_id_on_unchanged_row_is_not_a_deletion_and_mixed_row_warns(self):
        # [削除] の行にある ID でも、「変更なし（既存）」の行に現れれば残る。[追加] と [削除] が同じ行なら警告
        change = ("| DS-ID | 対応要件ID | 区分 |\n|---|---|---|\n"
                  "| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `RQ-FT-PRINT-HELLO` | [削除] |\n"
                  "| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `RQ-FT-PRINT-GREETING` | 変更なし（既存） |\n")
        code, out = self.run_with_change(MAP, change, strict=True)
        self.assertEqual(code, 0, out)
        mixed = ("| DS-ID | 区分 |\n|---|---|\n"
                 "| `DS-CL-HELLO-PRINTER-FT-PRINT-HELLO` | [削除] 旧 / [追加] 新 |\n")
        code, out = self.run_with_change(MAP, mixed, strict=True)
        self.assertEqual(code, 1, out)
        self.assertIn("同じ行にある", out)
        self.assertNotIn("削除する設計 ID が残っています", out)

    def test_canonical_line_with_literal_deleted_word_is_kept(self):
        # 正本の行に「[削除]」の文字があっても（機能名など）、その行の ID は有効
        write(self.tmp, "docs/detail_design.md", DESIGN.replace("| メソッド |", "| [削除]処理のメソッド |"))
        code, out = self.run_checker(MAP)
        self.assertEqual(code, 0, out)


class NoCodeFileTest(TempDirMixin, unittest.TestCase):
    """定義も実行文も無いファイル（空、宣言と import・再公開だけ）は、対応表に載せるものが無いので未登録の警告を出さない"""

    def setUp(self):
        super().setUp()
        write(self.tmp, "docs/detail_design.md", DESIGN)
        write(self.tmp, "src/hello.py", CODE)
        write(self.tmp, "docs/trace_map.md", MAP)

    def check(self):
        return run_script("trace_map_checker.py", ["docs/detail_design.md", "docs/trace_map.md", "src", "--strict"], cwd=self.tmp)

    def test_declaration_only_files_are_not_warned(self):
        write(self.tmp, "src/__init__.py", '"""パッケージ"""\nfrom .hello import HelloPrinter\n__all__ = ["HelloPrinter"]\n')
        write(self.tmp, "src/doc.go", "// Package src の説明\npackage src\n")
        write(self.tmp, "src/mod.rs", "pub mod hello;\npub use hello::{A, B};\n")
        write(self.tmp, "src/index.ts", "export * from './hello';\nexport { A } from './a';\n")
        write(self.tmp, "src/AssemblyInfo.cs", 'using System.Runtime.CompilerServices;\n[assembly: InternalsVisibleTo("Tests")]\n')
        write(self.tmp, "src/hello.h", "#pragma once\n#include <stdio.h>\n")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("未登録のファイル", out)

    def test_files_with_code_are_still_warned(self):
        cases = {"src/a.go": "package src\nvar N = 1\n", "src/b.rs": "pub mod hello;\nconst N: u32 = 1;\n",
                 "src/c.ts": "import { a } from './a';\na();\n", "src/d.py": "from .hello import HelloPrinter\nHelloPrinter().print_hello()\n",
                 "src/e.ts": "export const x = 1;\n"}
        for name, body in cases.items():
            write(self.tmp, name, body)
        code, out = self.check()
        for name in cases:
            self.assertIn(f"未登録のファイル: {name}", out)



class FileTargetsTest(TempDirMixin, unittest.TestCase):
    """プログラム言語ではない製品のファイルを、ファイル単位で対応表に載せる（trace-map-rules.md「ファイル単位で載せるファイル」）"""

    ROW = "| `DS-MD-RULES` | `rules/fee.rule` | |\n"

    def setUp(self):
        super().setUp()
        write(self.tmp, "docs/detail_design.md", DESIGN + "| `DS-MD-RULES` | 料金の規則 |\n")
        write(self.tmp, "src/hello.py", CODE)
        write(self.tmp, "rules/fee.rule", "平日 -> 100\n")
        write(self.tmp, "README.md", "説明\n")
        self.files("rules/*.rule")

    def files(self, *globs):
        write(self.tmp, "scripts/isdd/targets.json", json.dumps({"src": ["src"], "files": list(globs)}))

    def check(self, rows=ROW, *args, src=("src",)):
        write(self.tmp, "docs/trace_map.md", MAP + rows)
        return run_script("trace_map_checker.py", ["docs/detail_design.md", "docs/trace_map.md", *src, *args], cwd=self.tmp)

    def test_file_in_range_passes_strict_and_files_outside_are_ignored(self):
        code, out = self.check(self.ROW, "--strict")
        self.assertEqual(code, 0, out)
        self.assertIn("ファイル単位で載せる範囲 1 件", out)
        self.assertNotIn("README.md", out)

    def test_unregistered_file_in_range_warns_and_fails_only_in_strict(self):
        write(self.tmp, "rules/tax.rule", "x\n")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("対応表に未登録のファイル（ファイル単位で載せる範囲）: rules/tax.rule", out)
        self.assertEqual(self.check(self.ROW, "--strict")[0], 1)

    def test_missing_file_is_error(self):
        code, out = self.check(self.ROW.replace("fee", "gone"))
        self.assertEqual(code, 1, out)
        self.assertIn("ファイルが見つかりません: rules/gone.rule", out)

    def test_program_file_in_range_is_error(self):
        for name in ("rules/calc.py", "rules/run.sh"):
            with self.subTest(name):
                path = write(self.tmp, name, "x = 1\n")
                self.files("rules/*")
                code, out = self.check()
                self.assertEqual(code, 1, out)
                self.assertIn(f"プログラム言語のファイルがあります: {name}", out)
                path.unlink()

    def test_file_outside_range_is_error_with_reason(self):
        code, out = self.check(self.ROW.replace("rules/fee.rule", "README.md"))
        self.assertEqual(code, 1, out)
        self.assertIn("ファイル単位で載せる範囲の外にあります: README.md", out)

    def test_only_ds_md_with_path_can_point_to_the_file(self):
        code, out = self.check(self.ROW + "| `DS-FN-PRINT-HELLO-FT-PRINT-HELLO` | `rules/fee.rule::平日` | |\n")
        self.assertEqual(code, 1, out)
        self.assertIn("DS-MD の行にファイルパスだけ", out)

    def test_glob_without_files_warns(self):
        self.files("rules/*.rule", "prompts/*.md")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("当たるファイルがありません: prompts/*.md", out)

    def test_binary_file_does_not_break_the_check(self):
        (self.tmp / "rules" / "fee.rule").write_bytes(b"\x00\xff\xfe\x80")
        code, out = self.check(self.ROW, "--strict")
        self.assertEqual(code, 0, out)

    def test_product_without_programs(self):
        write(self.tmp, "docs/detail_design.md", "| DS-ID |\n|---|\n| `DS-MD-RULES` |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n" + self.ROW)
        code, out = run_script("trace_map_checker.py", ["docs/detail_design.md", "docs/trace_map.md", "--strict"], cwd=self.tmp)
        self.assertEqual(code, 0, out)

    def test_without_range_the_result_is_as_before(self):
        write(self.tmp, "scripts/isdd/targets.json", '{"src": ["src"]}')
        write(self.tmp, "docs/detail_design.md", DESIGN)
        code, out = self.check("", "--strict")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ファイル単位", out)


if __name__ == "__main__":
    unittest.main()
