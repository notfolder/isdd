"""最終報告のひな形の単体テスト。

ひな形とその使い方は、isdd-build と isdd-spec の SKILL.md の「報告と引き渡し」に同じものを置く
（別の参照文書に置くと、開かずに報告を書く回が多いため）。2 本が 1 字も違わないことと、
acceptance_checker.py が出す「最終報告に貼る部分」の見出しと表がひな形にあることを確かめる。
"""

import re
import tempfile
import unittest
from pathlib import Path

import test_acceptance_checker as acceptance
from helpers import REPO, run_script, write

SKILLS = ("isdd-build", "isdd-spec")
START = "- ひな形に無い見出しや節を足さない。"


def template_block(skill):
    """SKILL.md の「報告と引き渡し」の、使い方の箇条書きからひな形の閉じの ``` まで"""
    text = (REPO / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    section = text.split("\n## 報告と引き渡し\n", 1)[1]
    start = section.index(START)
    opening = section.index("```markdown\n", start)
    closing = section.index("\n```\n", opening)
    return section[start:closing + len("\n```\n")]


def checker_report_part():
    """未マッピングが無く、受け入れ判定がすべて合格のときの「最終報告に貼る部分」"""
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        write(root, "docs/requirements.md", acceptance.REQ)
        write(root, "docs/detail_design.md", acceptance.REPORT_DESIGN)
        write(root, "docs/trace_map.md", acceptance.REPORT_MAP)
        write(root, "e2e/test_order.py", "def test_create_order():\n    pass\n")
        write(root, "e2e/test_perf.py", "def test_response():\n    pass\n")
        write(root, "src/order.py", "def create():\n    pass\n")
        write(root, "e2e/results/e2e.xml", acceptance.junit(acceptance.ALL_PASS))
        _, out = run_script("acceptance_checker.py",
                            ["docs/requirements.md", "docs/detail_design.md", "docs/trace_map.md",
                             "--junit", "e2e/results/*.xml", "--tests", "e2e", "--src", "src", "--strict"],
                            cwd=root)
    return out.split("最終報告に貼る部分", 1)[1]


class FinalReportTemplateTest(unittest.TestCase):
    # 2 本の SKILL.md の使い方とひな形が 1 字も違わない（片方だけ直して食い違うのを防ぐ）
    def test_template_is_identical_in_both_skills(self):
        build, spec = (template_block(skill) for skill in SKILLS)
        self.assertIn("### 未マッピング一覧", build)
        self.assertEqual(build, spec)

    # チェッカーが出す見出し・表の行・作りすぎの件数が、ひな形にそのままある。件数の判定の行は数を N にして比べる
    def test_checker_report_part_matches_template(self):
        template = template_block("isdd-build")
        part = checker_report_part()
        lines = [line for line in part.splitlines()
                 if line.startswith(("###", "|")) or line.startswith("要件なし（作りすぎ）")]
        self.assertGreaterEqual(len(lines), 6, part)
        for line in lines:
            self.assertIn(line, template)
        judged = re.search(r"^\d+ 件すべて合格$", part, re.M)
        self.assertIsNotNone(judged, part)
        self.assertIn("N 件すべて合格", template)

    # ひな形を SKILL.md へ移したので、参照文書に同じひな形を残さない
    def test_reference_document_has_no_template_copy(self):
        text = (REPO / "shared" / "references" / "final-report.md").read_text(encoding="utf-8")
        self.assertNotIn("```markdown", text)


if __name__ == "__main__":
    unittest.main()
