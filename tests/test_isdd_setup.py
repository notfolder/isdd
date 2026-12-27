"""isdd_setup.py の単体テスト"""

import json
import subprocess
import sys
import unittest

from helpers import REPO, TempDirMixin, run_script, write

# 版は同梱先のスキルの SKILL.md から読むので、isdd-setup に複製したものを動かす
SETUP_DIR = REPO / "skills" / "isdd-setup" / "scripts"

MARK = "<!-- isdd-setup:begin -->"


class IsddSetupTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        write(self.tmp, "src/hello.py", "def hello():\n    pass\n")

    def setup(self, *extra, git_version=None):
        env = {"ISDD_SETUP_GIT_VERSION": git_version} if git_version else None
        return run_script("isdd_setup.py", ["--src", "src", "--runtime", "cli", "--no-auth", "--no-external", *extra], cwd=self.tmp, scripts_dir=SETUP_DIR, extra_env=env)

    def config_hooks(self, cwd=None):
        proc = subprocess.run(["git", "config", "--local", "--get-regexp", r"^hook\."], cwd=str(cwd or self.tmp), capture_output=True, text=True)
        return proc.stdout

    def commit_with_hooks(self, message, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", message],
                              cwd=str(cwd or self.tmp), capture_output=True, text=True)

    def test_creates_scripts_and_profile(self):
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        isdd = self.tmp / "scripts" / "isdd"
        for name in ("check.sh", "pre-commit", "trace_map_checker.py", "implementation_completeness_checker.py", "VERSION", "completeness.json"):
            self.assertTrue((isdd / name).exists(), name)
        profile = json.loads((isdd / "completeness.json").read_text(encoding="utf-8"))
        self.assertEqual(profile["runtime"], "cli")
        self.assertFalse(profile["auth"])

    def test_check_sh_passes_active_change_pointer(self):
        self.setup()
        check_sh = (self.tmp / "scripts" / "isdd" / "check.sh").read_text(encoding="utf-8")
        self.assertIn('--active-change "docs/active_change"', check_sh)

    def test_version_comes_from_skill(self):
        self.setup()
        version = (self.tmp / "scripts" / "isdd" / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^v\d+\.\d+\.\d+$")

    def test_removes_old_rq_copies(self):
        write(self.tmp, "scripts/isdd/rq_ds_link_checker.py", "# old\n")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.tmp / "scripts" / "isdd" / "rq_ds_link_checker.py").exists())
        self.assertIn("削除", out)

    def test_does_not_create_instruction_files(self):
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.tmp / "AGENTS.md").exists())
        self.assertFalse((self.tmp / "CLAUDE.md").exists())

    def test_user_instruction_files_untouched(self):
        write(self.tmp, "AGENTS.md", "# AGENTS\n\n既存の文\n")
        self.setup()
        self.assertEqual((self.tmp / "AGENTS.md").read_text(encoding="utf-8"), "# AGENTS\n\n既存の文\n")
        self.assertFalse((self.tmp / "CLAUDE.md").exists())

    def test_old_rules_block_removed_and_user_text_kept(self):
        block = f"{MARK}\n## isdd トレーサビリティ規則\n- 古い規則\n<!-- isdd-setup:end -->\n"
        write(self.tmp, "AGENTS.md", "# AGENTS\n\n既存の文\n\n" + block + "\n後ろの文\n")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        text = (self.tmp / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn(MARK, text)
        self.assertNotIn("古い規則", text)
        self.assertIn("既存の文", text)
        self.assertIn("後ろの文", text)
        self.assertIn("削除", out)

    def test_old_rules_only_file_removed(self):
        block = f"{MARK}\n- 古い規則\n<!-- isdd-setup:end -->\n"
        write(self.tmp, "CLAUDE.md", "# CLAUDE\n\n" + block)
        write(self.tmp, "AGENTS.md", "# AGENTS\n\n" + block)
        self.setup()
        self.assertFalse((self.tmp / "CLAUDE.md").exists())
        self.assertFalse((self.tmp / "AGENTS.md").exists())

    def test_old_rules_removed_through_symlink_without_deleting(self):
        block = f"{MARK}\n- 古い規則\n<!-- isdd-setup:end -->\n"
        write(self.tmp, "AGENTS.md", "# AGENTS\n\n" + block)
        (self.tmp / "CLAUDE.md").symlink_to("AGENTS.md")
        self.setup()
        self.assertTrue((self.tmp / "AGENTS.md").exists())
        self.assertNotIn(MARK, (self.tmp / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_no_workflow_no_commit_msg_hook(self):
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.tmp / "scripts" / "isdd" / "commit-msg").exists())
        self.assertIn("commit-msg フックは作らない", out)

    def test_commit_msg_hook_rejects_message_without_issue(self):
        subprocess.run(["git", "init", "-q"], cwd=str(self.tmp), check=True)
        code, out = self.setup("--commit-ref", "refs #{番号}")
        self.assertEqual(code, 0, out)
        hook = self.tmp / "scripts" / "isdd" / "commit-msg"
        self.assertTrue(hook.exists())
        self.assertIn("isdd-setup commit-msg", (self.tmp / ".git" / "hooks" / "commit-msg").read_text(encoding="utf-8"))
        for message, expected in (("機能を足す refs #12", 0), ("refs #12 機能を足す", 0), ("機能を足す #12", 1), ("番号なし", 1),
                                  ("Merge branch 'x'", 0), ("# コメントだけ refs #3\n本文", 1)):
            write(self.tmp, "msg.txt", message + "\n")
            proc = subprocess.run(["bash", str(hook), str(self.tmp / "msg.txt")], capture_output=True, text=True)
            self.assertEqual(proc.returncode, expected, message + proc.stderr)

    def test_commit_ref_from_workflow_settings(self):
        write(self.tmp, ".agents/skills/isdd-ext-gitlab/SKILL.md", """---
name: isdd-ext-gitlab
description: 作業の決まり
metadata:
  isdd-ext: workflow
  service: gitlab
  version: "v0.1.0"
---

## 設定値
| 設定名 | 選べる値 | 既定値 | 内容 |
|---|---|---|---|
| `commit.ref` | 文字列 | `#{番号}` | 書き方 |
""")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        hook = (self.tmp / "scripts" / "isdd" / "commit-msg").read_text(encoding="utf-8")
        self.assertIn("#[0-9]+", hook)
        self.assertIn("設定値 commit.ref", out)

    def test_without_git_reports_skip(self):
        code, out = self.setup()
        self.assertIn(".git が無い", out)

    # 古い git では、isdd 以外のフックのファイルに触れず、足す 1 行を報告する
    def test_existing_foreign_hook_is_kept(self):
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
        write(self.tmp, ".git/hooks/pre-commit", "#!/bin/sh\necho mine\n")
        code, out = self.setup(git_version="2.39.5")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.tmp / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8"), "#!/bin/sh\necho mine\n")
        self.assertIn("isdd 以外のフックが既にある（git の版 2.39", out)
        self.assertIn("`bash scripts/isdd/pre-commit`", out)
        self.assertEqual(self.config_hooks(), "")

    # git 2.54 以降では、isdd 以外のフックのファイルに触れず、git の設定に登録する。既存のフックと両方が動く
    def test_existing_foreign_hook_is_kept_and_config_hook_is_registered(self):
        self.git("init", "-q")
        write(self.tmp, ".git/hooks/pre-commit", "#!/bin/sh\necho mine\n")
        (self.tmp / ".git" / "hooks" / "pre-commit").chmod(0o755)
        write(self.tmp, ".git/hooks/commit-msg", "#!/bin/sh\necho my-msg-hook\n")
        (self.tmp / ".git" / "hooks" / "commit-msg").chmod(0o755)
        code, out = self.setup("--commit-ref", "refs #{番号}", git_version="2.54.0")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.tmp / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8"), "#!/bin/sh\necho mine\n")
        self.assertIn("登録: git の設定（.git/config）の hook.isdd-pre-commit", out)
        self.assertIn("isdd scripts/isdd/pre-commit\n", self.config_hooks())
        # 引数は git が付けるので、コマンドに "$1" を書かない
        self.assertIn("isdd scripts/isdd/commit-msg\n", self.config_hooks())
        # 再実行しても登録は 1 つ
        self.setup("--commit-ref", "refs #{番号}", git_version="2.54.0")
        self.assertEqual(self.config_hooks().count("hook.isdd-pre-commit.event"), 1)
        if (git_version_here := subprocess.run(["git", "--version"], capture_output=True, text=True).stdout) and \
                tuple(int(x) for x in git_version_here.split()[2].split(".")[:2]) >= (2, 54):
            # 実際の git で、isdd の検査と既存のフックが両方動き、isdd の検査でコミットが止まる
            self.git("add", "src/hello.py")
            proc = self.commit_with_hooks("refs #1 x")
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("isdd:", proc.stderr)
            self.assertIn("mine", proc.stdout + proc.stderr)

    # 設定に登録したあとで、isdd がファイルを置けるようになったら、設定を外して 2 回動かないようにする
    def test_config_hook_is_removed_when_file_can_be_installed(self):
        self.git("init", "-q")
        write(self.tmp, ".git/hooks/pre-commit", "#!/bin/sh\necho mine\n")
        self.setup(git_version="2.54.0")
        self.assertIn("hook.isdd-pre-commit", self.config_hooks())
        (self.tmp / ".git" / "hooks" / "pre-commit").unlink()
        code, out = self.setup(git_version="2.54.0")
        self.assertEqual(code, 0, out)
        self.assertIn("組み込み", out)
        self.assertIn("2 回動かないよう外した", out)
        self.assertEqual(self.config_hooks(), "")

    def test_dependency_rules_template_created_and_kept(self):
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        isdd = self.tmp / "scripts" / "isdd"
        self.assertTrue((isdd / "dependency_checker.py").exists())
        deps = isdd / "dependencies.json"
        self.assertEqual(json.loads(deps.read_text(encoding="utf-8"))["rules"], [])
        deps.write_text('{"rules": [{"from": "src", "deny": ["requests"]}]}', encoding="utf-8")
        code, out = self.setup()
        self.assertIn("保持", out)
        self.assertIn("requests", deps.read_text(encoding="utf-8"))

    def test_check_sh_runs_both_checkers_with_tests_and_granularity(self):
        self.setup("--granularity", "class", "--e2e-dir", "tests_e2e")
        isdd = self.tmp / "scripts" / "isdd"
        targets = json.loads((isdd / "targets.json").read_text(encoding="utf-8"))
        self.assertEqual(targets, {"src": ["src"], "granularity": "class", "e2e_dir": "tests_e2e"})
        check_sh = (isdd / "check.sh").read_text(encoding="utf-8")
        # 値は check.sh に書かず、targets.json から読む
        self.assertNotIn("tests_e2e", check_sh)
        self.assertIn('--tests "$e2e_dir" --granularity "$granularity"', check_sh)
        self.assertIn('dependency_checker.py scripts/isdd/dependencies.json "${src[@]}"', check_sh)

    def test_check_sh_fails_on_dependency_violation(self):
        write(self.tmp, "docs/requirements.md", "| RQ-BK-ID | 業務課題 |\n|---|---|\n| `RQ-BK-X` | 課題 |\n")
        write(self.tmp, "docs/detail_design.md", "| DS-ID |\n|---|\n| `DS-MD-HELLO` |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-HELLO` | `src/hello.py` | |\n")
        write(self.tmp, "src/hello.py", "import requests\n")
        self.setup("--granularity", "class")
        (self.tmp / "scripts" / "isdd" / "dependencies.json").write_text('{"rules": [{"from": "src", "deny": ["requests"]}]}', encoding="utf-8")
        proc = subprocess.run(["bash", "scripts/isdd/check.sh"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("違反 1 件", proc.stdout)
        # 止めた検査の名前と直す場所を出す（依存の違反で、対応表を直せと言わない）
        self.assertIn("isdd: 依存チェックに違反があります", proc.stderr)
        self.assertNotIn("対応表チェックにエラー", proc.stderr)
        self.assertIn("依頼者へ報告する", proc.stdout)
        self.assertIn("自分で書き換えない", proc.stdout)
        (self.tmp / "scripts" / "isdd" / "dependencies.json").write_text('{"rules": []}', encoding="utf-8")
        proc = subprocess.run(["bash", "scripts/isdd/check.sh", "--strict"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    # コミット前のフックは、依存の違反でコミットを止め、止めた検査の名前を出す
    def git(self, *args, cwd=None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=str(cwd or self.tmp), check=True, capture_output=True)

    # core.hooksPath がリポジトリの外（全リポジトリ共通の場所など）なら書き込まず、足す 1 行を報告する
    def test_hooks_path_setting_skips_install_and_reports_the_place(self):
        project = self.tmp / "repo"
        project.mkdir()
        write(project, "src/hello.py", "def hello():\n    pass\n")
        outside = self.tmp / "shared-hooks"
        self.git("init", "-q", cwd=project)
        self.git("config", "core.hooksPath", str(outside), cwd=project)
        code, out = run_script("isdd_setup.py", ["--src", "src", "--commit-ref", "refs #{番号}"], cwd=project, scripts_dir=SETUP_DIR,
                               extra_env={"ISDD_SETUP_GIT_VERSION": "2.53.0"})
        self.assertEqual(code, 0, out)
        self.assertFalse((project / ".git" / "hooks" / "pre-commit").exists())
        self.assertFalse((outside / "pre-commit").exists())
        self.assertNotIn("組み込み", out)
        self.assertIn("注意: git の設定 core.hooksPath", out)
        self.assertIn(str(outside.resolve()), out)
        self.assertIn("`bash scripts/isdd/pre-commit`", out)
        self.assertIn('`bash scripts/isdd/commit-msg "$1"`', out)
        # git 2.54 以降なら、共通の場所には書かず、このリポジトリの設定に登録する
        code, out = run_script("isdd_setup.py", ["--src", "src"], cwd=project, scripts_dir=SETUP_DIR,
                               extra_env={"ISDD_SETUP_GIT_VERSION": "2.54.0"})
        self.assertFalse((outside / "pre-commit").exists())
        self.assertIn("登録: git の設定（.git/config）の hook.isdd-pre-commit", out)
        self.assertIn("hook.isdd-pre-commit.command", self.config_hooks(cwd=project))

    # core.hooksPath がリポジトリの中で、フックのファイルが無ければ組み込む。ほかのツールのファイルがあれば書き込まない
    def test_hooks_path_inside_repository_is_installed(self):
        self.git("init", "-q")
        self.git("config", "core.hooksPath", "scripts/githooks")
        write(self.tmp, "scripts/githooks/post-checkout", "#!/bin/sh\necho other\n")
        code, out = self.setup("--commit-ref", "refs #{番号}")
        self.assertEqual(code, 0, out)
        hooks = self.tmp / "scripts" / "githooks"
        self.assertIn('isdd_run "scripts/isdd/pre-commit"', (hooks / "pre-commit").read_text(encoding="utf-8"))
        self.assertIn('isdd_run "scripts/isdd/commit-msg" "$1"', (hooks / "commit-msg").read_text(encoding="utf-8"))
        self.assertNotIn("注意: git の設定 core.hooksPath", out)
        self.assertIn("このファイルもコミットする", out)
        # 再実行しても同じ（isdd が作ったファイルは書き直す）
        code, out = self.setup("--commit-ref", "refs #{番号}")
        self.assertEqual((hooks / "pre-commit").read_text(encoding="utf-8").count("scripts/isdd/pre-commit"), 1)
        # 実際に git がそのフックを動かす
        write(self.tmp, "docs/detail_design.md", "| DS-ID |\n|---|\n")
        self.git("add", "src/hello.py")
        proc = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "refs #1 x"],
                              cwd=self.tmp, capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("isdd:", proc.stderr)

    def test_hooks_path_inside_repository_keeps_foreign_hook(self):
        self.git("init", "-q")
        self.git("config", "core.hooksPath", "scripts/githooks")
        write(self.tmp, "scripts/githooks/pre-commit", "#!/bin/sh\nnpm test\n")
        code, out = self.setup(git_version="2.53.0")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.tmp / "scripts" / "githooks" / "pre-commit").read_text(encoding="utf-8"), "#!/bin/sh\nnpm test\n")
        self.assertIn("注意: git の設定 core.hooksPath", out)
        self.assertIn("`bash scripts/isdd/pre-commit`", out)

    def test_hooks_path_setting_reports_a_call_already_added(self):
        self.git("init", "-q")
        self.git("config", "core.hooksPath", ".husky/_")
        # フックの場所そのものにある場合と、1 つ上のフォルダに本体を置くツールの場合
        write(self.tmp, ".husky/pre-commit", "npm test\nbash scripts/isdd/pre-commit\n")
        write(self.tmp, ".husky/_/commit-msg", "#!/bin/sh\nbash scripts/isdd/commit-msg \"$1\"\n")
        code, out = self.setup("--commit-ref", "refs #{番号}", git_version="2.53.0")
        self.assertEqual(code, 0, out)
        # 呼び出しがまだ無いフックだけ、足す 1 行を報告する
        self.assertEqual(out.count("注意: git の設定 core.hooksPath"), 2, out)
        self.assertIn("`bash scripts/isdd/pre-merge-commit`", out)
        self.assertIn('`bash scripts/isdd/pre-push "$@"`', out)
        self.assertEqual(out.count("の呼び出しがある"), 2, out)
        self.assertEqual((self.tmp / ".husky" / "pre-commit").read_text(encoding="utf-8"), "npm test\nbash scripts/isdd/pre-commit\n")

    def test_worktree_installs_into_the_shared_hooks_dir(self):
        main = self.tmp / "main"
        main.mkdir()
        self.git("init", "-q", cwd=main)
        self.git("commit", "-q", "--allow-empty", "-m", "first", cwd=main)
        self.git("worktree", "add", "-q", str(self.tmp / "wt"), "-b", "work", cwd=main)
        wt = self.tmp / "wt"
        write(wt, "src/hello.py", "def hello():\n    pass\n")
        code, out = self.setup_in(wt)
        self.assertEqual(code, 0, out)
        self.assertNotIn(".git が無い", out)
        self.assertIn("isdd-setup pre-commit", (main / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8"))

    def setup_in(self, root, *extra):
        return run_script("isdd_setup.py", ["--src", "src", "--runtime", "cli", "--no-auth", "--no-external", *extra], cwd=root, scripts_dir=SETUP_DIR)

    def project_below_top(self, name):
        """リポジトリのサブフォルダに、対応表が合っているプロジェクトを作って isdd-setup を実行する"""
        root = self.tmp / name
        write(root, "src/hello.py", "x = 1\n")
        write(root, "docs/detail_design.md", self.DESIGN_WITH_RULES)
        write(root, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-HELLO` | `src/hello.py` | |\n")
        code, out = self.setup_in(root, "--granularity", "class")
        self.assertEqual(code, 0, out)
        (root / "scripts" / "isdd" / "dependencies.json").write_text(self.RULES, encoding="utf-8")
        return root, out

    def commit(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", *args],
                              cwd=str(self.tmp), capture_output=True, text=True)

    def test_project_below_repository_top_is_checked_on_commit(self):
        self.git("init", "-q")
        app, out = self.project_below_top("app")
        hook = (self.tmp / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8")
        self.assertIn('isdd_run "app/scripts/isdd/pre-commit"', hook)
        self.assertIn("`bash app/scripts/isdd/pre-commit`", out)
        self.git("add", "-A")
        first = self.commit("-m", "first")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        # 依存の違反は止まる（検査がサブフォルダのプロジェクトを読んでいる）
        write(app, "src/hello.py", "import requests\n")
        proc = self.commit("-am", "violation")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("isdd: 依存チェックに違反があります", proc.stderr)
        # 規則の書き換えも止まる（最後のコミットの版を、サブフォルダからのパスで読めている）
        (app / "scripts" / "isdd" / "dependencies.json").write_text('{"rules": []}', encoding="utf-8")
        proc = self.commit("-am", "drop rule")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("依存の規則が書き換えられている", proc.stderr)

    def test_two_projects_in_one_repository_are_both_called(self):
        self.git("init", "-q")
        self.project_below_top("app")
        web, _ = self.project_below_top("web")
        self.project_below_top("app")  # 再実行しても行は増えない
        hook = (self.tmp / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8")
        self.assertEqual(hook.count('isdd_run "app/scripts/isdd/pre-commit"'), 1, hook)
        self.assertEqual(hook.count('isdd_run "web/scripts/isdd/pre-commit"'), 1, hook)
        self.git("add", "-A")
        self.assertEqual(self.commit("-m", "first").returncode, 0)
        write(web, "src/hello.py", "import requests\n")
        proc = self.commit("-am", "violation in the second project")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_old_form_hook_is_rewritten_once(self):
        self.git("init", "-q")
        write(self.tmp, ".git/hooks/pre-commit", "#!/usr/bin/env bash\n# isdd-setup pre-commit\nexec bash scripts/isdd/pre-commit\n")
        self.setup()
        hook = (self.tmp / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8")
        self.assertEqual(hook.count("scripts/isdd/pre-commit"), 1, hook)
        self.assertNotIn("exec ", hook)

    def test_pre_commit_stops_on_dependency_violation_and_names_the_check(self):
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
        write(self.tmp, "docs/requirements.md", "| RQ-BK-ID | 業務課題 |\n|---|---|\n| `RQ-BK-X` | 課題 |\n")
        write(self.tmp, "docs/detail_design.md", "| DS-ID |\n|---|\n| `DS-MD-HELLO` |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-HELLO` | `src/hello.py` | |\n")
        write(self.tmp, "src/hello.py", "import requests\n")
        self.setup("--granularity", "class")
        (self.tmp / "scripts" / "isdd" / "dependencies.json").write_text('{"rules": [{"from": "src", "deny": ["requests"]}]}', encoding="utf-8")
        proc = subprocess.run(["bash", ".git/hooks/pre-commit"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("isdd: 依存チェックに違反があります", proc.stderr)
        self.assertIn("コミットしていません", proc.stderr)
        self.assertNotIn("trace_map.md を直して", proc.stderr)

    DESIGN_WITH_RULES = ("| DS-ID |\n|---|\n| `DS-MD-HELLO` |\n\n## 7. コード設計\n\n"
                         "| 依存元（ディレクトリ） | 依存してよい先 | 依存してはいけない先 | 理由 |\n|---|---|---|---|\n| src | | requests | 連携ライブラリを通す |\n")
    RULES = '{"rules": [{"from": "src", "deny": ["requests"]}]}'

    def guard_repo(self):
        """規則が入ったコミットが 1 つあるリポジトリを作る"""
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com"] + list(a),
                                        cwd=self.tmp, capture_output=True, text=True)
        git("init", "-q")
        write(self.tmp, "docs/requirements.md", "| RQ-BK-ID | 業務課題 |\n|---|---|\n| `RQ-BK-X` | 課題 |\n")
        write(self.tmp, "docs/detail_design.md", self.DESIGN_WITH_RULES)
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-HELLO` | `src/hello.py` | |\n")
        self.setup("--granularity", "class")
        git("add", "-A")
        first = git("commit", "-q", "-m", "empty rules")       # 雛形（規則が空）のコミット
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        write(self.tmp, "scripts/isdd/dependencies.json", self.RULES)
        git("add", "-A")
        second = git("commit", "-q", "-m", "rules")            # 空の規則へ書く初回は通る
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        return git

    # trace-map-rules.md「依存の規則」: 規則のファイルを、進行中の変更の登録なしに書き換えたコミットは止まる
    def test_pre_commit_stops_when_rules_file_is_rewritten(self):
        git = self.guard_repo()
        write(self.tmp, "src/hello.py", "import requests\n")
        write(self.tmp, "scripts/isdd/dependencies.json", '{"rules": []}')
        git("add", "-A")
        proc = git("commit", "-q", "-m", "shortcut")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("依存の規則が書き換えられています: scripts/isdd/dependencies.json", proc.stdout + proc.stderr)
        self.assertIn("isdd: 依存の規則が書き換えられているのでコミットしていません", proc.stderr)
        # 字下げだけの書き換えは、規則が同じなので通る
        write(self.tmp, "src/hello.py", "def hello():\n    pass\n")
        write(self.tmp, "scripts/isdd/dependencies.json", '{\n  "rules": [{"from": "src", "deny": ["requests"]}]\n}\n')
        git("add", "-A")
        proc = git("commit", "-q", "-m", "format only")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    # 設計書の「依存してよい先」が「無し」の規則に allow: [] を足すだけの変更は通り、外す変更と、設計書に無い追加は止まる
    def test_pre_commit_allows_empty_allow_only_when_design_says_none(self):
        git = self.guard_repo()
        with_allow = '{"rules": [{"from": "src", "allow": [], "deny": ["requests"]}]}'
        write(self.tmp, "scripts/isdd/dependencies.json", with_allow)
        git("add", "-A")
        proc = git("commit", "-q", "-m", "not in design")      # 設計書の列は空欄
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        write(self.tmp, "docs/detail_design.md", self.DESIGN_WITH_RULES.replace("| src | |", "| `src` | 無し |"))
        write(self.tmp, "scripts/isdd/dependencies.json", self.RULES)
        git("add", "-A")
        proc = git("commit", "-q", "--no-verify", "-m", "design says none")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        write(self.tmp, "scripts/isdd/dependencies.json", with_allow.replace('"requests"', ''))
        git("add", "-A")
        proc = git("commit", "-q", "-m", "drop deny too")      # ほかの書き換えが混じれば止まる
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        write(self.tmp, "scripts/isdd/dependencies.json", with_allow)
        git("add", "-A")
        proc = git("commit", "-q", "-m", "follow design")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        write(self.tmp, "scripts/isdd/dependencies.json", self.RULES)
        git("add", "-A")
        proc = git("commit", "-q", "-m", "loosen")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_pre_commit_stops_when_design_rule_table_is_rewritten(self):
        git = self.guard_repo()
        write(self.tmp, "docs/detail_design.md", self.DESIGN_WITH_RULES.replace("| src | | requests | 連携ライブラリを通す |\n", ""))
        git("add", "-A")
        proc = git("commit", "-q", "-m", "drop rule")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("第 7 章の依存の規則の表", proc.stdout + proc.stderr)
        # 表のほかの所を直すだけなら通る
        write(self.tmp, "docs/detail_design.md", self.DESIGN_WITH_RULES + "\n補足の文。\n")
        git("add", "-A")
        proc = git("commit", "-q", "-m", "other part")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    # 進行中の変更の登録があれば通る。実装後レビューが登録を消すのと同じコミットで規則を変えるのも通る
    def test_pre_commit_allows_rule_change_with_active_change(self):
        git = self.guard_repo()
        write(self.tmp, "docs/active_change", ".history/20260101-x/\n")
        write(self.tmp, ".history/20260101-x/change_detail_design.md", "| DS-ID |\n|---|\n")
        git("add", "-A")
        proc = git("commit", "-q", "-m", "register change")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        (self.tmp / "docs" / "active_change").unlink()
        write(self.tmp, "scripts/isdd/dependencies.json", '{"rules": [{"from": "src", "deny": ["requests", "httpx"]}]}')
        git("add", "-A")
        proc = git("commit", "-q", "-m", "reflect change")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        write(self.tmp, "scripts/isdd/dependencies.json", '{"rules": []}')
        git("add", "-A")
        proc = git("commit", "-q", "-m", "after the change")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    # design-chapters.md 8-4 / trace-map-rules.md「受け入れ判定」: check.sh は acceptance_checker.py を呼び、e2e/results/ は git 管理外
    def test_check_sh_runs_acceptance_checker_and_ignores_results(self):
        write(self.tmp, ".gitignore", "*.pyc\n")
        code, out = self.setup("--e2e-dir", "tests_e2e")
        self.assertEqual(code, 0, out)
        isdd = self.tmp / "scripts" / "isdd"
        self.assertTrue((isdd / "acceptance_checker.py").exists())
        check_sh = (isdd / "check.sh").read_text(encoding="utf-8")
        self.assertIn('acceptance_checker.py "docs/requirements.md" "docs/detail_design.md" "docs/trace_map.md"', check_sh)
        self.assertIn('--junit "$e2e_dir/results/*.xml"', check_sh)
        ignore = (self.tmp / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("*.pyc", ignore)
        self.assertEqual(ignore.count("tests_e2e/results/"), 1)
        self.setup("--e2e-dir", "tests_e2e")
        ignore = (self.tmp / ".gitignore").read_text(encoding="utf-8")
        self.assertEqual(ignore.count("tests_e2e/results/"), 1)

    # 受け入れ判定は既定では警告だけ（pre-commit を止めない）、--strict で失敗
    def test_check_sh_acceptance_is_warning_unless_strict(self):
        write(self.tmp, "docs/requirements.md", "| RQ-ID | 検証する要件ID | 対応業務課題ID |\n|---|---|---|\n| `RQ-TS-VERIFY-HELLO` | `RQ-FT-HELLO` | `RQ-BK-X` |\n")
        write(self.tmp, "docs/detail_design.md", "### 8-2. E2E テストのシナリオ\n| DS-ID |\n|---|\n| `DS-TS-HELLO` |\n## 11. 要件と設計の対応表\n| DS-ID | 対応要件ID |\n|---|---|\n| `DS-TS-HELLO` | `RQ-TS-VERIFY-HELLO` |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-TS-HELLO` | `e2e/test_hello.py::test_hello` | |\n")
        write(self.tmp, "e2e/test_hello.py", "def test_hello():\n    pass\n")
        self.setup("--granularity", "class")
        proc = subprocess.run(["bash", "scripts/isdd/check.sh"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("未実行", proc.stdout)
        proc = subprocess.run(["bash", "scripts/isdd/check.sh", "--strict"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("受け入れ判定に失敗", proc.stdout)

    # E2E の流し方の設定と宣言は、無いときだけ雛形を作る
    def test_e2e_templates_are_created_once(self):
        code, out = self.setup("--external")
        self.assertEqual(code, 0, out)
        folder = self.tmp / "scripts" / "isdd"
        config = json.loads((folder / "e2e_run.json").read_text(encoding="utf-8"))
        self.assertEqual((config["command"], config["isolated"]["env"]), ("", ["E2E_MODE=mock"]))
        self.assertEqual(json.loads((folder / "e2e_inputs.json").read_text(encoding="utf-8"))["inputs"], [])
        for name in ("e2e_run.json", "e2e_inputs.json"):
            (folder / name).write_text("{}", encoding="utf-8")
        self.setup("--external")
        for name in ("e2e_run.json", "e2e_inputs.json"):
            self.assertEqual((folder / name).read_text(encoding="utf-8"), "{}")
        proc = subprocess.run([sys.executable, "scripts/isdd/e2e_run.py", "--help"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    # 外部連携があるときだけ、認証情報の無い複製で E2E を回すスクリプトを置く。外部連携が無くなれば消す
    def test_isolated_runner_only_with_external(self):
        runner = self.tmp / "scripts" / "isdd" / "e2e_isolated.py"
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertFalse(runner.exists())
        code, out = self.setup("--external")
        self.assertEqual(code, 0, out)
        self.assertTrue(runner.exists())
        self.assertIn("isolated", out.split("次にすること:")[1])
        code, out = self.setup()
        self.assertFalse(runner.exists())


class IsddSetupTargetsTest(TempDirMixin, unittest.TestCase):
    """道具を置くことと値を入れることを分ける（targets.json）。一覧が空のあいだの check.sh の判定"""

    def run_setup(self, *args):
        return run_script("isdd_setup.py", list(args), cwd=self.tmp, scripts_dir=SETUP_DIR)

    def check(self, *args):
        return subprocess.run(["bash", "scripts/isdd/check.sh", *args], cwd=self.tmp, capture_output=True, text=True)

    def targets(self):
        return json.loads((self.tmp / "scripts" / "isdd" / "targets.json").read_text(encoding="utf-8"))

    # 値を 1 つも渡さなくても道具を置ける（要件定義の前）。一覧は空で、実行形態などのファイルは作らない
    def test_without_values_places_tools_and_empty_list(self):
        code, out = self.run_setup()
        self.assertEqual(code, 0, out)
        isdd = self.tmp / "scripts" / "isdd"
        for name in ("check.sh", "pre-commit", "isdd_targets.py", "source_scanner.py", "trace_map_checker.py", "VERSION", "dependencies.json"):
            self.assertTrue((isdd / name).exists(), name)
        self.assertEqual(self.targets(), {"src": [], "granularity": "function", "e2e_dir": "e2e"})
        self.assertFalse((isdd / "completeness.json").exists())
        self.assertIn("isdd-build が設計書から", out)

    # 一覧が空で、ソースらしいファイルも無ければ、検査をせずに通す
    def test_empty_list_without_source_passes(self):
        write(self.tmp, "docs/requirements.md", "# 要件定義書\n")
        self.run_setup()
        proc = self.check()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("検査をせずに通します", proc.stdout)

    # isdd 自身の道具、文書、隠しフォルダ（スキルの置き場所）、外部連携の調査で作ったものは、ソースらしいファイルに数えない
    def test_empty_list_ignores_tools_docs_hidden_and_external_research(self):
        write(self.tmp, ".agents/skills/isdd-spec/scripts/x.py", "")
        write(self.tmp, "docs/sample.py", "")
        write(self.tmp, "external/crm/probe.py", "")
        write(self.tmp, "external/crm/docs/test.sh", "")
        write(self.tmp, "node_modules/a/index.js", "")
        self.run_setup()
        proc = self.check()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    # 一覧が空なのにソースらしいファイルがあれば止め、ファイルと直し方を出す
    def test_empty_list_with_source_is_rejected(self):
        write(self.tmp, "app/main.py", "def main():\n    pass\n")
        write(self.tmp, "external/crm/src/client.py", "")
        self.run_setup()
        proc = self.check()
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("app/main.py", proc.stdout)
        self.assertIn("external/crm/src/client.py", proc.stdout)
        self.assertIn("isdd-reverse-engineering", proc.stdout)
        self.assertIn("isdd: ソースディレクトリの一覧が空なのに", proc.stderr)

    # 一覧があるのに対応表が無ければ止める
    def test_list_without_trace_map_is_rejected(self):
        write(self.tmp, "src/hello.py", "def hello():\n    pass\n")
        self.run_setup("--src", "src")
        proc = self.check()
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("isdd: 対応表チェックにエラー", proc.stderr)

    # 値を渡さずに再実行しても、入れた値は変わらない。--src を渡すと一覧を置き換える
    def test_rerun_without_values_keeps_values(self):
        self.run_setup("--src", "src", "--src", "external/crm/src", "--granularity", "class", "--runtime", "cli", "--no-auth", "--external")
        code, out = self.run_setup()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.targets(), {"src": ["src", "external/crm/src"], "granularity": "class", "e2e_dir": "e2e"})
        profile = json.loads((self.tmp / "scripts" / "isdd" / "completeness.json").read_text(encoding="utf-8"))
        self.assertEqual((profile["runtime"], profile["auth"], profile["external"]), ("cli", False, True))
        self.assertTrue((self.tmp / "scripts" / "isdd" / "e2e_isolated.py").exists())
        self.run_setup("--src", "app")
        self.assertEqual(self.targets()["src"], ["app"])
        self.assertEqual(self.targets()["granularity"], "class")

    # 以前の版の check.sh に書き込んだ値は、targets.json へ移す
    def test_values_move_from_old_check_sh(self):
        write(self.tmp, "scripts/isdd/check.sh",
              '#!/usr/bin/env bash\n'
              'python3 scripts/isdd/trace_map_checker.py "docs/detail_design.md" "docs/trace_map.md" "src" "external/crm/src" '
              '--active-change "docs/active_change" --tests "tests_e2e" --granularity "class" "$@"\n')
        code, out = self.run_setup()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.targets(), {"src": ["src", "external/crm/src"], "granularity": "class", "e2e_dir": "tests_e2e"})
        self.assertIn("以前の版の check.sh", out)

    # 空白を含むパスも 1 つのソースディレクトリとして渡す
    def test_source_dir_with_space(self):
        write(self.tmp, "my app/hello.py", "def hello():\n    pass\n")
        write(self.tmp, "docs/detail_design.md", "| DS-ID |\n|---|\n| `DS-MD-HELLO` |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-HELLO` | `my app/hello.py` | |\n")
        self.run_setup("--src", "my app", "--granularity", "class")
        proc = self.check()
        self.assertNotIn("見つかりません", proc.stdout + proc.stderr)
        self.assertNotIn("isdd: 対応表チェックにエラー", proc.stderr)

    # ファイル単位で載せる範囲だけがあり、ソースが無い製品でも check.sh が動く。範囲を渡さない再実行は値を変えず、空の文字列で空にする
    def test_file_range_without_source(self):
        write(self.tmp, "rules/fee.rule", "a\n")
        write(self.tmp, "docs/detail_design.md", "| DS-ID |\n|---|\n| `DS-MD-FEE` |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-FEE` | `rules/fee.rule` | |\n")
        self.run_setup("--files", "rules/*.rule")
        self.run_setup()
        self.assertEqual(self.targets()["files"], ["rules/*.rule"])
        proc = self.check()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("✓ 対応表チェックに合格しました", proc.stdout)
        self.assertNotIn("unbound", proc.stderr)
        self.run_setup("--files", "")
        self.assertNotIn("files", self.targets())

    # 実装を始める前の確かめ: 一覧が空ならエラー
    def test_show_fails_when_list_is_empty(self):
        self.run_setup()
        proc = subprocess.run([sys.executable, "scripts/isdd/isdd_targets.py", "show"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("実装を始められません", proc.stdout)
        self.run_setup("--src", "src")
        proc = subprocess.run([sys.executable, "scripts/isdd/isdd_targets.py", "show"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout)

    # ソースディレクトリに scripts を入れても、isdd 自身の道具（scripts/isdd）は検査の対象に入らない
    def test_isdd_tools_are_not_checked_when_scripts_is_a_source_dir(self):
        write(self.tmp, "scripts/build.py", "import requests\n\ndef build():\n    pass\n")
        write(self.tmp, "docs/detail_design.md", "| DS-ID |\n|---|\n| `DS-MD-BUILD` |\n")
        write(self.tmp, "docs/trace_map.md", "| DS-ID | 修飾名 | 備考 |\n|---|---|---|\n| `DS-MD-BUILD` | `scripts/build.py` | |\n")
        self.run_setup("--src", "scripts", "--granularity", "class")
        (self.tmp / "scripts" / "isdd" / "dependencies.json").write_text(
            '{"rules": [{"from": "scripts", "deny": ["subprocess", "argparse"]}]}', encoding="utf-8")
        proc = self.check("--strict")
        self.assertIn("ファイル 1 件（", proc.stdout)
        self.assertIn("確かめたファイル 1 件", proc.stdout)
        self.assertIn("✓ 対応表チェックに合格しました", proc.stdout)
        self.assertNotIn("isdd: 依存チェックに違反", proc.stderr)


if __name__ == "__main__":
    unittest.main()
