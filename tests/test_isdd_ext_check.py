"""isdd_ext_check.py の単体テスト（規則: shared/references/extension-authoring.md「追加スキルの書き方」）"""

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

    def test_optional_operations_heading_in_environment_passes(self):
        text = ENV_EXT + "## 運用の情報の取り方\n- アプリのログ: 接続先 `web1` の `docker-logs`\n"
        code, out = self.check(self.ext("isdd-ext-proxy", text), "--public")
        self.assertEqual(code, 0, out)

    def test_operations_db_profile_section_names_a_json_in_the_folder(self):
        text = ENV_EXT + "## 運用の DB の設定\n- Oracle: `references/ops_db_profile.json`\n"
        path = self.ext("isdd-ext-proxy", text)
        code, out = self.check(path)
        self.assertEqual(code, 1)
        self.assertIn("references/ops_db_profile.json が、追加スキルのフォルダの中に無い", out)
        write(self.tmp, "isdd-ext-proxy/references/ops_db_profile.json", '["oracle"]')
        code, out = self.check(path)
        self.assertEqual(code, 1)
        self.assertIn("の形の JSON にする", out)
        write(self.tmp, "isdd-ext-proxy/references/ops_db_profile.json", '{"oracle": {"label": "Oracle"}}')
        code, out = self.check(path, "--public")
        self.assertEqual(code, 0, out)
        code, out = self.check(self.ext("isdd-ext-proxy", ENV_EXT + "## 運用の DB の設定\nOracle を使う\n"))
        self.assertEqual(code, 1)
        self.assertIn("--profile に渡す JSON のファイルを", out)
        code, out = self.check(self.ext("isdd-ext-proxy", ENV_EXT + "## 運用の DB の設定\n- `../outside.json`\n"))
        self.assertEqual(code, 1)
        self.assertIn("追加スキルのフォルダの中に無い", out)

    def test_operations_headings_only_in_their_kind(self):
        text = ENV_EXT + "## 運用の調査のときにすること\n構成変更の issue を探す\n"
        code, out = self.check(self.ext("isdd-ext-proxy", text))
        self.assertEqual(code, 1)
        self.assertIn("「## 運用の調査のときにすること」は workflow の追加スキルにだけ書く", out)
        for heading in ("運用の情報の取り方", "運用の DB の設定"):
            text = CONNECTOR_EXT + "## %s\n確認: 未確認\n" % heading
            code, out = self.check(self.ext("isdd-ext-crm", text))
            self.assertEqual(code, 1)
            self.assertIn("「## %s」は environment の追加スキルにだけ書く" % heading, out)

    def test_operations_heading_in_workflow_passes(self):
        text = ENV_EXT.replace("isdd-ext: environment", "isdd-ext: workflow\n  service: gitlab")
        text += "".join("## %s\n無し\n" % h for h in (
            "設定値", "作業を始めるときにすること", "途中から再開するときにすること", "確認を受けたときにすること",
            "実装のときにすること", "実装後レビューのあとにすること", "してはいけないこと"))
        text += "## 運用の調査のときにすること\n構成変更の issue を探し、無ければ作る。報告を書き、手順書を添付する。\n"
        code, out = self.check(self.ext("isdd-ext-proxy", text), "--public")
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

    def test_connector_with_project_trace_fails(self):
        text = CONNECTOR_EXT.replace("## 出典と確認日\n無し\n", "## 出典と確認日\n- 整合確認: 登録日時の列は整合確認で文字列と判定された\n")
        code, out = self.check(self.ext("isdd-ext-crm", text))
        self.assertEqual(code, 1)
        self.assertIn("整合確認の経緯", out)
        text = CONNECTOR_EXT.replace("## 既知の癖\n確認: 未確認\n無し\n", "## 既知の癖\n確認: 未確認\nRQ-DT-CUSTOMER の電話番号は無い\n")
        code, out = self.check(self.ext("isdd-ext-crm", text))
        self.assertEqual(code, 1)
        text = CONNECTOR_EXT.replace("## 既知の癖\n確認: 未確認\n無し\n", "## 既知の癖\n確認: 未確認\n登録日時の列は ISO 8601 の文字列で、日時型としては読めない\n")
        code, out = self.check(self.ext("isdd-ext-crm", text))
        self.assertEqual(code, 0, out)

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

    def test_sample_extensions_in_repository_pass_as_public(self):
        samples = sorted((REPO / "extensions").glob("isdd-ext-*"))
        self.assertEqual(len(samples), 2)  # 作業の決まりの見本 3 つは notfolder/isdd-extensions へ移した
        for sample in samples:
            code, out = self.check(sample, "--public")
            self.assertEqual(code, 0, out)

    def test_example_domain_url_is_not_org_specific(self):
        text = ENV_EXT.replace("依存は環境変数 `PKG_INDEX` の取得元から入れる", "例: https://gitlab.example.com/group/repo")
        code, out = self.check(self.ext("isdd-ext-proxy", text), "--public")
        self.assertEqual(code, 0, out)

    def test_workflow_needs_service_and_headings(self):
        text = ENV_EXT.replace("isdd-ext: environment", "isdd-ext: workflow")
        code, out = self.check(self.ext("isdd-ext-proxy", text))
        self.assertEqual(code, 1)
        self.assertIn("metadata.service", out)
        self.assertIn("見出しが無い: ## 作業を始めるときにすること", out)

    def test_setting_name_must_have_skill_prefix(self):
        text = ENV_EXT.replace("## 適用条件\n無し", "## 適用条件\n無し\n## 設定値\n| 設定名 | 選べる値 | 既定値 | 内容 |\n|---|---|---|---|\n| `index_url` | URL | なし（必須） | 取得元 |\n")
        code, out = self.check(self.ext("isdd-ext-proxy", text))
        self.assertEqual(code, 1)
        self.assertIn("proxy.[項目]", out)
        ok = text.replace("`index_url`", "`proxy.index_url`")
        code, out = self.check(self.ext("isdd-ext-proxy", ok))
        self.assertEqual(code, 0, out)

    def test_setting_default_must_use_fixed_words(self):
        text = ENV_EXT.replace("## 適用条件\n無し", "## 適用条件\n無し\n## 設定値\n| 設定名 | 選べる値 | 既定値 | 内容 |\n|---|---|---|---|\n| `proxy.mode` | `a` / `b` | 空 | 方式 |\n")
        code, out = self.check(self.ext("isdd-ext-proxy", text))
        self.assertEqual(code, 1)
        self.assertIn("既定値の書き方", out)

    def test_settings_fixed_column_and_self_parent(self):
        text = """
        ---
        name: isdd-ext-acme-settings
        description: 組織の設定
        metadata:
          isdd-ext: settings
          parent: isdd-ext-acme-settings
          version: "v0.1.0"
        ---

        ## 対象の組織
        全社
        ## 設定値
        | 設定名 | 値 | 固定 | 理由 |
        |---|---|---|---|
        | `reader` | `非IT技術者` | たぶん | 業務の担当者が使う |
        ## 用語集
        無し
        ## 変更の記録
        無し
        """
        code, out = self.check(self.ext("isdd-ext-acme-settings", text))
        self.assertEqual(code, 1)
        self.assertIn("parent が自分", out)
        self.assertIn("固定は「はい」か「いいえ」", out)

    def test_model_tier_table_only_in_environment_with_tier_columns(self):
        table = "## モデルの等級\n| エージェント | 上位 | 標準 | 軽量 |\n|---|---|---|---|\n| Codex | `a` | `b` | `c` |\n"
        code, out = self.check(self.ext("isdd-ext-proxy", ENV_EXT.replace("## 出典と確認日", table + "## 出典と確認日")))
        self.assertEqual(code, 0, out)
        broken = table.replace(" 軽量 |", "").replace(" `c` |", "")
        code, out = self.check(self.ext("isdd-ext-proxy", ENV_EXT.replace("## 出典と確認日", broken + "## 出典と確認日")))
        self.assertEqual(code, 1)
        self.assertIn("「## モデルの等級」の表は エージェント | 上位 | 標準 | 軽量 の列", out)
        code, out = self.check(self.ext("isdd-ext-crm", CONNECTOR_EXT.replace("## 出典と確認日", table + "## 出典と確認日")))
        self.assertEqual(code, 1)
        self.assertIn("environment の追加スキルにだけ書く", out)


if __name__ == "__main__":
    unittest.main()
