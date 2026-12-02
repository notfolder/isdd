"""規則文書どうしの参照の単体テスト。

各スキルの SKILL.md と、そのスキルに複製される参照文書（shared/manifest.json）が名前で指す参照文書は、
同じスキルに複製されているか、直前に「isdd-spec の」のようにどのスキルの文書かを書いてあること。
ファイル名に続けて「節の名前」を書いた参照は、その文書の見出しにあること。
"""

import json
import re
import unittest
from pathlib import Path

from helpers import REPO

REFERENCES = REPO / "shared" / "references"
FILE_RE = re.compile(r"([a-z][a-z\-]*\.md)")
# 別のスキルの文書を指すときの書き方（例: 「isdd-spec の spec-design.md」「isdd-spec では spec-design.md」）
OTHER_SKILL_RE = re.compile(r"isdd-[a-z\-]+`? ?(の|では) ?`?(references/)?$")
SECTION_RE = re.compile(r"([a-z][a-z\-]*\.md)`?\s*の?「([^」]{2,40})」")


def load_manifest():
    return json.loads((REPO / "shared" / "manifest.json").read_text(encoding="utf-8"))["skills"]


def headings(path: Path):
    return [re.sub(r"^#+\s*", "", line).strip()
            for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("#")]


class ReferenceLinksTest(unittest.TestCase):
    def setUp(self):
        self.manifest = load_manifest()
        self.names = {p.name for p in REFERENCES.glob("*.md")}

    def documents(self, skill):
        """そのスキルで読まれる文書の {名前: 本文}"""
        docs = {"SKILL.md": (REPO / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")}
        for name in self.manifest[skill].get("references", []):
            docs[name] = (REFERENCES / name).read_text(encoding="utf-8")
        return docs

    def test_referenced_documents_are_copied_to_the_skill(self):
        problems = []
        for skill, entry in self.manifest.items():
            copied = set(entry.get("references", []))
            for doc, text in self.documents(skill).items():
                for number, line in enumerate(text.splitlines(), 1):
                    for match in FILE_RE.finditer(line):
                        target = match.group(1)
                        if target not in self.names or target == doc or target in copied:
                            continue
                        if OTHER_SKILL_RE.search(line[:match.start()]):
                            continue
                        problems.append("%s: %s:%d が %s を指すが、このスキルに複製されない" % (skill, doc, number, target))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_reference_document_is_copied_somewhere(self):
        copied = {name for entry in self.manifest.values() for name in entry.get("references", [])}
        self.assertEqual(sorted(self.names - copied), [])

    def test_referenced_sections_exist(self):
        heads = {name: headings(REFERENCES / name) for name in self.names}
        texts = {name: (REFERENCES / name).read_text(encoding="utf-8") for name in self.names}
        for skill in self.manifest:
            texts[skill + "/SKILL.md"] = (REPO / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        problems = []
        for doc, text in texts.items():
            for target, section in SECTION_RE.findall(text):
                if target in heads and not any(section in h or h in section for h in heads[target]):
                    problems.append("%s が %s「%s」を指すが、その見出しが無い" % (doc, target, section))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
