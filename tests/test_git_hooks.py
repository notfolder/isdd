"""isdd_setup.py が置く git のフック（pre-commit・pre-merge-commit・commit-msg・pre-push）を、本物の git の操作で確かめる"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import REPO, SCRIPTS, run_script, write

SETUP_DIR = REPO / "skills" / "isdd-setup" / "scripts"
RULES = "scripts/isdd/dependencies.json"
DESIGN = "docs/detail_design.md"
STOPPED = "依存の規則が書き換えられています"
VIOLATION = "依存チェックに違反があります"


def clean_env():
    """利用者の git の設定と、外側のフックの環境変数を持ち込まない"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_EDITOR="true", LC_ALL="C",
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    return env


ENV = clean_env()


class HookRepo(unittest.TestCase):
    """main に規則 1 件（src から requests を禁止）があり、検査に合格するリポジトリ。old は isdd を入れる前のブランチ"""
    SUB = ""
    COMMIT_REF = None

    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp()).resolve()
        cls.template = cls.base / "template"
        cls.template.mkdir()
        cls.top, cls.root = cls.template, cls.template / cls.SUB
        cls.root.mkdir(exist_ok=True)
        self = cls
        self.run_git("init", "-q", "-b", "main")
        write(self.top, "README.md", "x\n")
        self.run_git("add", "-A")
        self.run_git("commit", "-q", "-m", "first")
        self.run_git("branch", "old")
        write(self.root, "src/hello.py", "A = 1\n")
        write(self.root, "docs/requirements.md", "| RQ-BK-ID | 業務課題 |\n|---|---|\n| `RQ-BK-X` | 課題 |\n")
        write(self.root, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-HELLO` | `src/hello.py` | |\n")
        write(self.root, "note.txt", "base\n")
        args = ["--src", "src", "--granularity", "class", "--runtime", "cli", "--no-auth", "--no-external"]
        if cls.COMMIT_REF:
            args += ["--commit-ref", cls.COMMIT_REF]
        code, out = run_script("isdd_setup.py", args, cwd=self.root, scripts_dir=SETUP_DIR)
        assert code == 0, out
        cls.write_rules(self, "requests")
        self.run_git("add", "-A")
        self.run_git("commit", "-q", "--no-verify", "-m", "isdd")
        self.run_git("branch", "feature")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    @classmethod
    def run_git(cls, *args):
        proc = subprocess.run(["git", *args], cwd=str(cls.top), capture_output=True, text=True, env=ENV)
        assert proc.returncode == 0, proc.stdout + proc.stderr

    def setUp(self):
        self.top = Path(tempfile.mkdtemp(dir=str(self.base)))
        shutil.copytree(str(self.template), str(self.top), dirs_exist_ok=True)
        self.root = self.top / self.SUB

    def git(self, *args, data=None, env=None):
        return subprocess.run(["git", *args], cwd=str(self.top), capture_output=True, text=True, env=dict(ENV, **(env or {})), input=data)

    def ok(self, *args, **kw):
        proc = self.git(*args, **kw)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def stopped(self, proc, text=STOPPED):
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(text, proc.stdout + proc.stderr)

    def write_rules(self, *names):
        """名前ごとに規則を 1 件書く（src/<番号> から名前を禁止。先頭は src）"""
        rows = [("src" if i == 0 else "src/p%d" % i, n) for i, n in enumerate(names)]
        write(self.root, RULES, json.dumps({"rules": [{"from": f, "deny": [n]} for f, n in rows]}, indent=1) + "\n")
        write(self.root, DESIGN, "| DS-ID |\n|---|\n| `DS-MD-HELLO` |\n\n## 7. コード設計\n\n| 依存元（ディレクトリ） | 依存してはいけない先 |\n|---|---|\n"
              + "".join("| %s | %s |\n" % r for r in rows))

    def save(self, message="x", *extra):
        self.ok("add", "-A")
        self.ok("commit", "-q", "-m", message, *extra)

    def register(self, change="c1"):
        write(self.root, "docs/active_change", ".history/%s/\n" % change)
        write(self.root, ".history/%s/change_detail_design.md" % change, "| DS-ID |\n|---|\n")

    def official(self, *names, change="c1"):
        """正式な手順で規則を変える（登録をコミットし、規則を変えて登録を消す）"""
        self.register(change)
        self.save("register")
        (self.root / "docs/active_change").unlink()
        self.write_rules(*names)
        self.save("reflect")

    def note(self, text):
        write(self.root, "note.txt", text)
        self.save("note")

    def on_feature(self):
        self.ok("checkout", "-q", "feature")

    def conflict(self):
        """main が規則を正式に変え、note.txt だけが衝突する 2 つのブランチを作り、feature にいる"""
        self.official("requests", "httpx")
        self.note("main\n")
        self.on_feature()
        self.note("feature\n")

    def resolve(self):
        write(self.root, "note.txt", "both\n")
        self.ok("add", "-A")


class RuleGuardTest(HookRepo):
    # 要件 1: 相手の正式な規則の変更を取り込むコミットは通る
    def test_conflicted_merge_takes_official_rules(self):
        self.conflict()
        self.assertNotEqual(self.git("merge", "main").returncode, 0)
        self.resolve()
        self.ok("commit", "--no-edit")

    def test_no_commit_and_squash_and_octopus_merges_pass(self):
        self.official("requests", "httpx")
        self.on_feature()
        write(self.root, "f.txt", "1\n")
        self.save()
        start = self.ok("rev-parse", "HEAD").stdout.strip()
        self.ok("merge", "--no-commit", "main")
        self.ok("commit", "--no-edit")
        self.ok("reset", "-q", "--hard", start)
        self.ok("merge", "--squash", "main")
        self.ok("commit", "-m", "squash")
        self.ok("reset", "-q", "--hard", start)
        self.ok("checkout", "-q", "-b", "other", "feature~1")
        write(self.root, "o.txt", "1\n")
        self.save()
        self.ok("checkout", "-q", "feature")
        self.ok("merge", "main", "other", "--no-edit")

    def test_conflicted_cherry_pick_passes(self):
        self.register()
        self.save()
        (self.root / "docs/active_change").unlink()
        self.write_rules("requests", "httpx")
        self.note("main\n")
        self.on_feature()
        self.note("feature\n")
        self.assertNotEqual(self.git("cherry-pick", "main").returncode, 0)
        self.git("rm", "-q", "--cached", "docs/active_change")
        self.resolve()
        self.ok("commit", "--no-edit")

    def test_merge_of_different_rules_from_both_sides_passes(self):
        self.official("requests", "httpx")
        self.on_feature()
        text = (self.root / RULES).read_text(encoding="utf-8")
        self.register("c2")
        self.save()
        (self.root / "docs/active_change").unlink()
        data = json.loads(text)
        data["rules"].append({"from": "src/other", "deny": ["aiohttp"]})
        write(self.root, RULES, json.dumps(data, indent=1) + "\n")
        self.save()
        self.git("merge", "main")
        self.write_rules("requests", "httpx")
        merged = json.loads((self.root / RULES).read_text(encoding="utf-8"))
        merged["rules"].append({"from": "src/other", "deny": ["aiohttp"]})
        write(self.root, RULES, json.dumps(merged, indent=1) + "\n")
        self.ok("add", "-A")
        self.ok("commit", "--no-edit")

    # どちらの側にも無い書き換えと、相手の規則の変更の取り消しは止まる。案内は「最後のコミットの版に戻す」と言わない
    def test_merge_with_unofficial_rewrite_stops(self):
        self.conflict()
        self.git("merge", "main")
        self.write_rules("nothing")
        self.resolve()
        proc = self.git("commit", "--no-edit")
        self.stopped(proc)
        self.assertIn("規則を最後のコミットの版に戻さない", proc.stdout + proc.stderr)
        self.ok("checkout", "HEAD", "--", RULES, DESIGN)
        self.stopped(self.git("commit", "--no-edit"))

    # 相手が持ってきた変更設計書を、このブランチの登録の代わりにしない
    def test_incoming_change_design_does_not_allow_rewrite(self):
        self.official("requests", "httpx")
        self.note("main\n")
        self.on_feature()
        self.note("feature\n")
        self.git("merge", "main")
        self.write_rules("nothing")
        self.resolve()
        self.stopped(self.git("commit", "--no-edit"))

    # 1-2 の 1: 両側が同じ規則を違う内容に変えたら止め、設計の見直しを案内する。登録すれば通る
    def test_same_rule_changed_on_both_sides_stops_until_registered(self):
        self.official("httpx")
        self.on_feature()
        self.official("aiohttp", change="c2")
        self.git("merge", "main")
        self.write_rules("httpx")
        self.ok("add", "-A")
        proc = self.git("commit", "--no-edit")
        self.stopped(proc)
        self.assertIn("どちらにするかは設計の判断", proc.stdout + proc.stderr)
        self.register("c3")
        self.ok("add", "-A")
        self.ok("commit", "--no-edit")

    # merge --squash をやめたあとに残る文のひな形で、普段のコミットを止めない
    def test_leftover_squash_message_does_not_stop_a_normal_commit(self):
        self.official("requests", "httpx")
        self.on_feature()
        write(self.root, "f.txt", "1\n")
        self.save()
        self.ok("merge", "--squash", "main")
        self.ok("restore", "--staged", "--worktree", ".")
        write(self.root, "f.txt", "2\n")
        self.ok("commit", "-q", "-m", "x", "--", "f.txt")

    # 要件 3: 登録を一度もコミットせず、変更の終わりにまとめてコミットする
    def test_change_design_in_the_same_commit_stands_for_registration(self):
        self.write_rules("requests", "httpx")
        self.ok("add", "-A")
        self.stopped(self.git("commit", "-m", "x"))
        write(self.root, ".history/c1/change_detail_design.md", "| DS-ID |\n|---|\n")
        self.save()
        self.write_rules("requests")
        self.ok("add", "-A")
        self.stopped(self.git("commit", "-m", "前の変更の変更設計書では通らない"))

    # 登録を消したあとの --amend での規則の変更は止まり、登録を書き戻せば通る
    def test_amend_of_rules_needs_registration(self):
        self.official("requests", "httpx")
        self.write_rules("requests", "aiohttp")
        self.ok("add", "-A")
        self.stopped(self.git("commit", "--amend", "--no-edit"))
        write(self.root, "docs/active_change", ".history/c1/\n")
        self.ok("commit", "--amend", "--no-edit")


class ContentTest(HookRepo):
    def violate(self):
        write(self.root, "src/hello.py", "import requests\n")

    # 要件 2: 衝突の無いマージでも、違反と規則の書き換えを検査する
    def test_clean_merge_is_checked(self):
        self.violate()
        self.save("bad", "--no-verify")
        self.on_feature()
        write(self.root, "f.txt", "1\n")
        self.save()
        self.stopped(self.git("merge", "main", "--no-edit"), VIOLATION)

    # 要件 4: コミットに入る中身を検査する
    def test_staged_violation_fixed_only_in_worktree_stops(self):
        self.violate()
        self.ok("add", "-A")
        write(self.root, "src/hello.py", "A = 2\n")
        self.stopped(self.git("commit", "-m", "x"), VIOLATION)

    def test_unstaged_violation_does_not_stop_other_commits(self):
        self.violate()
        write(self.root, "src/new.py", "import requests\n")
        write(self.root, "note.txt", "k\n")
        self.ok("add", (self.SUB + "/" if self.SUB else "") + "note.txt")
        self.ok("commit", "-m", "x")
        self.stopped(self.git("commit", "-am", "x"), VIOLATION)

    def test_deleted_file_in_worktree_only_is_not_read_from_worktree(self):
        write(self.root, "logo.png", "png\n")
        self.save()
        (self.root / "src/hello.py").unlink()
        write(self.root, "note.txt", "k\n")
        self.ok("add", (self.SUB + "/" if self.SUB else "") + "note.txt")
        self.ok("commit", "-m", "x")

    # 要件 5: isdd を入れる前のブランチでは止めない。検査のファイルだけを消したら止める
    def test_branch_without_isdd_passes_and_removed_check_stops(self):
        self.ok("checkout", "-q", "old")
        write(self.top, "README.md", "y\n")
        proc = self.ok("commit", "-am", "x")
        self.assertIn("このブランチには isdd の検査のファイル", proc.stderr)
        self.ok("checkout", "-q", "main")
        self.ok("rm", "-q", (self.SUB + "/" if self.SUB else "") + "scripts/isdd/pre-commit")
        self.stopped(self.git("commit", "-m", "x"), "検査のファイル")

    # 要件 8: 検査はプロジェクトにファイルを残さない
    def test_checks_leave_no_files(self):
        env = {k: v for k, v in ENV.items() if k != "PYTHONDONTWRITEBYTECODE"}
        proc = subprocess.run(["bash", "scripts/isdd/check.sh"], cwd=str(self.root), capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.ok("status", "--short", "-uall", "--ignored").stdout, "")


class ContentInSubfolderTest(ContentTest):
    SUB = "app"


class CommitMessageTest(HookRepo):
    COMMIT_REF = "#{番号}"

    def commit(self, message, *args, **kw):
        write(self.root, "f.txt", str(message) + str(args))
        self.ok("add", "-A")
        return self.git("commit", *(["-m", message] if message else []), *args, **kw)

    # 要件 6
    def test_normal_messages(self):
        self.assertEqual(self.commit("x #1").returncode, 0)
        self.assertNotEqual(self.commit("x").returncode, 0)
        self.assertNotEqual(self.commit("Merge の画面を足す").returncode, 0)
        self.assertNotEqual(self.commit("Revert ボタンを足す").returncode, 0)

    def test_verbose_diff_is_not_read_as_the_message(self):
        write(self.root, "a.css", "color: #123;\n")
        editor = "sh -c 'printf \"no number\\n\" | cat - \"$0\" > \"$0.t\" && mv \"$0.t\" \"$0\"'"
        self.assertNotEqual(self.commit(None, "-v", env={"GIT_EDITOR": editor}).returncode, 0)

    def test_merge_with_any_message_and_its_amend_pass(self):
        self.assertEqual(self.commit("x #1").returncode, 0)
        self.on_feature()
        write(self.root, "g.txt", "1\n")
        self.save("y #2")
        start = self.ok("rev-parse", "HEAD").stdout.strip()
        self.ok("merge", "main", "-m", "main を取り込む")
        self.ok("reset", "-q", "--hard", start)
        self.ok("merge", "main", "--no-edit")
        self.ok("commit", "--amend", "--no-edit")


class PushTest(HookRepo):
    def setUp(self):
        super().setUp()
        self.remote = str(self.top) + ".git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.remote], check=True, env=ENV)
        self.ok("remote", "add", "origin", self.remote)
        self.publish()

    def publish(self):
        self.ok("push", "-q", "--no-verify", "origin", "main")

    def push(self, *args):
        return self.git("push", "--force", *(args or ("origin", "HEAD")))

    def pushed(self, *args):
        proc = self.push(*args)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def feature(self):
        self.on_feature()
        write(self.root, "f.txt", "1\n")
        self.save()

    def rewrite(self):
        self.write_rules("nothing")
        self.save("rewrite", "--no-verify")

    # 設計書の「依存してよい先」が「無し」の規則に allow: [] を足すだけの変更は、登録が無くても通る。外す変更は止まる
    def test_following_design_none_is_not_a_rewrite(self):
        write(self.root, DESIGN, "| DS-ID |\n|---|\n| `DS-MD-HELLO` |\n\n## 7. コード設計\n\n"
              "| 依存元 | 依存してよい先 | 依存してはいけない先 | 理由 |\n|---|---|---|---|\n| `src` | 無し | requests | |\n")
        self.save("design", "--no-verify")
        self.publish()
        self.ok("checkout", "-q", "-b", "follow")
        write(self.root, RULES, '{"rules": [{"from": "src", "allow": [], "deny": ["requests"]}]}')
        self.save("follow design")
        self.pushed()
        self.ok("push", "-q", "--no-verify", "origin", "HEAD:main")
        self.ok("fetch", "-q", "origin")
        self.pushed()
        self.ok("checkout", "-q", "-b", "loosen")
        write(self.root, RULES, '{"rules": [{"from": "src", "deny": ["requests"]}]}')
        self.save("loosen", "--no-verify")
        self.stopped(self.push(), "変更の登録なしに書き換えられています")

    # 要件 9: 登録の無い書き換えは止まる
    def test_unregistered_rewrites_stop(self):
        self.feature()
        self.pushed()
        start = self.ok("rev-parse", "HEAD").stdout.strip()
        self.rewrite()
        self.stopped(self.push(), "変更の登録なしに書き換えられています")
        # git am で当てた書き換え
        patch = self.ok("format-patch", "--stdout", "HEAD~1..HEAD").stdout
        self.ok("reset", "-q", "--hard", start)
        self.ok("am", data=patch)
        self.stopped(self.push(), "変更の登録なしに書き換えられています")
        # 元に戻せば通る
        self.write_rules("requests")
        self.save("back", "--no-verify")
        self.pushed()
        # タグとブランチの削除は見ない
        self.ok("tag", "t1", "HEAD~1")
        self.pushed("origin", "t1")
        self.pushed("origin", ":feature")

    def test_rewrite_on_the_default_branch_stops(self):
        self.rewrite()
        self.stopped(self.push(), "変更の登録なしに書き換えられています")

    def test_rewrite_during_rebase_stops(self):
        self.conflict()
        self.publish()
        self.assertNotEqual(self.git("rebase", "main").returncode, 0)
        self.write_rules("nothing")
        self.resolve()
        self.ok("rebase", "--continue")
        self.stopped(self.push(), "変更の登録なしに書き換えられています")

    # マージで取り込んだ main の登録を、このブランチの書き換えの登録と数えない
    def test_rewrite_in_a_merge_is_not_excused_by_the_other_side(self):
        self.official("requests", "httpx")
        self.publish()
        self.feature()
        self.ok("merge", "--no-commit", "main")
        self.write_rules("nothing")
        self.ok("add", "-A")
        self.ok("commit", "--no-verify", "--no-edit")
        self.stopped(self.push(), "変更の登録なしに書き換えられています")

    # 正式な変更は、どの取り込み方でも通る
    def test_official_changes_pass(self):
        self.on_feature()
        self.official("requests", "httpx")
        self.pushed()
        self.ok("checkout", "-q", "main")
        write(self.root, "m.txt", "1\n")
        self.save()
        self.ok("merge", "feature", "--no-edit")
        self.pushed()

    def test_official_squash_with_change_design_passes(self):
        self.on_feature()
        self.official("requests", "httpx")
        self.ok("checkout", "-q", "main")
        self.ok("merge", "--squash", "feature")
        self.ok("commit", "-m", "squash")
        self.pushed()

    def test_branches_that_took_main_pass(self):
        self.official("requests", "httpx")
        self.publish()
        self.feature()
        self.pushed()  # main より遅れたまま
        start = self.ok("rev-parse", "HEAD").stdout.strip()
        for how in (("merge", "main", "--no-edit"), ("rebase", "main"), ("cherry-pick", "main~1", "main")):
            with self.subTest(how=how):
                self.ok("reset", "-q", "--hard", start)
                self.ok(*how)
                self.pushed()
        self.ok("reset", "-q", "--hard", start)
        self.ok("merge", "--squash", "main")
        self.ok("commit", "-m", "squash")
        self.pushed()

    def test_official_revert_passes(self):
        self.official("requests", "httpx")
        self.publish()
        self.ok("revert", "--no-edit", "HEAD", "HEAD~1")
        self.pushed()

    # --no-verify で入った違反は push の前に止まる。先頭で直っていれば通る。作業フォルダの未コミットの違反は見ない
    def test_violation_at_the_tip_stops(self):
        self.feature()
        write(self.root, "src/hello.py", "import requests\n")
        self.save("bad", "--no-verify")
        self.stopped(self.push(), VIOLATION)
        # 別のブランチにいても、push するブランチの中身を見る
        self.ok("checkout", "-q", "main")
        self.stopped(self.push("origin", "feature"), VIOLATION)
        self.ok("checkout", "-q", "feature")
        write(self.root, "src/hello.py", "A = 3\n")
        self.save()
        write(self.root, "src/hello.py", "import requests\n")
        self.pushed()

    # 既に main に入っている違反は、同じ中身のブランチの push を止めない。isdd を入れる前のブランチも通る
    def test_nothing_new_and_old_branch_pass(self):
        write(self.root, "src/hello.py", "import requests\n")
        self.save("bad", "--no-verify")
        self.publish()
        self.ok("checkout", "-q", "-b", "same")
        self.pushed()
        self.ok("checkout", "-q", "old")
        write(self.top, "README.md", "y\n")
        self.ok("commit", "-am", "x")
        self.pushed()


class TwoProjectsPushTest(PushTest):
    """2 つのプロジェクトの検査に、同じ標準入力が渡る（2 つ目の書き換えも見つかる）"""
    SUB = "web"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        first = cls.template / "app"
        shutil.copytree(str(cls.template / "web"), str(first))
        args = ["--src", "src", "--granularity", "class", "--runtime", "cli", "--no-auth", "--no-external"]
        for project in (first, cls.template / "web"):  # app を先に呼ぶ順に並べる
            hook = cls.template / ".git/hooks/pre-push"
            if project == first:
                hook.unlink()
            code, out = run_script("isdd_setup.py", args, cwd=project, scripts_dir=SETUP_DIR)
            assert code == 0, out
        text = hook.read_text(encoding="utf-8")
        assert text.index('"app/scripts') < text.index('"web/scripts'), text
        cls.top = cls.template
        cls.run_git("checkout", "-q", "main")
        cls.run_git("add", "-A")
        cls.run_git("commit", "-q", "--no-verify", "-m", "two")
        cls.run_git("branch", "-f", "feature")


class LowerTestDataTest(unittest.TestCase):
    def test_check_reads_the_data_of_unit_tests(self):
        """対応表が指す単体テストのフォルダは、画像などのデータも一時フォルダへ取り出す"""
        code = ("import sys; sys.path.insert(0, %r); import git_check; from pathlib import Path; "
                "dirs = ['src', 'e2e', 'scripts/isdd']; lower = git_check.lower_dirs(Path('.'), dirs); "
                "print(lower, git_check.is_read('tests/data/a.png', dirs), git_check.is_read('tests/data/a.png', dirs + lower))"
                % str(REPO / "shared" / "scripts"))
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp), "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-TS-A` | `e2e/test_a.py::test_a` | |\n"
                  "| `DS-TS-B` | `tests/test_b.py::test_b` | |\n| `DS-FN-C` | `lib/c.py::c` | |\n")
            out = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "['tests'] False True", out.stderr)



class ReadFilesTest(unittest.TestCase):
    # ファイル単位で載せる範囲のファイルは、受け入れ判定が中身を比べるので、拡張子によらず取り出す
    def test_file_range_is_read(self):
        code = "import git_check as g; print(g.is_read('rules/a.rule', ['rules/*.rule']), g.is_read('img/a.png', ['rules/*.rule']))"
        proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(SCRIPTS), capture_output=True, text=True)
        self.assertEqual(proc.stdout.strip(), "True False", proc.stderr)


if __name__ == "__main__":
    unittest.main()
