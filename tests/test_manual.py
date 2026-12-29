"""利用マニュアル（docs/manual.md）が、スキルと規則文書の今の内容から遅れていないかを確かめる単体テスト。

確かめるのは形で分かることだけ（版、スキルの名前、設定の名前と値、マニュアルが引用している見出しや文言、リンク先、図の種類）。
説明の文が正しいかは確かめられないので、利用者に見える動きを変えたときは、人かエージェントがマニュアルを読み直す
（README の「マニュアルの更新」の節）。
"""

import importlib.util
import re
import sys
import unittest
from pathlib import Path
from typing import List, Tuple

from helpers import REPO, SCRIPTS

MANUAL = REPO / "docs" / "manual.md"
VERSION_RE = re.compile(r'^\s*version:\s*"?([^"\s]+)"?\s*$', re.MULTILINE)
MANUAL_VERSION_RE = re.compile(r"^このマニュアルはisdd (v[0-9]+\.[0-9]+\.[0-9]+)の内容です。$", re.MULTILINE)
MERMAID_RE = re.compile(r"```mermaid\n(.*?)```", re.DOTALL)
LINK_RE = re.compile(r"\]\(([^)#]+)(#[^)]*)?\)")
PATH_RE = re.compile(r"`((?:shared|skills|tools|tests|evals|extensions)/[^`\s]+)`")
# マニュアルで使ってよい図の種類（GitHub の表示で確かめたものだけ）
MERMAID_KINDS = ("flowchart", "sequenceDiagram")

# マニュアルが引用している見出しと文言と、その出どころ。
# 出どころの文言を変えたら、マニュアルの該当する所を直してから、この表を直す。
# マニュアルからその説明を消したら、この表の行も消す。
QUOTED: List[Tuple[str, str]] = [
    ("運用の報告", "skills/isdd-operations/SKILL.md"),
    ("### 依頼ときっかけ", "skills/isdd-operations/SKILL.md"),
    ("### 分かったこと", "skills/isdd-operations/SKILL.md"),
    ("### 要件とコードの場所", "skills/isdd-operations/SKILL.md"),
    ("### 次にすること", "skills/isdd-operations/SKILL.md"),
    ("### 未確認のこと", "skills/isdd-operations/SKILL.md"),
    ("直接実行できないようにする設定を作りますか", "skills/isdd-operations/SKILL.md"),
    ("### 確認のお願い: データベースを読む SQL", "skills/isdd-operations/SKILL.md"),
    ("何を読むか", "skills/isdd-operations/SKILL.md"),
    ("なぜ読むか", "skills/isdd-operations/SKILL.md"),
    ("SQL と今回の値", "skills/isdd-operations/SKILL.md"),
    ("守る仕組み", "skills/isdd-operations/SKILL.md"),
    ("残ること", "skills/isdd-operations/SKILL.md"),
    ("scripts/isdd/ops_targets.json", "skills/isdd-operations/SKILL.md"),
    ("url_env", "skills/isdd-operations/SKILL.md"),
    ("scripts/isdd/ops_sql_templates.json", "shared/scripts/ops_db.py"),
    ("evidence/", "skills/isdd-operations/SKILL.md"),
    ("report.md", "skills/isdd-operations/SKILL.md"),
    ("runbook.json", "skills/isdd-operations/SKILL.md"),
    ("runbook-staging-1.xlsx", "skills/isdd-operations/SKILL.md"),
    ("runbook-staging-2.xlsx", "skills/isdd-operations/SKILL.md"),
    ("runbook-production.xlsx", "skills/isdd-operations/SKILL.md"),
    (".history/ops_metrics.csv", "shared/references/ops-periodic.md"),
    ("見積もれない", "shared/scripts/ops_collect.py"),
    ("取れない", "shared/scripts/ops_collect.py"),
    ("実行コマンド", "shared/scripts/ops_runbook.py"),
    ("実行記録", "shared/scripts/ops_runbook.py"),
    ("期待する結果", "shared/scripts/ops_runbook.py"),
    ("切り戻し範囲", "shared/scripts/ops_runbook.py"),
    ("切り戻し No.", "shared/scripts/ops_runbook.py"),
    ("切り戻しコマンド", "shared/scripts/ops_runbook.py"),
    ("切り戻しの実行記録", "shared/scripts/ops_runbook.py"),
    ("切り戻しの期待する結果", "shared/scripts/ops_runbook.py"),
    ("何も変えません。", "shared/scripts/ops_runbook.py"),
    ("作業開始予定時刻", "shared/scripts/ops_runbook.py"),
    ("監督者", "shared/scripts/ops_runbook.py"),
    ("### 要約", "skills/isdd-spec/SKILL.md"),
    ("### 自分で決めた項目（1-2 の表）", "skills/isdd-spec/SKILL.md"),
    ("### 答えをもらえていないこと", "skills/isdd-spec/SKILL.md"),
    ("### お願い", "skills/isdd-spec/SKILL.md"),
    ("review_prompts.md", "skills/isdd-spec/SKILL.md"),
    ("review_prompts.md", "skills/isdd-reverse-engineering/SKILL.md"),
    ("design_carryover.md", "shared/references/spec-requirements.md"),
    ("承認済", "shared/references/requirements-chapters.md"),
    ("未確認", "shared/references/requirements-chapters.md"),
    ("全文を出して", "shared/scripts/rq_integrity_checker.py"),
    ("3 は空行をエラーにする", "shared/scripts/rq_integrity_checker.py"),
    ("このコードは使わずに新しく作る", "skills/isdd-spec/SKILL.md"),
    ("設計まで", "skills/isdd-spec/SKILL.md"),
    ("design_decisions.md", "skills/isdd-spec/SKILL.md"),
    ("tasks.md", "skills/isdd-spec/SKILL.md"),
    ("change_requirements.md", "skills/isdd-spec/SKILL.md"),
    ("docs/active_change", "skills/isdd-spec/SKILL.md"),
    ("## 確認の記録", "shared/references/requirements-chapters.md"),
    ("- [ ]", "shared/references/requirements-chapters.md"),
    ("### 4-5. 画面一覧", "shared/references/requirements-chapters.md"),
    ("bug_report.md", "shared/references/spec-bugfix.md"),
    ("実装の不具合", "shared/references/spec-bugfix.md"),
    ("要件の誤り", "shared/references/spec-bugfix.md"),
    ("要件の欠け", "shared/references/spec-bugfix.md"),
    (".env.example", "shared/references/spec-external.md"),
    ("未整合ゼロです", "skills/isdd-build/SKILL.md"),
    ("未整合が残っています", "skills/isdd-build/SKILL.md"),
    ("### 変えたもの", "skills/isdd-build/SKILL.md"),
    ("### チェッカーの結果", "skills/isdd-build/SKILL.md"),
    ("### 未マッピング一覧", "skills/isdd-build/SKILL.md"),
    ("### 要件ごとの実装済み判定", "skills/isdd-build/SKILL.md"),
    ("### 動かして確かめること", "skills/isdd-build/SKILL.md"),
    ("### 決めてほしいこと", "skills/isdd-build/SKILL.md"),
    ("docs/proposals.md", "shared/references/build-review.md"),
    ("docs/trace_map.md", "shared/references/trace-map-rules.md"),
    ("docs/isdd_settings.md", "shared/references/extension-rules.md"),
    ("isdd-ext-", "shared/references/extension-rules.md"),
    ("scripts/isdd/", "skills/isdd-setup/SKILL.md"),
    ("認証情報の無い複製で回した記録", "shared/scripts/acceptance_checker.py"),
    ("tree-sitter を使うかの決定が記録されていない", "shared/scripts/trace_map_checker.py"),
    ("依存の規則が書き換えられています", "shared/scripts/dependency_checker.py"),
    ("check.sh", "skills/isdd-setup/SKILL.md"),
    ("## 7. テスト用利用シナリオ", "shared/references/requirements-chapters.md"),
    ("テスト手順", "shared/references/requirements-chapters.md"),
    ("期待される結果", "shared/references/requirements-chapters.md"),
    ("画面イメージ", "shared/references/requirements-chapters.md"),
    ("notfolder/isdd-extensions", "README.md"),
    ("isdd-ext-gitlab", "README.md"),
    ("isdd-ext-github", "README.md"),
    ("isdd-ext-redmine-git", "README.md"),
]


def squeeze(text: str) -> str:
    """半角の空白と、見出しの記号を除く。マニュアルは和文と英数字のあいだに空白を入れず、見出しを表の中で引用するため"""
    return re.sub(r"^#+", "", text.replace(" ", ""), flags=re.MULTILINE)


def body_settings() -> List[dict]:
    """isdd 本体が決めている設定の一覧（shared/scripts/isdd_settings.py の BODY_SETTINGS）"""
    spec = importlib.util.spec_from_file_location("isdd_settings_for_manual", str(SCRIPTS / "isdd_settings.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BODY_SETTINGS


class ManualTest(unittest.TestCase):
    def setUp(self):
        self.text = MANUAL.read_text(encoding="utf-8")
        self.squeezed = squeeze(self.text)

    def test_version_matches_the_skills(self):
        skill = (REPO / "skills" / "isdd-spec" / "SKILL.md").read_text(encoding="utf-8")
        version = VERSION_RE.search(skill).group(1)
        match = MANUAL_VERSION_RE.search(self.text)
        self.assertIsNotNone(match, "docs/manual.md の先頭に「このマニュアルはisdd vX.Y.Zの内容です。」の行が無い")
        self.assertEqual(
            match.group(1), version,
            "docs/manual.md の版がスキルの版と違う。変更履歴を見てマニュアルを読み直してから、版の行を直す")

    def test_every_skill_is_explained(self):
        skills = sorted(p.name for p in (REPO / "skills").iterdir() if (p / "SKILL.md").is_file())
        missing = [name for name in skills if "`%s`" % name not in self.text]
        self.assertEqual(missing, [], "docs/manual.md の 4 章のスキルの表に無いスキル: %s" % missing)

    def test_every_setting_and_choice_is_explained(self):
        problems = []
        for setting in body_settings():
            if "`%s`" % setting["name"] not in self.text:
                problems.append("設定の名前 %s" % setting["name"])
            for choice in setting["choices"] or []:
                if "`%s`" % choice not in self.text:
                    problems.append("%s の値 %s" % (setting["name"], choice))
            default = setting["default"]
            if default and "`%s`" % default not in self.text:
                problems.append("%s の初めの値 %s" % (setting["name"], default))
        self.assertEqual(problems, [], "docs/manual.md の 10 章の設定の表に無いもの: %s" % problems)

    def test_quoted_phrases_still_exist_in_their_sources(self):
        problems = []
        for phrase, source in QUOTED:
            key = squeeze(phrase)
            if key not in self.squeezed:
                problems.append("docs/manual.md に「%s」が無い（説明を消したなら QUOTED の行も消す）" % phrase)
            if key not in squeeze((REPO / source).read_text(encoding="utf-8")):
                problems.append("%s に「%s」が無い（文言が変わった。docs/manual.md を直してから QUOTED を直す）" % (source, phrase))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_review_prompts_match_checker_output(self):
        """マニュアルに載せた点検のプロンプトが、rq_integrity_checker.py が出す文と同じ（片方だけ直すと落ちる）"""
        sys.path.insert(0, str(REPO / "shared" / "scripts"))
        try:
            from rq_integrity_checker import review_prompts
        finally:
            sys.path.pop(0)
        named, fixed = ".history/[日付]-[作業の名前]/review_instructions.md", ".history/review_instructions.md"
        missing = ["%s: %s" % (flow, line) for flow, path in (("new", named), ("change", named), ("reverse", fixed))
                   for line in review_prompts(flow, path) if squeeze(line) not in self.squeezed]
        self.assertEqual(missing, [], "docs/manual.md に無い点検のプロンプトの行:\n" + "\n".join(missing))

    def test_links_and_paths_exist(self):
        problems = []
        for match in LINK_RE.finditer(self.text):
            target = match.group(1)
            if "://" not in target and not (MANUAL.parent / target).exists():
                problems.append("リンク先が無い: %s" % target)
        for match in PATH_RE.finditer(self.text):
            if not (REPO / match.group(1)).exists():
                problems.append("ファイルが無い: %s" % match.group(1))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_diagrams_are_mermaid_of_known_kinds(self):
        blocks = MERMAID_RE.findall(self.text)
        self.assertGreaterEqual(len(blocks), 3, "図が mermaid で書かれていない")
        for block in blocks:
            first = block.strip().splitlines()[0].split()[0]
            self.assertIn(first, MERMAID_KINDS, "GitHub の表示で確かめていない図の種類: %s" % first)
            self.assertNotIn("\\n", block, "図の中の改行は \\n ではなく <br> で書く")


if __name__ == "__main__":
    unittest.main()
