"""isdd_settings.py の単体テスト（規則: shared/references/extension-rules.md「設定値」）"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import REPO, SCRIPTS, TempDirMixin, write


def settings_ext(name: str, rows: str, parent: str = "", glossary: str = "") -> str:
    parent_line = "\n  parent: %s" % parent if parent else ""
    return """---
name: %s
description: 組織の設定
metadata:
  isdd-ext: settings%s
  version: "v0.1.0"
---

## 対象の組織
テスト
## 設定値
| 設定名 | 値 | 固定 | 理由 |
|---|---|---|---|
%s
## 用語集
| 用語 | 説明 |
|---|---|
%s
## 変更の記録
無し
""" % (name, parent_line, rows, glossary)


WORKFLOW_GITLAB = """---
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
| `gitlab.url` | URL | なし（必須） | GitLab の URL |
| `commit.ref` | 文字列 | `refs #{番号}` | 書き方 |
"""

WORKFLOW_GITHUB = WORKFLOW_GITLAB.replace("gitlab", "github").replace(
    "| `github.url` | URL | なし（必須） | GitLab の URL |\n", "")


class IsddSettingsTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.skills = self.project() / ".agents" / "skills"

    def project(self) -> Path:
        path = self.tmp / "project"
        path.mkdir(exist_ok=True)
        return path

    def add(self, name: str, text: str):
        write(self.skills, name + "/SKILL.md", text)

    def project_file(self, rows: str, glossary: str = ""):
        write(self.project(), "docs/isdd_settings.md", """# isdd の設定

## 設定値

| 設定名 | 値 | 理由 | 決めた日 |
|---|---|---|---|
%s

## 用語集

| 用語 | 説明 |
|---|---|
%s
""" % (rows, glossary))

    def run_settings(self, *args):
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        env = dict(os.environ)
        env.update({"HOME": str(home), "USERPROFILE": str(home)})
        env.pop("ISDD_EXT_PATH", None)
        env.pop("ISDD_EXT_NO_USER", None)
        proc = subprocess.run([sys.executable, str(SCRIPTS / "isdd_settings.py"), *args],
                              cwd=str(self.project()), capture_output=True, text=True, env=env)
        return proc.returncode, proc.stdout + proc.stderr

    def resolve(self):
        code, out = self.run_settings("--json")
        return code, json.loads(out)

    # ---- 値を探す順番

    def test_defaults_without_any_settings(self):
        code, result = self.resolve()
        self.assertEqual(code, 0)
        self.assertEqual(result["values"]["reader"]["value"], "IT技術者")
        self.assertIn("既定値", result["values"]["reader"]["origin"])
        self.assertNotIn("issue.create", result["values"])  # 作業の決まりが無ければ共通の設定も出さない

    def test_project_overrides_department_overrides_company(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings",
                 "| `reader` | `非IT技術者` | いいえ | 全社 |\n| `commit.unit` | `change` | いいえ | 全社 |"))
        self.add("isdd-ext-acme-sales-settings", settings_ext("isdd-ext-acme-sales-settings",
                 "| `commit.unit` | `task` | いいえ | 部 |", parent="isdd-ext-acme-settings"))
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        self.project_file("| reader | `IT技術者` | 開発チームだけ | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        self.assertEqual([c["name"] for c in result["chain"]], ["isdd-ext-acme-sales-settings", "isdd-ext-acme-settings"])
        self.assertEqual(result["values"]["reader"]["value"], "IT技術者")
        self.assertIn("プロジェクト", result["values"]["reader"]["origin"])
        self.assertEqual(result["values"]["commit.unit"]["value"], "task")
        self.assertIn("isdd-ext-acme-sales-settings", result["values"]["commit.unit"]["origin"])

    def test_three_levels(self):
        self.add("isdd-ext-a-settings", settings_ext("isdd-ext-a-settings", "| `reader` | `非IT技術者` | いいえ | 全社 |"))
        self.add("isdd-ext-b-settings", settings_ext("isdd-ext-b-settings", "", parent="isdd-ext-a-settings"))
        self.add("isdd-ext-c-settings", settings_ext("isdd-ext-c-settings", "", parent="isdd-ext-b-settings"))
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        self.assertEqual(len(result["chain"]), 3)
        self.assertEqual(result["values"]["reader"]["value"], "非IT技術者")
        self.assertIn("isdd-ext-a-settings", result["values"]["reader"]["origin"])

    def test_workflow_default_override_by_service(self):
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        self.project_file("| gitlab.url | `https://gitlab.example.com` | 社内 | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        self.assertEqual(result["values"]["workflow"]["value"], "gitlab")
        self.assertEqual(result["values"]["commit.ref"]["value"], "refs #{番号}")
        self.assertEqual(result["values"]["issue.create"]["value"], "auto")

    # ---- 固定

    def test_fixed_value_cannot_be_changed_below(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", "| `reader` | `非IT技術者` | はい | 全社 |"))
        self.add("isdd-ext-acme-sales-settings", settings_ext("isdd-ext-acme-sales-settings",
                 "| `reader` | `IT技術者` | いいえ | 部 |", parent="isdd-ext-acme-settings"))
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("固定した reader" in e and "isdd-ext-acme-sales-settings" in e for e in result["errors"]))

    def test_fixed_value_cannot_be_changed_by_project(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", "| `reader` | `非IT技術者` | はい | 全社 |"))
        self.project_file("| reader | `IT技術者` | 開発だけ | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("docs/isdd_settings.md" in e and "固定" in e for e in result["errors"]))

    def test_same_value_as_fixed_is_allowed(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", "| `reader` | `非IT技術者` | はい | 全社 |"))
        self.project_file("| reader | `非IT技術者` | 念のため | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        self.assertEqual(result["fixed"]["reader"]["by"], "isdd-ext-acme-settings")

    # ---- 鎖

    def test_two_departments_need_org(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", ""))
        self.add("isdd-ext-acme-sales-settings", settings_ext("isdd-ext-acme-sales-settings",
                 "| `reader` | `非IT技術者` | いいえ | 部 |", parent="isdd-ext-acme-settings"))
        self.add("isdd-ext-acme-dev-settings", settings_ext("isdd-ext-acme-dev-settings", "", parent="isdd-ext-acme-settings"))
        code, result = self.resolve()
        self.assertEqual(code, 0)
        self.assertEqual(result["chain"], [])
        self.assertIn("org", [m["name"] for m in result["missing"]])
        self.project_file("| org | `isdd-ext-acme-sales-settings` | 営業部の案件 | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        self.assertEqual(result["values"]["reader"]["value"], "非IT技術者")
        self.assertEqual(result["unused_settings"], ["isdd-ext-acme-dev-settings"])

    def test_missing_parent_and_cycle(self):
        self.add("isdd-ext-x-settings", settings_ext("isdd-ext-x-settings", "", parent="isdd-ext-nothing-settings"))
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("入っていない" in e for e in result["errors"]))
        self.add("isdd-ext-x-settings", settings_ext("isdd-ext-x-settings", "", parent="isdd-ext-y-settings"))
        self.add("isdd-ext-y-settings", settings_ext("isdd-ext-y-settings", "", parent="isdd-ext-x-settings"))
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("めぐっている" in e for e in result["errors"]))

    def test_org_must_name_installed_settings(self):
        self.project_file("| org | `isdd-ext-nothing-settings` | 間違い | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 1)

    # ---- 決められていない設定名と値

    def test_unknown_setting_name_is_error(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", "| `approval.skip` | `yes` | いいえ | 承認を省く |"))
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("approval.skip は決められていない" in e for e in result["errors"]))

    def test_invalid_value_is_error(self):
        self.project_file("| reader | `だれでも` | 間違い | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("選べる値" in e for e in result["errors"]))

    def test_operations_runbook_template_is_optional_free_text(self):
        code, result = self.resolve()
        self.assertEqual(code, 0)
        self.assertNotIn("operations.runbook_template", result["values"])  # 既定は空で、必須にしない
        self.assertFalse([m for m in result["missing"] if m["name"] == "operations.runbook_template"])
        self.project_file("| operations.runbook_template | `docs/ops/runbook_template.xlsx` | 社内の書式 | 2026-12-13 |")
        code, result = self.resolve()
        self.assertEqual(code, 0, result)
        self.assertEqual(result["values"]["operations.runbook_template"]["value"], "docs/ops/runbook_template.xlsx")

    def test_operations_execute_is_not_a_setting(self):
        self.project_file("| operations.execute | `承認して実行` | 消した設定 | 2026-12-13 |")
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("operations.execute は決められていない" in e for e in result["errors"]))

    def test_url_type_is_checked(self):
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        self.project_file("| gitlab.url | `gitlab.example.com` | 社内 | 2026-12-01 |")
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("URL" in e for e in result["errors"]))

    # ---- 必須の未設定

    def test_required_value_of_active_workflow_is_missing(self):
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        code, out = self.run_settings()
        self.assertEqual(code, 0, out)
        self.assertIn("| gitlab.url | 未設定（必須）", out)
        self.assertIn("未設定の必須の設定値: 1 件", out)

    def test_two_workflows_need_choice(self):
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        self.add("isdd-ext-github", WORKFLOW_GITHUB)
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        self.assertIn("workflow", [m["name"] for m in result["missing"]])
        self.assertNotIn("gitlab.url", [m["name"] for m in result["missing"]])  # 使う作業の決まりが決まるまで聞かない

    def test_workflow_from_git_remote(self):
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        self.add("isdd-ext-github", WORKFLOW_GITHUB)
        subprocess.run(["git", "init", "-q"], cwd=str(self.project()), check=True)
        subprocess.run(["git", "remote", "add", "origin", "git@github.com:owner/repo.git"], cwd=str(self.project()), check=True)
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        self.assertEqual(result["values"]["workflow"]["value"], "github")
        self.assertEqual(result["values"]["workflow"]["origin"], "git remote の接続先")

    # ---- 既定のブランチに残った docs/active_issue（作業の決まりの消し忘れ）

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=str(self.project()), check=True, capture_output=True)

    def test_active_issue_left_on_default_branch_is_an_error(self):
        self.git("init", "-q", "-b", "master")
        write(self.project(), "docs/active_issue", "github #5\n")
        code, out = self.run_settings()
        self.assertEqual(code, 1, out)
        self.assertIn("エラー: 既定のブランチ master に docs/active_issue（github #5）がある", out)
        self.assertIn("issue のブランチへ移らずに止まり", out)

    def test_active_issue_on_issue_branch_is_not_an_error(self):
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "init")
        self.git("switch", "-q", "-c", "issue-5-x")
        write(self.project(), "docs/active_issue", "github #5\n")
        code, out = self.run_settings()
        self.assertEqual(code, 0, out)

    def test_active_issue_uses_pr_target_as_default_branch(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", "| `pr.target` | `develop` | いいえ | 開発用 |"))
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        self.git("init", "-q", "-b", "develop")
        write(self.project(), "docs/active_issue", "gitlab #7\n")
        code, out = self.run_settings()
        self.assertIn("既定のブランチ develop に docs/active_issue（gitlab #7）がある", out)

    # ---- 用語集

    def test_glossary_project_first_then_lower_level(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", "", glossary="| 商談 | 全社の説明 |\n| 稟議 | 全社の稟議 |"))
        self.add("isdd-ext-acme-sales-settings", settings_ext("isdd-ext-acme-sales-settings", "",
                 parent="isdd-ext-acme-settings", glossary="| 商談 | 部の説明 |"))
        self.project_file("", glossary="| 稟議 | このプロジェクトの稟議 |")
        code, result = self.resolve()
        self.assertEqual(code, 0, result["errors"])
        terms = {g["term"]: g["text"] for g in result["glossary"]}
        self.assertEqual(terms["商談"], "部の説明")
        self.assertEqual(terms["稟議"], "このプロジェクトの稟議")

    # ---- 書き込み

    def test_set_creates_file_and_replaces_row(self):
        code, out = self.run_settings("--set", "reader=非IT技術者", "--reason", "業務の担当者が答える", "--date", "2026-12-01")
        self.assertEqual(code, 0, out)
        text = (self.project() / "docs" / "isdd_settings.md").read_text(encoding="utf-8")
        self.assertIn("| reader | `非IT技術者` | 業務の担当者が答える | 2026-12-01 |", text)
        # 報告に写す行。ユーザーが押して開けるリンクにする
        target = str((self.project() / "docs" / "isdd_settings.md").resolve()).replace(" ", "%20")
        self.assertIn("[docs/isdd_settings.md](%s) に書いた" % target, out)
        code, out = self.run_settings("--set", "reader=IT技術者", "--reason", "開発だけ", "--date", "2026-12-02")
        self.assertEqual(code, 0, out)
        text = (self.project() / "docs" / "isdd_settings.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("| reader |"), 1)
        self.assertIn("| reader | `IT技術者` | 開発だけ | 2026-12-02 |", text)
        self.assertIn("## 用語集", text)
        code, result = self.resolve()
        self.assertEqual(result["values"]["reader"]["value"], "IT技術者")

    def test_set_requires_reason_and_known_name(self):
        code, out = self.run_settings("--set", "reader=IT技術者")
        self.assertEqual(code, 2)
        code, out = self.run_settings("--set", "approval.skip=yes", "--reason", "x")
        self.assertEqual(code, 1)
        self.assertFalse((self.project() / "docs" / "isdd_settings.md").exists())

    def test_set_refuses_fixed_value(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings", "| `reader` | `非IT技術者` | はい | 全社 |"))
        code, out = self.run_settings("--set", "reader=IT技術者", "--reason", "開発だけ")
        self.assertEqual(code, 1)
        self.assertIn("isdd-ext-acme-settings が 非IT技術者 に固定", out)
        self.assertFalse((self.project() / "docs" / "isdd_settings.md").exists())

    def test_unset_removes_row(self):
        self.run_settings("--set", "reader=非IT技術者", "--reason", "x", "--date", "2026-12-01")
        code, out = self.run_settings("--unset", "reader")
        self.assertEqual(code, 0, out)
        text = (self.project() / "docs" / "isdd_settings.md").read_text(encoding="utf-8")
        self.assertNotIn("| reader |", text)

    def test_schema_lists_body_and_extension_settings(self):
        self.add("isdd-ext-gitlab", WORKFLOW_GITLAB)
        code, out = self.run_settings("--schema")
        self.assertEqual(code, 0, out)
        self.assertIn("| reader | IT技術者 / 非IT技術者 | IT技術者 | isdd 本体 |", out)
        self.assertIn("| gitlab.url | URL | なし（必須） | isdd-ext-gitlab v0.1.0 |", out)

    def test_repository_samples_resolve_without_errors(self):
        # 見本の全社の設定は workflow = gitlab。作業の決まりの見本は notfolder/isdd-extensions へ移したので、ここで置く
        write(self.tmp, "workflows/isdd-ext-gitlab/SKILL.md", WORKFLOW_GITLAB)
        paths = os.pathsep.join([str(REPO / "extensions"), str(self.tmp / "workflows")])
        env = dict(os.environ, ISDD_EXT_PATH=paths, ISDD_EXT_NO_USER="1")
        proc = subprocess.run([sys.executable, str(SCRIPTS / "isdd_settings.py"), "--json"], cwd=str(self.project()),
                              capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        result = json.loads(proc.stdout)
        self.assertEqual(result["values"]["workflow"]["value"], "gitlab")
        self.assertEqual(result["values"]["reader"]["value"], "非IT技術者")

    # ---- サブエージェントのモデルの等級

    def test_model_settings_default_to_same_as_main(self):
        code, out = self.run_settings()
        self.assertEqual(code, 0, out)
        self.assertNotIn("model.", out)  # 使わない設定は表に出さない
        code, out = self.run_settings("--schema")
        for name in ("model.design", "model.build", "model.review", "model.research", "model.analysis"):
            self.assertIn("| %s | 本体と同じ / 上位 / 標準 / 軽量 | 本体と同じ | isdd 本体 |" % name, out)
        code, result = self.resolve()
        self.assertEqual(result["values"]["model.build"]["value"], "本体と同じ")

    def test_model_tier_chosen_by_org_and_reported(self):
        self.add("isdd-ext-acme-settings", settings_ext("isdd-ext-acme-settings",
                 "| `model.build` | `上位` | はい | 全社 |\n| `model.analysis` | `軽量` | いいえ | 全社 |"))
        code, out = self.run_settings()
        self.assertEqual(code, 0, out)
        self.assertIn("model.build = 上位、model.analysis = 軽量", out)
        self.assertIn("等級の読み替えの表: 無し", out)
        self.project_file("| model.build | `標準` | 試し | 2026-12-03 |")
        code, result = self.resolve()
        self.assertTrue(any("固定した model.build" in e for e in result["errors"]))

    def test_model_tier_value_must_be_a_tier(self):
        self.project_file("| model.build | `claude-sonnet-5` | 試し | 2026-12-03 |")
        code, result = self.resolve()
        self.assertEqual(code, 1)
        self.assertTrue(any("model.build" in e for e in result["errors"]))

    def test_model_tier_table_from_environment_extension(self):
        env_ext = """---
name: isdd-ext-acme-env
description: 環境情報
metadata:
  isdd-ext: environment
  version: "v0.1.0"
---

## モデルの等級
| エージェント | 上位 | 標準 | 軽量 |
|---|---|---|---|
| Codex | `acme-large` | `acme-medium` | `acme-small` |
"""
        self.add("isdd-ext-acme-env", env_ext)
        self.project_file("| model.research | `軽量` | 試し | 2026-12-03 |")
        code, out = self.run_settings()
        self.assertEqual(code, 0, out)
        self.assertIn("等級の読み替えの表（isdd-ext-acme-env v0.1.0。", out)
        self.assertIn("| Codex | acme-large | acme-medium | acme-small |", out)
        self.assertIn("| エージェント | 上位 | 標準 | 軽量 |\n|---|---|---|---|\n", out)
        self.add("isdd-ext-acme-env", env_ext.replace("| 軽量 |\n", "|\n").replace(" | `acme-small` |", " |"))
        code, result = self.resolve()
        self.assertTrue(any("モデルの等級" in e and "軽量" in e for e in result["errors"]))


if __name__ == "__main__":
    unittest.main()
