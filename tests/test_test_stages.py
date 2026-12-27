"""要件を確かめるテストの段階（単体・結合・E2E）の単体テスト（design-chapters.md 8-2、trace-map-rules.md「受け入れ判定」から書く）"""

import json
import subprocess
import sys
import unittest

from helpers import SCRIPTS, TempDirMixin, run_script, write
from test_e2e_run import DESIGN, MAP, StaleTest

Project = StaleTest.__mro__[1]   # test_e2e_run の土台。名前で読み込むと、そちらのテストも 2 回流れる
del StaleTest

UNIT = f"{sys.executable} {SCRIPTS / 'unittest_junit.py'} -s tests -t . -o {{xml}}"
STAGED = """
### 8-2. テストのシナリオ

| DS-ID | 目的 | 確かめる段階 | 流す時点 |
|---|---|---|---|
| `DS-TS-A` | a | E2E | 毎回 |
| `DS-TS-B` | b | E2E | 毎回 |
| `DS-TS-C` | c | E2E | 毎回 |
| `DS-TS-A-RULES` | a の組み合わせ | {stage} | 毎回 |

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
| `DS-TS-A` | `RQ-TS-A` |
| `DS-TS-B` | `RQ-TS-B` |
| `DS-TS-C` | `RQ-TS-C` |
| `DS-TS-A-RULES` | `RQ-TS-A` |
"""
RULES = """
import unittest


class Rules(unittest.TestCase):
    def test_small(self):
        {small}

    def test_other(self):
        {other}
"""
ROW = "| `DS-TS-A-RULES` | `tests/test_rules.py::Rules.test_small` | |\n"


class StageProject(Project):
    def setUp(self):
        super().setUp()
        self.stage()
        write(self.tmp, "docs/trace_map.md", MAP + ROW)
        write(self.tmp, "tests/__init__.py", "")
        self.rules()
        self.config(lower_commands=[UNIT])

    def stage(self, value="単体"):
        write(self.tmp, "docs/detail_design.md", STAGED.replace("{stage}", value))

    def rules(self, small="pass", other="pass"):
        write(self.tmp, "tests/test_rules.py", RULES.format(small=small, other=other))


class AcceptanceTest(StageProject):
    def test_unit_result_counts_for_the_requirement(self):
        self.pass_all()
        _, out = self.check()
        self.assertIn("DS-TS-A-RULES: 合格", out)
        self.assertIn("実装済み（E2E、単体）", out)
        self.assertEqual(out.count("確かめた段階: E2E だけ 2 件、E2E と単体 1 件"), 2)

    def test_unit_failure_makes_the_requirement_fail(self):
        self.rules("self.fail()")
        code, out = self.run_e2e()
        self.assertEqual(code, 1, out)
        self.assertIn("E2E は流していない", out)
        self.assertFalse(list((self.tmp / "e2e/results").glob("run-test-*.xml")))
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("DS-TS-A-RULES: 不合格", out)
        self.assertIn("| `RQ-FT-A` | `RQ-TS-A` | `DS-TS-A`, `DS-TS-A-RULES` | `e2e/test_a.py`, `tests/test_rules.py::Rules.test_small` | 不合格 |", out)

    def test_unit_not_run_is_not_implemented(self):
        code, out = self.run_e2e("e2e/test_*.py")
        self.assertEqual(code, 0, out)
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("DS-TS-A-RULES: 未実行", out)
        self.assertIn("`tests/test_rules.py::Rules.test_small` | 未検証 |", out)

    def test_skipped_unit_is_not_run(self):
        self.rules("self.skipTest('x')")
        self.run_e2e()
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("DS-TS-A-RULES: 未実行", out)

    def test_failure_of_unmapped_unit_test_is_reported(self):
        self.rules(other="self.fail()")
        self.run_e2e()
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("対応表のどの行にも結べない失敗が 1 件", out)
        self.assertIn("test_other", out)

    def test_exit_code_without_failure_is_fail(self):
        self.config(lower_commands=[UNIT + "; exit 3"])
        code, out = self.run_e2e()
        self.assertEqual(code, 1, out)
        code, out = self.check()
        self.assertIn("DS-TS-A-RULES: 不合格", out)
        self.assertEqual(code, 1)

    def test_no_commands_is_an_error(self):
        self.config()
        code, out = self.run_e2e()
        self.assertEqual(code, 2)
        self.assertIn("lower_commands が空", out)
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("lower_commands が空", out)

    def test_result_not_written_by_the_runner_is_ignored(self):
        self.pass_all()
        (self.tmp / "e2e/results/run-lower-1-1.xml").write_text("<testsuite/>", encoding="utf-8")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("DS-TS-A-RULES: 未実行", out)

    def test_stage_and_place_must_agree(self):
        self.stage("E2E")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("置き場所が合わない", out)
        self.stage()
        write(self.tmp, "docs/trace_map.md", MAP + ROW.replace("tests/test_rules.py::Rules.test_small", "e2e/test_a.py"))
        _, out = self.check()
        self.assertIn("置き場所が合わない", out)

    def test_scenario_without_e2e_fails(self):
        self.pass_all()
        write(self.tmp, "docs/detail_design.md", STAGED.replace("{stage}", "単体").replace("| `DS-TS-A` | a | E2E | 毎回 |\n", "")
              .replace("| `DS-TS-A` | `RQ-TS-A` |\n", ""))
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("E2E の無いシナリオがある", out)

    def test_xml_dir_with_the_same_test_name_twice_keeps_the_failure(self):
        write(self.tmp, "two.py", """
            import sys
            from pathlib import Path
            for n, body in (("a", "<failure/>"), ("b", "")):
                Path(sys.argv[1], n + ".xml").write_text(
                    f'<testsuite><testcase classname="tests.test_rules.Rules" name="test_small">{body}</testcase></testsuite>')
        """)
        self.config(lower_commands=[f"{sys.executable} two.py {{xml_dir}}"])
        self.assertEqual(self.run_e2e()[0], 1)
        self.assertIn("DS-TS-A-RULES: 不合格", self.check()[1])

    def test_design_without_the_column_is_judged_as_before(self):
        self.config()
        write(self.tmp, "docs/detail_design.md", DESIGN.replace("{when}", "毎回"))
        write(self.tmp, "docs/trace_map.md", MAP)
        self.pass_all()
        _, out = self.check()
        self.assertNotIn("確かめた段階", out)
        self.assertNotIn("単体テスト", out)


class RerunTest(StageProject):
    def lower_plan(self):
        return "単体テスト・結合テスト: 全部を流す" in self.targets()[1]

    def test_unit_test_change_reruns_only_the_unit_tests(self):
        self.pass_all()
        self.rules(other="self.assertTrue(1)")
        names, out = self.targets()
        self.assertEqual(names, "", out)
        self.assertIn("原因: tests/test_rules.py", out)
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("DS-TS-A-RULES: 要再実行", out)
        self.assertIn("DS-TS-A: 合格", out)
        self.pass_all()

    def test_data_of_the_unit_tests_counts(self):
        self.pass_all()
        write(self.tmp, "tests/data/case.csv", "1,2\n")
        self.assertTrue(self.lower_plan())

    def test_mapped_unit_test_folder_does_not_rerun_e2e_but_settings_rerun_both(self):
        write(self.tmp, "tests/data/case.csv", "1\n")
        write(self.tmp, "config/price.json", "1\n")
        write(self.tmp, "drafts/a.png", "1\n")
        self.inputs(("drafts/**", []))
        self.git("add", "-A")
        self.pass_all()
        write(self.tmp, "tests/data/case.csv", "2\n")
        self.assertEqual(self.targets()[0], "")
        self.assertTrue(self.lower_plan())
        self.pass_all()
        write(self.tmp, "drafts/a.png", "2\n")      # 使わないと宣言したファイルでも、単体テストは流す
        self.assertEqual(self.targets()[0], "")
        self.assertTrue(self.lower_plan())
        self.pass_all()
        write(self.tmp, "config/price.json", "2\n")
        self.assertEqual(self.targets()[0], "abc")
        self.assertTrue(self.lower_plan())

    def test_only_the_test_folder_is_excluded(self):
        code = ("import e2e_state as s; print([s.test_folder(p) for p in ('tests/unit/test_a.py', 'game/Core.Tests/A.cs', 'server/test/a.ts', "
                "'config/test_a.py', 'latest/test_a.py', 'a_test.go')])")
        proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(SCRIPTS), capture_output=True, text=True)
        self.assertEqual(proc.stdout.strip(), "['tests', 'game/Core.Tests', 'server/test', 'config/test_a.py', 'latest/test_a.py', 'a_test.go']",
                         proc.stderr)

    def test_e2e_change_does_not_rerun_the_unit_tests(self):
        self.pass_all()
        self.case("a", "self.assertTrue(1)")
        self.assertFalse(self.lower_plan())

    def test_product_change_reruns_both(self):
        self.pass_all()
        write(self.tmp, "src/app.py", "x = 2\n")
        self.assertEqual(self.targets()[0], "abc")
        self.assertTrue(self.lower_plan())

    def test_touch_does_not_rerun(self):
        self.pass_all()
        (self.tmp / "tests/test_rules.py").touch()
        self.assertFalse(self.lower_plan())

    def test_command_change_reruns(self):
        self.pass_all()
        self.config(lower_commands=[UNIT + " "])
        self.assertTrue(self.lower_plan())

    def test_change_during_the_run_is_not_a_pass(self):
        self.config(lower_commands=[UNIT + "; echo 'y = 1' >> src/app.py"])
        code, out = self.run_e2e()
        self.assertEqual(code, 1, out)
        self.assertIn("要再実行", self.check()[1])

    def test_all_runs_the_unit_tests_and_release_check_needs_it(self):
        self.pass_all()
        code, out = self.run_e2e("--all")
        self.assertEqual(code, 0, out)
        self.assertIn("全部を流す（--all）", out)
        code, out = self.check("--release")
        self.assertEqual(code, 0, out)

    def test_flaky_unit_test_is_reported(self):
        self.rules("import os\n        p = '/tmp/x' + str(os.getppid()) if False else 'e2e/results/flag'\n"
                   "        first = not os.path.exists(p)\n        open(p, 'w').close()\n        self.assertFalse(first)")
        self.assertEqual(self.run_e2e()[0], 1)
        self.pass_all()
        self.assertIn("不安定なテスト", self.check()[1])

    def test_isolated_copy_is_used(self):
        self.config(lower_commands=[UNIT], isolated={"env": []})
        self.rules("import os\n        self.assertNotEqual(os.getcwd(), %r)" % str(self.tmp.resolve()))
        self.pass_all()
        record = json.loads((self.tmp / "e2e/results/e2e_run.json").read_text(encoding="utf-8"))
        self.assertTrue(record["lower"]["isolated"])

    def test_bad_type_is_an_error(self):
        self.config(lower_commands="pytest")
        code, out = self.run_e2e()
        self.assertEqual(code, 2)
        self.assertIn("lower_commands", out)


class TraceMapTest(StageProject):
    def trace(self):
        return run_script("trace_map_checker.py", ["docs/detail_design.md", "docs/trace_map.md", "--src", "src", "--tests", "e2e"], cwd=self.tmp)

    def test_unit_row_outside_the_source_dirs(self):
        code, out = self.trace()
        self.assertEqual(code, 0, out)

    def test_renamed_unit_test_is_an_error(self):
        write(self.tmp, "docs/trace_map.md", MAP + ROW.replace("test_small", "test_gone"))
        code, out = self.trace()
        self.assertEqual(code, 1)
        self.assertIn("テストに存在しない修飾名", out)

    def test_e2e_scenario_cannot_point_outside(self):
        self.stage("E2E")
        self.assertEqual(self.trace()[0], 1)

    def test_missing_stage_row_is_named(self):
        row = "| `DS-TS-A-RULES` | a の組み合わせ | {stage} | 毎回 |\n"
        self.assertIn(row, STAGED)
        write(self.tmp, "docs/detail_design.md", STAGED.replace(row, ""))   # 8-2 の行だけが抜け、対応の章には残る
        code, out = self.trace()
        self.assertEqual(code, 1, out)
        self.assertIn("設計書 8-2 の表に DS-TS-A-RULES の「確かめる段階」がありません", out)
        self.assertIn("テストのファイルは移さない", out)


del Project, StageProject

REQ = """
| RQ-ID | 内容 |
|---|---|
| `RQ-TS-ORDER` | 注文 |
"""
LINK = """
### 8-2. テストのシナリオ

| DS-ID | 目的 | 確かめる段階 | 流す時点 |
|---|---|---|---|
{rows}

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
{links}
"""
E2E_ROW, UNIT_ROW = "| `DS-TS-ORDER-FLOW` | a | E2E | 毎回 |", "| `DS-TS-ORDER-RULES` | b | 単体 | 毎回 |"
E2E_LINK, UNIT_LINK = "| `DS-TS-ORDER-FLOW` | `RQ-TS-ORDER` |", "| `DS-TS-ORDER-RULES` | `RQ-TS-ORDER` |"


class LinkCheckerTest(TempDirMixin, unittest.TestCase):
    def link(self, rows, links, base=None, req=REQ):
        args = [str(write(self.tmp, "req.md", req)), str(write(self.tmp, "design.md", LINK.format(rows=rows, links=links)))]
        if base:
            args += ["--base", str(write(self.tmp, "docs/requirements.md", REQ))]
            write(self.tmp, "docs/detail_design.md", LINK.format(rows=base[0], links=base[1]))
        return run_script("rq_ds_link_checker.py", args)

    def test_e2e_and_unit_pass(self):
        code, out = self.link(E2E_ROW + "\n" + UNIT_ROW, E2E_LINK + "\n" + UNIT_LINK)
        self.assertEqual(code, 0, out)

    def test_only_unit_fails(self):
        code, out = self.link(UNIT_ROW, UNIT_LINK)
        self.assertEqual(code, 1)
        self.assertIn("E2E の無いシナリオ", out)

    def test_unknown_stage_and_late_unit_fail(self):
        code, out = self.link(E2E_ROW + "\n" + UNIT_ROW.replace("単体", "手動"), E2E_LINK + "\n" + UNIT_LINK)
        self.assertEqual(code, 1)
        self.assertIn("値「手動」", out)
        code, out = self.link(E2E_ROW + "\n" + UNIT_ROW.replace("毎回", "公開前"), E2E_LINK + "\n" + UNIT_LINK)
        self.assertEqual(code, 1)
        self.assertIn("「毎回」にしてください", out)

    def test_change_may_add_a_unit_test_to_a_scenario_with_e2e(self):
        code, out = self.link(UNIT_ROW.replace("| `", "| [追加] `", 1), UNIT_LINK.replace("| `", "| [追加] `", 1), (E2E_ROW, E2E_LINK))
        self.assertEqual(code, 0, out)

    def test_change_must_not_remove_the_last_e2e(self):
        both = (E2E_ROW + "\n" + UNIT_ROW, E2E_LINK + "\n" + UNIT_LINK)
        code, out = self.link(E2E_ROW.replace("| `", "| [削除] `", 1), E2E_LINK.replace("| `", "| [削除] `", 1) + "\n"
                              + UNIT_LINK.replace("| `", "| [追加] `", 1), both)
        self.assertEqual(code, 1)
        self.assertIn("E2E の無いシナリオ", out)


if __name__ == "__main__":
    unittest.main()
