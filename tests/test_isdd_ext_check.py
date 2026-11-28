"""isdd_ext_check.py の単体テスト（規則: shared/references/extension-rules.md「追加スキルの書き方」）"""

import unittest
from pathlib import Path

from helpers import REPO, TempDirMixin, run_script, write

ENV_EXT = """
---
name: isdd-ext-proxy
description: >
  環境情報の追加スキル。
  isdd-spec と isdd-build が読む。
metadata:
  isdd-ext: environment
  version: "v0.1.0"
---

## 適用条件
無し
## 技術制約
依存は環境変数 `PKG_INDEX` の取得元から入れる
## 接続テストと調査のときにすること
無し
## 設計に反映すること
無し
## 実装とテストのときにすること
無し
## 出典と確認日
https://example.com/docs （2026-11-28）
"""

CONNECTOR_EXT = """
---
name: isdd-ext-crm
description: 連携先の知識
metadata:
  isdd-ext: connector
  system: crm
  version: "v1.0.0"
---

## 連携先
確認: 未確認
CRM
## 接続と認証
確認: 未確認
環境変数 `CRM_TOKEN`
## オペレーション
確認: 未確認
読み取り
## 制限
確認: 未確認
無し
## データ構造
確認: 未確認
無し
## ライブラリの候補
確認: 未確認
無し
## モック方式の推奨
確認: 未確認
固定レスポンスファイル
## 既知の癖
確認: 未確認
無し
## 出典と確認日
無し
"""


class IsddExtCheckTest(TempDirMixin, unittest.TestCase):
    def ext(self, name: str, content: str) -> Path:
        write(self.tmp, name + "/SKILL.md", content)
        return self.tmp / name

    def check(self, path: Path, *args: str):
        return run_script("isdd_ext_check.py", [str(path), *args])

    def test_valid_environment_and_connector_pass(self):
        for name, content in (("isdd-ext-proxy", ENV_EXT), ("isdd-ext-crm", CONNECTOR_EXT)):
            code, out = self.check(self.ext(name, content), "--public")
            self.assertEqual(code, 0, out)

    def test_missing_heading_fails(self):
        code, out = self.check(self.ext("isdd-ext-proxy", ENV_EXT.replace("## 設計に反映すること\n無し\n", "")))
        self.assertEqual(code, 1)
        self.assertIn("見出しが無い: ## 設計に反映すること", out)

    def test_name_and_prefix_rules(self):
        code, out = self.check(self.ext("my-proxy", ENV_EXT.replace("isdd-ext-proxy", "my-proxy")))
        self.assertEqual(code, 1)
        self.assertIn("isdd-ext- で始まっていない", out)
        code, out = self.check(self.ext("isdd-ext-other", ENV_EXT))
        self.assertEqual(code, 1)
        self.assertIn("name がフォルダ名と違う", out)

    def test_declaration_rules(self):
        code, out = self.check(self.ext("isdd-ext-crm", CONNECTOR_EXT.replace("  system: crm\n", "")))
        self.assertEqual(code, 1)
        self.assertIn("metadata.system", out)
        code, out = self.check(self.ext("isdd-ext-proxy", ENV_EXT.replace('  version: "v0.1.0"\n', "")))
        self.assertEqual(code, 1)
        self.assertIn("metadata.version が無い", out)

    def test_connector_section_without_confirmation_line_fails(self):
        text = CONNECTOR_EXT.replace("## 制限\n確認: 未確認\n", "## 制限\n")
        code, out = self.check(self.ext("isdd-ext-crm", text))
        self.assertEqual(code, 1)
        self.assertIn("節「制限」に「確認: 」の行が無い", out)

    def test_description_over_1024_bytes_fails(self):
        long_text = ENV_EXT.replace("  環境情報の追加スキル。\n", "  " + "あ" * 400 + "\n")
        code, out = self.check(self.ext("isdd-ext-proxy", long_text))
        self.assertEqual(code, 1)
        self.assertIn("1024 バイトを超えている", out)

    def test_env_value_in_any_file_fails_and_short_values_are_ignored(self):
        path = self.ext("isdd-ext-crm", CONNECTOR_EXT)
        write(path, "references/notes.md", "接続には s3cr3t-token-value を使う。ポートは 5432\n")
        write(self.tmp, ".env", "CRM_TOKEN=s3cr3t-token-value\nCRM_PORT=5432\n")
        code, out = self.check(path, "--env", str(self.tmp / ".env"))
        self.assertEqual(code, 1)
        self.assertIn("変数 CRM_TOKEN", out)
        self.assertNotIn("CRM_PORT", out)
        self.assertNotIn("s3cr3t-token-value", out)  # 出力に値を写さない

    def test_org_specific_values_warn_and_fail_only_when_public(self):
        text = ENV_EXT.replace("依存は環境変数 `PKG_INDEX` の取得元から入れる",
                               "依存は https://pkg.corp.example/simple から入れる。プロキシは 10.1.2.3")
        path = self.ext("isdd-ext-proxy", text)
        code, out = self.check(path)
        self.assertEqual(code, 0, out)
        self.assertIn("警告", out)
        code, out = self.check(path, "--public")
        self.assertEqual(code, 1)
        self.assertIn("公開する追加スキルに書けない", out)

    def test_url_in_source_section_is_allowed(self):
        code, out = self.check(self.ext("isdd-ext-proxy", ENV_EXT), "--public")
        self.assertEqual(code, 0, out)
        self.assertNotIn("URL", out)

    def test_sample_extension_in_repository_passes_as_public(self):
        code, out = self.check(REPO / "extensions" / "isdd-ext-zscaler", "--public")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
