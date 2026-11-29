"""isdd_ext_list.py の単体テスト（規則: shared/references/extension-rules.md）"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import SCRIPTS, TempDirMixin, write

ENV_EXT = """
---
name: isdd-ext-proxy
description: >
  環境情報の追加スキル
metadata:
  isdd-ext: environment
  version: "v0.1.0"
---

# 本文
"""

CONNECTOR_EXT = """
---
name: isdd-ext-crm
description: 連携先の知識
metadata:
  isdd-ext: connector
  system: crm
  version: "v1.2.0"
---
"""


class IsddExtListTest(TempDirMixin, unittest.TestCase):
    def run_list(self, extra_env=None, cwd=None):
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        env = dict(os.environ)
        env.update({"HOME": str(home), "USERPROFILE": str(home)})
        env.pop("ISDD_EXT_PATH", None)
        env.pop("ISDD_EXT_NO_USER", None)
        env.update(extra_env or {})
        proc = subprocess.run([sys.executable, str(SCRIPTS / "isdd_ext_list.py"), "--json"],
                              cwd=str(cwd or self.project()), capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def project(self) -> Path:
        path = self.tmp / "project"
        path.mkdir(exist_ok=True)
        return path

    def test_no_extension_is_not_an_error(self):
        result = self.run_list()
        self.assertEqual(result["extensions"], [])
        self.assertEqual(result["invalid"], [])

    def test_project_extension_is_found_with_kind_and_version(self):
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        write(self.project(), ".agents/skills/isdd-ext-crm/SKILL.md", CONNECTOR_EXT)
        found = {e["name"]: e for e in self.run_list()["extensions"]}
        self.assertEqual(found["isdd-ext-proxy"]["kind"], "environment")
        self.assertEqual(found["isdd-ext-proxy"]["version"], "v0.1.0")
        self.assertEqual(found["isdd-ext-crm"]["kind"], "connector")
        self.assertEqual(found["isdd-ext-crm"]["system"], "crm")

    def test_skills_without_prefix_or_declaration_are_ignored_or_reported(self):
        write(self.project(), ".agents/skills/isdd-spec/SKILL.md", "---\nname: isdd-spec\n---\n")
        write(self.project(), ".agents/skills/isdd-ext-nodecl/SKILL.md", "---\nname: isdd-ext-nodecl\ndescription: x\n---\n")
        result = self.run_list()
        self.assertEqual(result["extensions"], [])
        self.assertEqual([i["name"] for i in result["invalid"]], ["isdd-ext-nodecl"])

    def test_name_must_match_directory(self):
        write(self.project(), ".agents/skills/isdd-ext-other/SKILL.md", ENV_EXT)
        result = self.run_list()
        self.assertEqual(result["extensions"], [])
        self.assertIn("フォルダ名と違う", result["invalid"][0]["reason"])

    def test_connector_requires_system(self):
        write(self.project(), ".agents/skills/isdd-ext-crm/SKILL.md", CONNECTOR_EXT.replace("  system: crm\n", ""))
        result = self.run_list()
        self.assertEqual(result["extensions"], [])
        self.assertIn("metadata.system", result["invalid"][0]["reason"])

    def test_repository_root_is_searched_from_subdirectory(self):
        (self.project() / ".git").mkdir()
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        sub = self.project() / "apps" / "web"
        sub.mkdir(parents=True)
        found = [e["name"] for e in self.run_list(cwd=sub)["extensions"]]
        self.assertEqual(found, ["isdd-ext-proxy"])

    def test_nearer_folder_takes_precedence_inside_repository(self):
        (self.project() / ".git").write_text("gitdir: ../elsewhere\n", encoding="utf-8")  # worktree の形
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT.replace("v0.1.0", "v9.9.9"))
        sub = self.project() / "apps"
        write(sub, ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        result = self.run_list(cwd=sub)
        self.assertEqual([e["version"] for e in result["extensions"]], ["v0.1.0"])
        self.assertEqual(len(result["shadowed"]), 1)

    def test_parent_is_not_searched_outside_repository(self):
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        sub = self.project() / "apps"
        sub.mkdir()
        self.assertEqual(self.run_list(cwd=sub)["extensions"], [])

    def test_project_takes_precedence_over_user_scope(self):
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        write(self.tmp / "home", ".claude/skills/isdd-ext-proxy/SKILL.md", ENV_EXT.replace("v0.1.0", "v9.9.9"))
        result = self.run_list()
        self.assertEqual([e["version"] for e in result["extensions"]], ["v0.1.0"])
        self.assertEqual(len(result["shadowed"]), 1)

    def test_user_scope_is_found_and_can_be_disabled(self):
        write(self.tmp / "home", ".claude/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        self.assertEqual(len(self.run_list()["extensions"]), 1)
        self.assertEqual(self.run_list({"ISDD_EXT_NO_USER": "1"})["extensions"], [])

    def test_extra_path_is_searched_first(self):
        write(self.tmp, "shared-ext/isdd-ext-proxy/SKILL.md", ENV_EXT.replace("v0.1.0", "v2.0.0"))
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        result = self.run_list({"ISDD_EXT_PATH": str(self.tmp / "shared-ext")})
        self.assertEqual([e["version"] for e in result["extensions"]], ["v2.0.0"])

    def test_symlinked_skill_root_is_not_counted_twice(self):
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        (self.project() / ".claude").mkdir()
        os.symlink(self.project() / ".agents" / "skills", self.project() / ".claude" / "skills")
        result = self.run_list()
        self.assertEqual(len(result["extensions"]), 1)
        self.assertEqual(result["shadowed"], [])

    def test_sample_extension_in_repository_is_valid(self):
        repo = Path(__file__).resolve().parent.parent
        result = self.run_list({"ISDD_EXT_PATH": str(repo / "extensions"), "ISDD_EXT_NO_USER": "1"})
        self.assertEqual(sorted(e["name"] for e in result["extensions"]),
                         ["isdd-ext-example-sales-settings", "isdd-ext-example-settings"])
        self.assertEqual(result["invalid"], [])

    def installed(self, *source_lines):
        """gh skill install が出どころを書き足した形の追加スキルを、ホームに置く。"""
        extra = "".join("\n  " + line for line in source_lines)
        text = ENV_EXT.replace('  version: "v0.1.0"', '  version: "v0.1.0"' + extra)
        write(self.tmp / "home", ".claude/skills/isdd-ext-proxy/SKILL.md", text)
        return self.run_list()

    def test_github_install_from_skill_layout_is_not_stale(self):
        for path in ("skills/isdd-ext-proxy", "tools/skills/isdd-ext-proxy", "skills/acme/isdd-ext-proxy",
                     "isdd-ext-proxy"):
            with self.subTest(path=path):
                result = self.installed("github-repo: https://github.com/acme/ext", "github-path: " + path)
                self.assertEqual(len(result["extensions"]), 1)
                self.assertEqual(result["stale"], [])

    def test_github_install_outside_skill_layout_is_stale(self):
        result = self.installed("github-repo: https://github.com/acme/ext", "github-path: extensions/isdd-ext-proxy")
        self.assertEqual(len(result["extensions"]), 1)  # 使うのはやめない
        self.assertEqual(len(result["stale"]), 1)
        self.assertIn("gh skill update", result["stale"][0]["reason"])

    def test_local_install_with_same_version_is_not_stale(self):
        write(self.tmp, "src/isdd-ext-proxy/SKILL.md", ENV_EXT)
        result = self.installed("local-path: " + str(self.tmp / "src" / "isdd-ext-proxy"))
        self.assertEqual(result["stale"], [])

    def test_local_install_with_different_version_is_stale(self):
        write(self.tmp, "src/isdd-ext-proxy/SKILL.md", ENV_EXT.replace("v0.1.0", "v0.2.0"))
        result = self.installed("local-path: " + str(self.tmp / "src" / "isdd-ext-proxy"))
        self.assertEqual(len(result["stale"]), 1)
        self.assertIn("v0.2.0", result["stale"][0]["reason"])
        self.assertIn("--from-local --force", result["stale"][0]["reason"])

    def test_local_install_with_missing_source_is_stale(self):
        result = self.installed("local-path: " + str(self.tmp / "gone" / "isdd-ext-proxy"))
        self.assertEqual(len(result["stale"]), 1)

    def test_extension_without_source_record_is_not_stale(self):
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", ENV_EXT)
        result = self.run_list()
        self.assertEqual(len(result["extensions"]), 1)
        self.assertEqual(result["stale"], [])

    def test_workflow_needs_service(self):
        text = ENV_EXT.replace("isdd-ext: environment", "isdd-ext: workflow")
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", text)
        result = self.run_list()
        self.assertEqual(result["extensions"], [])
        self.assertIn("metadata.service", result["invalid"][0]["reason"])

    def test_settings_parent_is_listed(self):
        text = ENV_EXT.replace("isdd-ext: environment", "isdd-ext: settings\n  parent: isdd-ext-top")
        write(self.project(), ".agents/skills/isdd-ext-proxy/SKILL.md", text)
        result = self.run_list()
        self.assertEqual(result["extensions"][0]["kind"], "settings")
        self.assertEqual(result["extensions"][0]["parent"], "isdd-ext-top")


if __name__ == "__main__":
    unittest.main()
