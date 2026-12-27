"""e2e_run.py・e2e_state.py と、記録のある結果の受け入れ判定の単体テスト（trace-map-rules.md「受け入れ判定」「E2E の流し直し」から書く）"""

import json
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

from helpers import REPO, SCRIPTS, TempDirMixin, run_script, write

REQ = """
## 3. 機能要件

| RQ-ID | 機能名 | 対応業務課題ID |
|---|---|---|
| `RQ-FT-A` | a | `RQ-BK-X` |
| `RQ-FT-B` | b | `RQ-BK-X` |
| `RQ-FT-C` | c | `RQ-BK-X` |

## 7. テスト用利用シナリオ

| RQ-ID | テスト目的 | 検証する要件ID |
|---|---|---|
| `RQ-TS-A` | a | `RQ-FT-A` |
| `RQ-TS-B` | b | `RQ-FT-B` |
| `RQ-TS-C` | c | `RQ-FT-C` |
"""
DESIGN = """
### 8-2. E2E テストのシナリオ

| DS-ID | 目的 | 流す時点 |
|---|---|---|
| `DS-TS-A` | a | 毎回 |
| `DS-TS-B` | b | 毎回 |
| `DS-TS-C` | c | {when} |

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
| `DS-TS-A` | `RQ-TS-A` |
| `DS-TS-B` | `RQ-TS-B` |
| `DS-TS-C` | `RQ-TS-C` |
"""
MAP = """
| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-TS-A` | `e2e/test_a.py` | |
| `DS-TS-B` | `e2e/test_b.py` | |
| `DS-TS-C` | `e2e/test_c.py` | |
"""
CASE = "import unittest\n{head}\nclass T(unittest.TestCase):\n    def test_{n}(self):\n        {body}\n"
COMMAND = f"{sys.executable} {SCRIPTS / 'unittest_junit.py'}"
STREAM = COMMAND + " -s e2e -t . --xml-dir {xml_dir} --files {files}"
EACH = COMMAND + " -s e2e -t . -p {stem}.py -o {xml}"
BATCH = COMMAND + " -s e2e -t . -o {xml}"


class Project(TempDirMixin, unittest.TestCase):
    command = STREAM

    def setUp(self):
        super().setUp()
        write(self.tmp, "docs/requirements.md", REQ)
        self.design("毎回")
        write(self.tmp, "docs/trace_map.md", MAP)
        write(self.tmp, "src/app.py", "x = 1\n")
        write(self.tmp, "e2e/__init__.py", "")
        for n in "abc":
            self.case(n)
        write(self.tmp, ".gitignore", "e2e/results/\n__pycache__/\nstaging/\n")
        write(self.tmp, "scripts/isdd/targets.json", '{"src": ["src"], "e2e_dir": "e2e"}')
        self.config()
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.tmp, check=True, capture_output=True)

    def design(self, when):
        write(self.tmp, "docs/detail_design.md", DESIGN.replace("{when}", when))

    def config(self, **more):
        write(self.tmp, "scripts/isdd/e2e_run.json", json.dumps({"command": self.command, **more}))

    def case(self, n, body="pass", head=""):
        return write(self.tmp, f"e2e/test_{n}.py", CASE.format(n=n, body=body, head=head))

    def inputs(self, *items):
        write(self.tmp, "scripts/isdd/e2e_inputs.json", json.dumps(
            {"inputs": [{"path": p, "tests": t, "reason": "r"} for p, t in items]}))

    def run_e2e(self, *args):
        return run_script("e2e_run.py", list(args), cwd=self.tmp)

    def check(self, *args):
        return run_script("acceptance_checker.py", ["docs/requirements.md", "docs/detail_design.md", "docs/trace_map.md", "--junit",
                                                    "e2e/results/*.xml", "--tests", "e2e", "--src", "src", "--strict", *args], cwd=self.tmp)

    def pass_all(self):
        code, out = self.run_e2e()
        self.assertEqual(code, 0, out)
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def targets(self, *args):
        """流し直しの対象のテストファイル"""
        code, out = self.run_e2e("--plan", *args)
        self.assertEqual(code, 0, out)
        return "".join(l.strip()[len("- e2e/test_"):][0] for l in out.splitlines() if l.strip().startswith("- e2e/test_")), out

    def assert_stale(self, names):
        again, out = self.targets()
        self.assertEqual(again, names, out)
        code, checked = self.check()
        self.assertEqual(code, 1 if names else 0, checked)
        for n in "abc":
            self.assertIn(f"DS-TS-{n.upper()}: " + ("要再実行" if n in names else "合格"), checked)
        return checked


class StaleTest(Project):
    def test_one_test_file_change_reruns_only_that_file(self):
        self.pass_all()
        self.case("a", "self.assertTrue(1)")
        out = self.assert_stale("a")
        self.assertIn("e2e/test_a.py（1 ファイル）", out)

    def test_declared_helper_reruns_declared_tests_and_shows_spared(self):
        write(self.tmp, "src/editor/mail_probe.py", "y = 1\n")
        self.inputs(("src/editor/mail_probe.py", ["e2e/test_b.py"]))
        self.pass_all()
        write(self.tmp, "src/editor/mail_probe.py", "y = 2\n")
        out = self.assert_stale("b")
        self.assertIn("流し直しから外したテストファイル: 2 件", out)
        self.assertIn("src/editor/mail_probe.py が変わったが、2 件は使わないと宣言されている", out)

    def test_file_targets_rerun_declared_tests_or_all(self):
        write(self.tmp, "scripts/isdd/targets.json", '{"src": ["src"], "files": ["rules/*.rule"], "e2e_dir": "e2e"}')
        write(self.tmp, "rules/fee.rule", "a\n")
        write(self.tmp, "rules/tax.rule", "a\n")
        self.inputs(("rules/fee.rule", ["e2e/test_b.py"]))
        self.pass_all()
        write(self.tmp, "rules/fee.rule", "b\n")
        self.assert_stale("b")
        self.pass_all()
        write(self.tmp, "rules/tax.rule", "b\n")
        self.assert_stale("abc")

    # --- ソースとテストの外のファイル ---

    OUTSIDE = ("config/price.json", "config/app.yaml", ".env.example", "settings.ini", "data/tax.csv", "db/schema.sql", "templates/a.html",
               "assets/logo.png", "data/prices.xlsx", "data/words.txt")
    UNWATCHED = ("docs/note.md", "docs/screen.png", "README.md", "guide/manual.pdf", "guide/spec.docx", "LICENSE", "LICENSE-MIT", ".gitattributes",
                 ".editorconfig", ".vscode/settings.json", ".github/workflows/ci.yml", ".gitlab-ci.yml", ".agents/skills/a/run.sh", ".mcp.json")

    def outside(self, *paths, body="a\n"):
        for p in paths:
            write(self.tmp, p, body)
        self.git("add", "-A")

    def test_tracked_file_outside_source_reruns_all(self):
        self.outside(*self.OUTSIDE)
        self.pass_all()
        for path in self.OUTSIDE:
            with self.subTest(path):
                write(self.tmp, path, "b\n")
                self.assertIn(f"{path}（3 ファイル）", self.assert_stale("abc"))
                write(self.tmp, path, "a\n")
                self.assert_stale("")
        (self.tmp / "config/price.json").unlink()
        self.assert_stale("abc")

    def test_documents_and_tool_settings_outside_source_do_not_matter(self):
        self.outside(*self.UNWATCHED)
        self.pass_all()
        self.outside(*self.UNWATCHED, body="b\n")
        self.assert_stale("")
        write(self.tmp, "src/help.md", "a\n")   # ソースの中の文書は、今までどおり見る
        self.assert_stale("abc")

    def test_untracked_file_does_not_matter_until_it_is_added(self):
        write(self.tmp, "data/app.db", "a\n")
        self.pass_all()
        write(self.tmp, "data/app.db", "b\n")      # テストが書き出したもの
        write(self.tmp, "config/new.json", "a\n")
        self.assert_stale("")
        self.git("add", "config/new.json")
        self.assertNotIn("data/app.db", self.assert_stale("abc"))
        self.pass_all()
        write(self.tmp, "config/late.json", "a\n")
        self.case("a", "self.assertTrue(1)")
        self.case("b", "self.assertTrue(1)")
        self.case("c", "self.assertTrue(1)")
        self.pass_all()
        self.git("add", "config/late.json")        # 流したときと同じ中身なら、git に足しても流し直さない
        self.assert_stale("")

    def test_file_written_by_tests_does_not_loop(self):
        self.case("a", "open('out.log', 'a').write('x')")
        self.pass_all()
        self.assert_stale("")

    def test_file_declared_as_unused_is_spared_with_its_reason(self):
        self.outside("drafts/memo.txt", "drafts/logo.png")
        self.inputs(("drafts/**", []))
        self.pass_all()
        self.outside("drafts/memo.txt", "drafts/logo.png", "drafts/more.png", body="b\n")
        out = self.assert_stale("")
        self.assertIn("drafts/memo.txt が変わったが、3 件は使わないと宣言されている（理由: r）", out)
        write(self.tmp, "src/app.py", "x = 1  # drafts/memo.txt\nmemo = 2\n")
        self.pass_all()                             # 説明と、同じ綴りの変数は、参照に数えない
        self.outside("drafts/memo.txt", body="c\n")
        self.assert_stale("")
        write(self.tmp, "src/app.py", "x = open('drafts/memo.txt')\n")
        self.pass_all()
        self.outside("drafts/memo.txt", body="d\n")
        self.assertIn("製品のコード src/app.py に出てくる", self.assert_stale("abc"))

    def test_narrowing_declaration_for_settings_is_not_used(self):
        self.outside("config/price.json", "db/schema.sql", "tools/probe.py", body="x = 1\n")
        self.inputs(("config/price.json", ["e2e/test_b.py"]), ("db/schema.sql", ["e2e/test_b.py"]), ("tools/probe.py", ["e2e/test_b.py"]))
        self.pass_all()
        for path in ("config/price.json", "db/schema.sql"):
            self.outside(path, body="x = 2\n")
            self.assertIn(f"{path} は製品の設定やデータなので", self.assert_stale("abc"))
            self.assertIn("絞る宣言を使わずに", self.targets()[1])
            self.pass_all()
        self.outside("tools/probe.py", body="x = 2\n")   # 開発用の道具とテスト用のコードは、今までどおり絞れる
        self.assert_stale("b")

    def test_old_record_without_outside_files_reruns_once(self):
        self.outside("config/price.json")
        self.pass_all()
        record = self.tmp / "e2e/results/e2e_run.json"
        data = json.loads(record.read_text(encoding="utf-8"))
        for prints in data["snapshots"].values():
            prints.pop("config/price.json")
        record.write_text(json.dumps(data), encoding="utf-8")
        self.assert_stale("abc")
        self.pass_all()
        self.assert_stale("")

    def test_results_without_record_compare_time_with_outside_files(self):
        self.outside("config/price.json", "drafts/a.png")
        self.inputs(("drafts/**", []))
        subprocess.run([sys.executable, str(SCRIPTS / "unittest_junit.py"), "-s", "e2e", "-t", ".", "-o", "e2e/results/all.xml"], cwd=self.tmp,
                       capture_output=True)
        self.assertEqual(self.check()[0], 0, self.check()[1])
        later = time.time() + 100
        os.utime(self.tmp / "drafts/a.png", (later, later))
        self.assertEqual(self.check()[0], 0, self.check()[1])
        os.utime(self.tmp / "config/price.json", (later, later))
        self.assertIn("要再実行", self.check()[1])

    def test_undeclared_helper_and_product_and_build_file_rerun_all(self):
        write(self.tmp, "e2e/support.py", "y = 1\n")
        write(self.tmp, "package.json", "{}")
        for path in ("e2e/support.py", "src/app.py", "package.json"):
            with self.subTest(path):
                self.pass_all()
                write(self.tmp, path, '{"changed": "%s"}\n' % path)
                self.assert_stale("abc")
                self.run_e2e()

    def test_new_mtime_alone_is_not_stale(self):
        self.pass_all()
        for p in self.tmp.rglob("*.py"):
            os.utime(p, (time.time() + 100, time.time() + 100))
        self.assert_stale("")

    def test_rerun_only_stale_files_passes_as_a_whole(self):
        self.pass_all()
        self.case("a", "self.assertTrue(1)")
        code, out = self.run_e2e()
        self.assertEqual(code, 0, out)
        self.assertIn("[1/1] e2e/test_a.py: 合格", out)
        self.assert_stale("")

    def test_ignored_file_does_not_matter_but_new_deleted_renamed_and_older_content_do(self):
        self.pass_all()
        write(self.tmp, "src/staging/material.py", "z = 1\n")
        self.assert_stale("")
        new = write(self.tmp, "src/new.py", "z = 1\n")
        self.assert_stale("abc")
        new.unlink()
        self.assert_stale("")
        app = self.tmp / "src/app.py"
        app.rename(self.tmp / "src/app2.py")
        self.assertIn("src/app.py（3 ファイル）", self.assert_stale("abc"))
        (self.tmp / "src/app2.py").rename(app)
        write(self.tmp, "src/app.py", "x = 2\n")
        os.utime(app, (1000, 1000))
        self.assert_stale("abc")

    def test_missing_declaration_is_found_by_name(self):
        write(self.tmp, "e2e/mail_helper.py", "y = 1\n")
        self.case("a", head="from e2e import mail_helper")
        self.inputs(("e2e/mail_helper.py", ["e2e/test_b.py"]))
        self.pass_all()
        write(self.tmp, "e2e/mail_helper.py", "y = 2\n")
        self.assertIn("e2e/mail_helper.py を使うテストの宣言が足りない: e2e/test_a.py", self.assert_stale("ab"))

    def test_helper_used_through_another_declared_helper(self):
        write(self.tmp, "e2e/low_helper.py", "y = 1\n")
        write(self.tmp, "e2e/high_helper.py", "from e2e import low_helper\n")
        self.inputs(("e2e/low_helper.py", []), ("e2e/high_helper.py", ["e2e/test_c.py"]))
        self.pass_all()
        write(self.tmp, "e2e/low_helper.py", "y = 2\n")
        self.assert_stale("c")

    def test_declared_file_named_in_product_or_undeclared_helper_reruns_all(self):
        write(self.tmp, "src/pricing.py", "y = 1\n")
        write(self.tmp, "src/app.py", "import pricing\n")
        self.inputs(("src/pricing.py", ["e2e/test_b.py"]))
        self.pass_all()
        write(self.tmp, "src/pricing.py", "y = 2\n")
        self.assertIn("製品のコード src/app.py に出てくる", self.assert_stale("abc"))

    def test_names_in_comments_are_not_references(self):
        write(self.tmp, "e2e/mail_helper.py", "y = 1\n")
        write(self.tmp, "src/app.py", '"""mail_helper が読む"""\nx = 1  # mail_helper\n')
        write(self.tmp, "src/ui.cs", 'var u = "http://a"; // mail_helper\n/* mail_helper */ class Ui {}\n')
        self.inputs(("e2e/mail_helper.py", ["e2e/test_b.py"]))
        self.pass_all()
        write(self.tmp, "e2e/mail_helper.py", "y = 2\n")
        self.assert_stale("b")
        write(self.tmp, "src/ui.cs", 'var u = "mail_helper // x";\n')
        self.run_e2e()
        write(self.tmp, "e2e/mail_helper.py", "y = 3\n")
        self.assert_stale("abc")

    def test_plain_word_in_another_language_is_not_a_reference_but_type_name_is(self):
        write(self.tmp, "src/tools/mail.py", "y = 1\n")
        write(self.tmp, "src/tools/MailProbe.cs", "class MailProbe {}\n")
        write(self.tmp, "src/page.ts", "const mail = 1;\n")
        self.case("c", head="RUN = 'MailProbe.Run'")
        self.inputs(("src/tools/mail.py", ["e2e/test_a.py"]), ("src/tools/MailProbe.cs", ["e2e/test_b.py"]))
        self.pass_all()
        write(self.tmp, "src/tools/mail.py", "y = 2\n")
        self.assert_stale("a")
        self.run_e2e()
        write(self.tmp, "src/tools/MailProbe.cs", "class MailProbe { }\n")
        self.assert_stale("bc")
        write(self.tmp, "src/page.ts", "run('python src/tools/mail.py');\n")
        self.run_e2e()
        write(self.tmp, "src/tools/mail.py", "y = 3\n")
        self.assert_stale("abc")

    def test_bad_declarations_are_errors(self):
        self.inputs(("e2e/nothing.py", ["e2e/test_b.py"]), ("src/app.py", ["e2e/test_zzz.py"]))
        code, out = self.run_e2e()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("e2e/nothing.py に当たるファイルが無い", out)
        self.assertIn("e2e/test_zzz.py に当たるテストファイルが無い", out)

    def test_overwritten_result_is_not_trusted(self):
        self.pass_all()
        xml = next((self.tmp / "e2e/results").glob("run-*.xml"))
        xml.write_text(xml.read_text().replace("test_a", "test_other"))
        code, out = self.check()
        self.assertIn("DS-TS-A: 未実行", out)

    def test_push_check_uses_the_listed_files_for_fingerprints(self):
        """git のフックが一時フォルダで検査しても、作業フォルダと同じ判定になる"""
        write(self.tmp, "docs/trace_map.md", MAP + "| `DS-MD-APP` | `src/app.py` | |\n")
        code, out = run_script("isdd_setup.py", ["--src", "src"], cwd=self.tmp, scripts_dir=REPO / "skills" / "isdd-setup" / "scripts")
        self.assertEqual(code, 0, out)
        self.pass_all()
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x", "--no-verify")
        write(self.tmp, "src/app.py", "x = 5\n")   # コミットに入らない変更。一時フォルダで検査させる
        proc = subprocess.run([sys.executable, "scripts/isdd/git_check.py", "commit"], cwd=self.tmp, capture_output=True, text=True)
        self.assertIn("コミットに入る中身を取り出して検査します", proc.stdout)
        self.assertEqual(proc.stdout.count(": 合格（"), 3, proc.stdout + proc.stderr)

    def commit_check(self):
        proc = subprocess.run([sys.executable, "scripts/isdd/git_check.py", "commit"], cwd=self.tmp, capture_output=True, text=True)
        self.assertIn("コミットに入る中身を取り出して検査します", proc.stdout)
        return proc.stdout + proc.stderr

    def test_commit_check_agrees_on_files_outside_source(self):
        """取り出していない画像なども、コミットに入る中身で比べる"""
        write(self.tmp, "docs/trace_map.md", MAP + "| `DS-MD-APP` | `src/app.py` | |\n")
        code, out = run_script("isdd_setup.py", ["--src", "src"], cwd=self.tmp, scripts_dir=REPO / "skills" / "isdd-setup" / "scripts")
        self.assertEqual(code, 0, out)
        for path in ("assets/画像 1.png", "assets/b.bin", "config/price.json", "assets/crlf.dat"):
            write(self.tmp, path, "a\n")
        write(self.tmp, ".gitattributes", "*.dat text eol=crlf\n")
        (self.tmp / "assets/crlf.dat").write_bytes(b"a\r\n")
        (self.tmp / "assets/link.png").symlink_to("b.bin")
        (self.tmp / "e2e/watched").symlink_to("../assets")   # テストのフォルダの中に、外の素材へのリンクを置く
        inner = self.tmp / "parts"
        write(self.tmp, "parts/a.bin", "a\n")
        who = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        for args in (("init", "-q"), ("add", "-A"), (*who, "commit", "-qm", "x")):
            subprocess.run(["git", *args], cwd=inner, check=True, capture_output=True)
        self.git("add", "-A")
        self.pass_all()
        self.git(*who, "commit", "-qm", "x", "--no-verify")
        write(self.tmp, "src/app.py", "x = 5\n")   # コミットに入らない変更
        self.assertEqual(self.commit_check().count(": 合格（"), 3, self.commit_check())
        # 作業フォルダだけで変えた画像では止めず、コミットに入る画像の変更は見つける
        write(self.tmp, "assets/b.bin", "b\n")
        (self.tmp / "assets/crlf.dat").write_bytes(b"b\r\n")
        out = self.commit_check()
        self.assertNotIn("assets/crlf.dat", out)
        self.assertNotIn("assets/b.bin", out)
        self.assertNotIn("assets/link.png", out)
        self.assertNotIn("e2e/watched", out)
        for path in ("assets/画像 1.png", "assets/crlf.dat"):
            write(self.tmp, path, "c\n")
            self.git("add", path)
            write(self.tmp, path, "a\n")
            out = self.commit_check()
            self.assertIn(f"{path}（3 ファイル）", out)
            self.assertIn("e2e/watched（3 ファイル）", out)
            self.git("reset", "-q", "HEAD", "--", path)

    def test_commit_check_without_record_keeps_file_times(self):
        write(self.tmp, "docs/trace_map.md", MAP + "| `DS-MD-APP` | `src/app.py` | |\n")
        run_script("isdd_setup.py", ["--src", "src"], cwd=self.tmp, scripts_dir=REPO / "skills" / "isdd-setup" / "scripts")
        write(self.tmp, "assets/a.png", "a\n")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x", "--no-verify")
        for p in self.tmp.rglob("*"):
            if ".git" not in p.parts and p.is_file():
                os.utime(p, (time.time() - 100, time.time() - 100))
        subprocess.run(BATCH.replace("{xml}", "e2e/results/e2e.xml"), shell=True, cwd=self.tmp, capture_output=True, check=True)
        time.sleep(3)
        write(self.tmp, "docs/requirements.md", REQ + "\n")
        self.assertEqual(self.commit_check().count(": 合格（"), 3, self.commit_check())

    def test_results_without_record_use_mtime(self):
        subprocess.run(BATCH.replace("{xml}", "e2e/results/e2e.xml"), shell=True, cwd=self.tmp, capture_output=True, check=True)
        self.assertEqual(self.check()[0], 0)
        later = time.time() + 100
        os.utime(self.tmp / "src/app.py", (later, later))
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(out.count(": 要再実行（"), 3, out)
        os.utime(self.tmp / "src/app.py", (1000, 1000))
        write(self.tmp, "package.json", "{}")
        os.utime(self.tmp / "package.json", (later, later))
        self.assertEqual(self.check()[0], 1)

    def test_old_plain_result_does_not_override_record(self):
        self.case("a", "self.fail('old')")
        subprocess.run(BATCH.replace("{xml}", "e2e/results/e2e.xml"), shell=True, cwd=self.tmp, capture_output=True)
        self.case("a")
        self.pass_all()


class RunTest(Project):
    def test_only_failed_file_reruns_and_same_content_retry_is_unstable(self):
        self.case("b", "import os; self.assertTrue(os.path.exists('../flag') or os.path.exists('flag.tmp'))")
        write(self.tmp, ".gitignore", "e2e/results/\n__pycache__/\nflag.tmp\n")
        code, out = self.run_e2e()
        self.assertEqual(code, 1, out)
        self.assertIn("DS-TS-B: 不合格", self.check()[1])
        self.assertEqual(self.targets()[0], "b")
        write(self.tmp, "flag.tmp", "")
        self.assertEqual(self.run_e2e()[0], 0)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("不安定なテスト", out)
        self.assertIn("e2e.test_b.T.test_b 1 回", out)
        self.case("b")
        self.run_e2e()
        self.assertNotIn("不安定", self.check()[1])

    def test_named_files_zero_match_and_empty_command_are_errors(self):
        self.pass_all()
        self.assertEqual(self.run_e2e("e2e/test_zzz.py")[0], 2)
        code, out = self.run_e2e("e2e/test_a.py")
        self.assertIn("[1/1] e2e/test_a.py", out)
        self.assertIn("流すテストはありません", self.run_e2e()[1])
        self.assertEqual(self.targets("--all")[0], "abc")
        self.config(command="")
        self.assertEqual(self.run_e2e()[0], 2)

    def test_command_without_result_is_an_error(self):
        self.config(command="true {file}")
        code, out = self.run_e2e()
        self.assertEqual(code, 2)
        self.assertIn("結果の XML ができていません", out)

    def test_change_during_run_is_not_used(self):
        self.case("b", "open('src/app.py', 'a').write('# x\\n')")
        code, out = self.run_e2e()
        self.assertEqual(code, 1, out)
        self.assertIn("流している間にコードが変わった", out)
        self.assertIn("DS-TS-B: 要再実行", self.check()[1])

    def test_release_group(self):
        self.design("公開前")
        code, out = self.run_e2e()
        self.assertEqual(code, 0, out)
        self.assertIn("「公開前」のテスト 1 ファイルは流さない", out)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("| `RQ-FT-C` | `RQ-TS-C` | `DS-TS-C` | `e2e/test_c.py` | 公開前に確認 |", out)
        self.assertIn("公開前に確認: 1 件", out)
        self.assertEqual(self.run_e2e("e2e/test_c.py")[0], 2)
        self.assertEqual(self.check("--release")[0], 1)
        self.case("c", "self.fail()")
        self.assertEqual(self.run_e2e("--release")[0], 1)
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.check("--release")[0], 1)
        self.case("c")
        self.assertEqual(self.run_e2e("--release")[0], 0)
        code, out = self.check("--release")
        self.assertIn("全部を流し直した結果が要る", out)
        self.assertEqual(self.run_e2e("--all")[0], 0)
        code, out = self.check("--release")
        self.assertEqual(code, 0, out)

    def test_isolated_copy(self):
        write(self.tmp, ".env", "KEY=real\n")
        write(self.tmp, ".gitignore", "e2e/results/\n__pycache__/\n.env\n")
        self.case("a", "import os; self.assertFalse(os.path.exists('.env')); self.assertEqual(os.environ['M'], 'mock'); "
                       "os.makedirs('e2e/results/logs', exist_ok=True); open('e2e/results/logs/a.log', 'w').close()")
        self.config(isolated={"carry": [], "env": ["M=mock"]})
        self.pass_all()
        self.assertTrue((self.tmp / "e2e/results/logs/a.log").exists())
        self.assertTrue((self.tmp / "e2e/results/isolated_run.json").exists())
        self.assertFalse((self.tmp / "e2e/results/.run").exists())
        write(self.tmp, "src/app.py", "x = 3\n")
        self.assert_stale("abc")

    def interrupt(self, sig, **config):
        self.config(**config)
        self.case("b", "import time; time.sleep(60)",
                  head="def tearDownModule():\n    import os; open(os.environ['MARK'], 'w').close()\n")
        mark = self.tmp / "cleaned"
        if config.get("isolated") is not None:
            config["isolated"]["env"] = [f"MARK={mark}"]
            self.config(**config)
        write(self.tmp, ".gitignore", "e2e/results/\n__pycache__/\ncleaned\n")
        proc = subprocess.Popen([sys.executable, str(SCRIPTS / "e2e_run.py")], cwd=self.tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, env=dict(os.environ, MARK=str(mark)))
        for line in proc.stdout:
            if "e2e/test_a.py: 合格" in line:
                break
        time.sleep(0.7)
        code, out = self.run_e2e()
        self.assertIn("実行中", out)
        self.assertEqual(code, 2)
        proc.send_signal(sig)
        rest = proc.stdout.read()
        proc.stdout.close()
        self.assertEqual(proc.wait(20), 128 + sig, rest)
        self.assertEqual(self.targets()[0], "bc")
        self.case("b")
        code, out = self.run_e2e()
        self.assertEqual(code, 0, out)
        self.assertNotIn("test_a.py", out)
        self.assertEqual(self.check()[0], 0)

    @unittest.skipIf(os.name != "posix", "POSIX の信号")
    def test_interrupt_keeps_finished_files(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            for isolated in (None, {"carry": []}):
                with self.subTest(sig=sig, isolated=isolated):
                    self.tearDown()
                    self.setUp()
                    self.interrupt(sig, isolated=isolated)

    def test_all_resumes_after_interrupt_and_finishes(self):
        self.pass_all()
        record = self.tmp / "e2e/results/e2e_run.json"
        data = json.loads(record.read_text())
        data["full"] = {"started": 1, "done": ["e2e/test_a.py"], "finished": False}
        record.write_text(json.dumps(data))
        self.assertEqual(self.targets("--all")[0], "bc")
        self.assertEqual(self.run_e2e("--all")[0], 0)
        self.assertEqual(self.targets("--all")[0], "abc")


class EachTest(RunTest):
    command = EACH

    def test_exit_code_without_failure_is_not_a_pass(self):
        self.config(command=EACH + " ; exit 3")
        code, out = self.run_e2e()
        self.assertEqual(code, 1)
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("DS-TS-A: 不合格", out)


class BatchTest(StaleTest):
    command = BATCH

    def test_rerun_only_stale_files_passes_as_a_whole(self):
        self.pass_all()
        self.case("a", "self.assertTrue(1)")
        self.assertEqual(self.run_e2e()[0], 0)
        self.assert_stale("")


class CrashTest(Project):
    def test_process_death_blames_the_running_file_and_continues(self):
        self.case("b", "import os; os._exit(9)")
        code, out = self.run_e2e()
        self.assertEqual(code, 1, out)
        code, out = self.check()
        self.assertIn("DS-TS-A: 合格", out)
        self.assertIn("DS-TS-B: 不合格", out)
        self.assertIn("DS-TS-C: 合格", out)
        self.case("b")
        self.assertEqual(self.run_e2e()[0], 0)
        self.assertEqual(self.check()[0], 0)


class FalsePassTest(Project):
    """合格ではないのに「合格」になっていた 6 件（記録の無い結果で確かめる）"""

    def plain(self, extra=""):
        subprocess.run(BATCH.replace("{xml}", "e2e/results/e2e.xml") + extra, shell=True, cwd=self.tmp, capture_output=True)
        return self.check()

    def test_subtest_failure(self):
        self.case("a", "\n        for i in (1, 2):\n            with self.subTest(i):\n                self.assertEqual(i, 1)")
        self.assertIn("DS-TS-A: 不合格", self.plain()[1])

    def test_class_and_module_setup_and_import_failure(self):
        for head, body in (("def setUpModule():\n    raise OSError('x')\n", "pass"), ("import nothing_here", "pass")):
            self.case("a", body, head)
            self.assertIn("DS-TS-A: 不合格", self.plain()[1])
        write(self.tmp, "e2e/test_a.py", """
            import unittest
            class Ok(unittest.TestCase):
                def test_ok(self): pass
            class Bad(unittest.TestCase):
                @classmethod
                def setUpClass(cls): raise OSError("x")
                def test_bad(self): pass
        """)
        self.assertIn("DS-TS-A: 不合格", self.plain()[1])

    def test_partial_file(self):
        write(self.tmp, "e2e/test_a.py", """
            import unittest
            class T(unittest.TestCase):
                def test_one(self): pass
                def test_two(self): pass
        """)
        self.assertEqual(self.plain()[0], 0)
        xml = self.tmp / "e2e/results/e2e.xml"
        xml.write_text("\n".join(l for l in xml.read_text().splitlines() if "test_two" not in l))
        code, out = self.check()
        self.assertIn("DS-TS-A: 未実行", out)
        self.assertIn("e2e/test_a.py（結果が無い: test_two）", out)

    def test_each_testsuite_has_its_own_time(self):
        old = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 600))
        new = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 60))
        suites = "".join(f'<testsuite timestamp="{t}"><testcase classname="e2e.test_{n}.T" name="test_{n}"/></testsuite>'
                         for n, t in (("a", old), ("b", new), ("c", new)))
        write(self.tmp, "e2e/results/e2e.xml", f"<testsuites>{suites}</testsuites>")
        out = self.check()[1]
        self.assertIn("DS-TS-A: 要再実行", out)
        self.assertIn("DS-TS-B: 合格", out)

    def test_unmapped_failure(self):
        self.case("d", "self.fail()")
        code, out = self.plain()
        self.assertEqual(code, 1)
        self.assertIn("対応表のどの行にも結べない失敗が 1 件ある", out)
        self.assertIn("e2e.test_d.T.test_d", out)

    def test_teardown_failure_after_pass_in_one_xml(self):
        write(self.tmp, "e2e/results/e2e.xml", '<testsuite><testcase classname="e2e.test_a.T" name="test_a"><error/></testcase>'
              '<testcase classname="e2e.test_a.T" name="test_a"/></testsuite>')
        self.assertIn("DS-TS-A: 不合格", self.check()[1])


class ReviewTest(Project):
    """別の作業者の点検で再現した、誤った合格と、終わらない流し直し"""

    def fake(self, *cases, suffix=""):
        """{file} ごとに決めた testcase の XML を書く代役の実行器。cases は (テストファイルの stem, testcase の属性, 失敗か)"""
        write(self.tmp, "fake.py", "import sys\nCASES = " + repr(cases) + """
stem, out = sys.argv[1:3]
rows = ['<testcase %s>%s</testcase>' % (a, '<failure/>' if bad else '') for s, a, bad in CASES if stem in ('all', s)]
open(out, 'w').write('<testsuite>' + ''.join(rows) + '</testsuite>')
sys.exit(any(b for s, a, b in CASES if stem in ('all', s)))
""")
        self.config(command=f"{sys.executable} fake.py {{stem}} {{xml}}{suffix}")

    def map(self, *files):
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n" + "".join(
            f"| `DS-TS-{d}` | `{f}` | |\n" for d, f in zip("ABC", files)))
        for f in (self.tmp / "e2e").glob("test_*.py"):
            f.unlink()
        for f in files:
            write(self.tmp, f.split("::")[0], "x\n")

    def test_report_says_which_results_were_reused(self):
        self.pass_all()
        self.assertIn("\n- E2E: 最後の実行で流した 3 ファイル、それより前の結果を使った 0 ファイル\n", self.check()[1])
        self.case("a", "self.assertTrue(1)")
        self.assertEqual(self.run_e2e()[0], 0)
        line = "\n- E2E: 最後の実行で流した 1 ファイル（e2e/test_a.py）、それより前の結果を使った 2 ファイル\n"
        self.assertIn(line, self.check()[1].split("最終報告に貼る部分")[1])
        self.run_e2e()   # 流すものが無い実行は、最後の実行に数えない
        self.assertIn(line, self.check()[1])

    def test_change_during_one_process_discards_all_later_files(self):
        self.case("a", "open('src/app.py', 'a').write('# x\\n')")
        self.run_e2e()
        out = self.check()[1]
        for n in "ABC":
            self.assertIn(f"DS-TS-{n}: 要再実行", out)

    def test_partial_name_match_does_not_cover_another_file(self):
        self.map("e2e/CancelOrderTests.cs::CancelOrderTests.Cancel", "e2e/OrderTests.cs", "e2e/ZTests.cs")
        cancel, order = 'classname="N.CancelOrderTests" name="Cancel"', 'classname="N.OrderTests" name="Order"'
        self.fake(("CancelOrderTests", cancel, 0), ("OrderTests", cancel, 0), ("OrderTests", order, 0), ("ZTests", 'classname="N.ZTests" name="Z"', 0))
        self.pass_all()
        write(self.tmp, "e2e/CancelOrderTests.cs", "changed\n")
        self.assertIn("DS-TS-A: 要再実行", self.check()[1])

    def test_same_title_in_two_files_keeps_the_failure(self):
        self.map("e2e/a.test.js", "e2e/b.test.js", "e2e/c.test.js")
        self.fake(("a", 'classname="login" name="login"', 1), ("b", 'classname="login" name="login"', 0), ("c", 'classname="x" name="x"', 0))
        self.assertEqual(self.run_e2e()[0], 1)
        self.assertIn("DS-TS-A: 不合格", self.check()[1])
        write(self.tmp, "e2e/results/other.xml", '<testsuite><testcase classname="login" name="login" file="e2e/b.test.js"/></testsuite>')
        self.assertIn("DS-TS-A: 不合格", self.check()[1])

    def test_older_plain_result_does_not_hide_recorded_failure_without_file_names(self):
        self.map("e2e/a_test.go::TestA", "e2e/b_test.go::TestB", "e2e/c_test.go::TestC")
        go = 'classname="example.com/app" name="Test%s"'
        write(self.tmp, "e2e/results/e2e.xml", "<testsuite>" + "".join(f"<testcase {go % n}/>" for n in "ABC") + "</testsuite>")
        self.fake(("a_test", go % "A", 1))
        self.run_e2e("e2e/a_test.go")
        out = self.check()[1]
        self.assertIn("DS-TS-A: 不合格", out)
        self.assertIn("DS-TS-B: 合格", out)

    def test_batch_without_file_names_finishes(self):
        self.map("e2e/a_test.go::TestA", "e2e/b_test.go::TestB", "e2e/c_test.go::TestC")
        self.fake(*(("x", f'classname="example.com/app" name="Test{n}"', 0) for n in "ABC"))
        self.config(command=f"{sys.executable} fake.py all {{xml}}")
        self.pass_all()
        self.assertEqual(self.targets()[0], "")

    def test_symlink_target_content_matters(self):
        write(self.tmp, "shared/conf.py", "x = 1\n")
        os.symlink("../shared/conf.py", str(self.tmp / "src/conf.py"))
        self.pass_all()
        write(self.tmp, "shared/conf.py", "x = 2\n")
        self.assert_stale("abc")

    def test_exit_code_with_skip_is_still_a_failure(self):
        self.case("a", "self.skipTest('x')")
        self.case("b", head="import atexit, os\natexit.register(os._exit, 7)\n")
        self.assertEqual(self.run_e2e()[0], 1)
        self.assertIn("DS-TS-B: 不合格", self.check()[1])

    def test_comment_removal_keeps_code(self):
        sys.path.insert(0, str(SCRIPTS))
        try:
            from e2e_state import without_comments
        finally:
            sys.path.pop(0)
        self.assertIn("import mail", without_comments("\f\nimport mail\n#-----\n", ".py"))
        text = without_comments("const u = s.replace(/\\/*$/, '');\nimport h from './mail';\n/** doc */ let a = b / c; // z\n", ".ts")
        self.assertIn("./mail", text)
        self.assertIn("b / c", text)
        self.assertNotIn("doc", text)
        self.assertNotIn("z", text)

    def test_deselected_test_in_recorded_result_is_not_run(self):
        self.case("a", "pass\n\n    def test_big(self):\n        pass")
        self.pass_all()
        self.config(command=EACH.replace("unittest_junit.py", "unittest_junit.py") + " && sed -i.bak '/test_big/d' {xml}")
        self.run_e2e("e2e/test_a.py")
        self.assertIn("DS-TS-A: 未実行", self.check()[1])

    def test_results_outside_the_copy_are_reported_and_rerun(self):
        code, out = run_script("isdd_setup.py", ["--src", "src", "--external"], cwd=self.tmp, scripts_dir=REPO / "skills" / "isdd-setup" / "scripts")
        self.assertEqual(code, 0, out)
        self.run_e2e()
        self.config(isolated={})
        self.run_e2e("e2e/test_a.py")
        out = self.check()[1]
        self.assertIn("認証情報の無い複製で流していないテストがある: e2e/test_b.py", out)
        self.assertEqual(self.targets()[0], "bc")
        self.assertEqual(self.run_e2e()[0], 0)
        self.assertNotIn("複製で流していない", self.check()[1])

    def test_imported_test_class_belongs_to_its_own_file(self):
        self.case("b", head="from e2e.test_a import T as Base\n")
        self.pass_all()
        self.assertEqual(self.targets()[0], "")

    def test_isolated_with_carried_source_and_submodule_and_tracked_results(self):
        write(self.tmp, ".gitignore", "__pycache__/\n")
        write(self.tmp, "src/vendor/v.py", "x = 1\n")
        write(self.tmp, "src/sub/s.py", "x = 1\n")
        subprocess.run(["git", "init", "-q"], cwd=self.tmp / "src/sub", check=True)
        self.config(isolated={"carry": ["src/vendor"]})
        self.pass_all()
        self.case("a", "self.assertTrue(1)")
        self.assertEqual(self.run_e2e()[0], 0)
        self.assert_stale("")
        write(self.tmp, "src/vendor/v.py", "x = 2\n")
        self.assert_stale("abc")

    def test_all_is_finished_when_the_rest_is_deleted(self):
        self.pass_all()
        record = self.tmp / "e2e/results/e2e_run.json"
        data = json.loads(record.read_text())
        data["full"] = {"started": 1, "done": ["e2e/test_a.py", "e2e/test_b.py", "e2e/test_c.py"], "finished": False}
        record.write_text(json.dumps(data))
        self.assertEqual(self.run_e2e("--all")[0], 0)
        self.assertEqual(self.check("--release")[0], 0)

    def test_broken_first_file_does_not_block_the_rest(self):
        for head, verdict in (("raise ValueError('x')", "不合格"), ("raise unittest.SkipTest('x')", "未実行"), ("import os; os._exit(3)", "不合格")):
            with self.subTest(head):
                self.case("a", head=head)
                self.run_e2e()
                out = self.check()[1]
                self.assertIn(f"DS-TS-A: {verdict}", out)
                self.assertIn("DS-TS-C: 合格", out)
                self.run_e2e()
                write(self.tmp, "src/app.py", f"x = {head!r}\n")

    def test_helper_named_like_a_test_is_not_a_test_file(self):
        write(self.tmp, "e2e/test_utils.py", "def helper():\n    return 1\n")
        self.pass_all()
        write(self.tmp, "e2e/test_utils.py", "def helper():\n    return 2\n")
        self.assert_stale("abc")

    @unittest.skipIf(os.name != "posix", "POSIX の信号")
    def test_stop_waits_for_the_whole_group_and_runs_teardown(self):
        self.config(command=STREAM + "; true")
        write(self.tmp, "e2e/test_a.py", """
            import time, unittest
            class T(unittest.TestCase):
                def test_a(self): open('started', 'w').close(); time.sleep(60)
                def tearDown(self): time.sleep(1); open('down', 'a').write('test ')
                @classmethod
                def tearDownClass(cls): open('down', 'a').write('class')
        """)
        for sig in (signal.SIGTERM, signal.SIGHUP):
            for name in ("started", "down"):
                if (self.tmp / name).exists():
                    (self.tmp / name).unlink()
            proc = subprocess.Popen([sys.executable, str(SCRIPTS / "e2e_run.py")], cwd=self.tmp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            while not (self.tmp / "started").exists():
                time.sleep(0.05)
            proc.send_signal(sig)
            self.assertEqual(proc.wait(20), 128 + sig)
            self.assertEqual((self.tmp / "down").read_text(), "test class")

    def test_wrong_types_in_settings(self):
        for more in ({"isolated": True}, {"release_tests": 5}, {"tests": [1]}):
            self.config(**more)
            code, out = self.run_e2e()
            self.assertEqual(code, 2, out)
            self.assertIn("書き方が違う", out)
        self.config(isolated=False)
        write(self.tmp, "scripts/isdd/e2e_inputs.json", '{"inputs": 5}')
        self.assertEqual(self.run_e2e()[0], 0)
        self.assertIn("inputs は一覧にする", self.check()[1])

    def test_release_column_is_read_exactly_and_files_are_not_mixed(self):
        self.design("毎回（公開前も流す）")
        self.assertEqual(self.targets()[0], "abc")
        self.design("公開前")
        write(self.tmp, "docs/trace_map.md", MAP.replace("e2e/test_b.py", "e2e/test_c.py"))
        code, out = self.run_e2e()
        self.assertEqual(code, 2, out)
        self.assertIn("同じテストファイルにある", out)
        self.assertIn("同じテストファイルにある", self.check()[1])


del Project

if __name__ == "__main__":
    unittest.main()
