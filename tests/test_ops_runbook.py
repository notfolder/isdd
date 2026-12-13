"""ops_runbook.py のテスト。

規則の出どころ: `.history/2026-12-13-変更要件-点検の手順ほか4件.md` の「変更 4 の書き直し」（4-15〜4-20）と、
「依頼に無く自分で決めた項目」の表の 76〜79 番。
作った xlsx は、スクリプトの読み方に頼らず、このテストの中で zipfile と XML で読み直して確かめる。
"""

import copy
import io
import json
import re
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from helpers import TempDirMixin, run_script

SCRIPT = "ops_runbook.py"
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
M = "{%s}" % NS
FORWARD = ["大項目", "No.", "説明", "実行コマンド", "実行記録", "時刻", "期待する結果"]
ROLLBACK = ["切り戻し範囲", "切り戻し No.", "切り戻しの説明", "切り戻しコマンド", "切り戻しの実行記録", "切り戻しの時刻",
            "切り戻しの期待する結果"]


def step(kind: str, command: str, expect: str = "", purpose: str = "設定の状態を確かめる", effect: str = "設定の行が表示される") -> Dict[str, str]:
    return {"種類": kind, "目的": purpose, "効果": effect, "コマンド": command, "期待する結果": expect}


RUNBOOK: Dict[str, Any] = {
    "表紙": {"作業内容": "アプリの上限の変更", "作業開始予定時刻": "10:00", "作業終了予定時刻": "11:00", "作業者": "", "監督者": ""},
    "変数": [
        {"名前": "対象ディレクトリ", "本番": "/srv/app", "検証": "/srv/app-stg"},
        {"名前": "上限", "本番": "20", "検証": "15"},
    ],
    "大項目": [
        {"名前": "事前の確認",
         "手順": [step("確認", "cd {{対象ディレクトリ}}", "（プロンプトだけが表示される）")],
         "切り戻し": "なし"},
        {"名前": "上限の変更",
         "手順": [
             step("変更", "sed -i \"s/max=.*/max={{上限}}/\" {{対象ディレクトリ}}/app.conf", "", "上限を上げる", "設定ファイルの上限が変わる"),
             step("確認", "=grep max app.conf", "max={{上限}}"),
         ],
         "切り戻し": [
             step("準備", "ls {{対象ディレクトリ}}/app.conf.bak", "", "控えがあることを見る", "控えのファイルの名前が表示される"),
             step("変更", "cp {{対象ディレクトリ}}/app.conf.bak {{対象ディレクトリ}}/app.conf", "", "控えから設定を戻す", "設定ファイルが変える前に戻る"),
             step("確認", "grep max {{対象ディレクトリ}}/app.conf", "max=10"),
         ]},
        {"名前": "古い記録の削除",
         "手順": [step("変更", "rm /var/log/app/old.log", "", "古い記録を消す", "古い記録のファイルが無くなる"),
                  step("確認", "ls /var/log/app | grep -c old.log", "0")],
         "切り戻し": {"種類": "戻せない", "控えから戻す手順": [
             step("変更", "cp /backup/old.log /var/log/app/", "", "控えから記録を戻す", "記録のファイルが戻る"),
             step("確認", "ls /var/log/app | grep -c old.log", "1")]}},
    ],
}


class Xlsx:
    """テストの側の読み手。シートごとに、セルの番地 → (式, 値, 書式の番号) を持つ"""

    def __init__(self, path: Path):
        with zipfile.ZipFile(path) as zf:
            self.bad_entry = zf.testzip()
            self.files = {name: zf.read(name) for name in zf.namelist()}
        self.roots = {name: ET.fromstring(data) for name, data in self.files.items()
                      if name.endswith(".xml") or name.endswith(".rels")}
        workbook = self.roots["xl/workbook.xml"]
        targets = {rel.get("Id"): rel.get("Target") for rel in self.roots["xl/_rels/workbook.xml.rels"]}
        self.sheet_names = [s.get("name") for s in workbook.iter(M + "sheet")]
        self.paths = {s.get("name"): "xl/" + targets[s.get("{%s}id" % NS_R)] for s in workbook.iter(M + "sheet")}
        self.names = {n.get("name"): n.text for n in workbook.iter(M + "definedName")}
        shared = self.roots.get("xl/sharedStrings.xml")
        self.shared = ["".join(t.text or "" for t in si.iter(M + "t")) for si in shared] if shared is not None else []

    def cells(self, sheet: str) -> Dict[str, Tuple[Optional[str], str, Optional[str], Optional[str]]]:
        out = {}
        for c in self.roots[self.paths[sheet]].iter(M + "c"):
            formula, value = c.find(M + "f"), c.find(M + "v")
            if c.get("t") == "inlineStr":
                text = "".join(t.text or "" for t in c.iter(M + "t"))
            elif c.get("t") == "s":
                text = self.shared[int(value.text)]
            else:
                text = (value.text or "") if value is not None else ""
            out[c.get("r")] = (formula.text if formula is not None else None, text, c.get("s"), c.get("t"))
        return out

    def merges(self, sheet: str) -> List[str]:
        return [m.get("ref") for m in self.roots[self.paths[sheet]].iter(M + "mergeCell")]

    def xf(self, style: str) -> ET.Element:
        return self.roots["xl/styles.xml"].find(M + "cellXfs")[int(style)]


def set_cells(path: Path, sheet_file: str, changes: Dict[str, Any]) -> None:
    """人が Excel で書き込んだ状態を作る。数は時刻の数、文字列は文字列として入れる（式は消える）"""
    ET.register_namespace("", NS)
    with zipfile.ZipFile(path) as zf:
        files = {name: zf.read(name) for name in zf.namelist()}
    root = ET.fromstring(files[sheet_file])
    cells = {c.get("r"): c for c in root.iter(M + "c")}
    for ref, value in changes.items():
        cell = cells[ref]
        for child in list(cell):
            cell.remove(child)
        cell.attrib.pop("t", None)
        if isinstance(value, float):
            ET.SubElement(cell, M + "v").text = repr(value)
        else:
            cell.set("t", "inlineStr")
            ET.SubElement(ET.SubElement(cell, M + "is"), M + "t").text = value
    files[sheet_file] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)


def make_xlsx(path: Path, sheets: Dict[str, str], extra: Optional[Dict[str, str]] = None, strings: Optional[List[str]] = None) -> None:
    """利用者が Excel で作ったテンプレートの代わり。文字列は、Excel と同じく文字列の一覧（sharedStrings）に置く"""
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    files = {
        "[Content_Types].xml": head + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/></Types>',
        "xl/workbook.xml": head + '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets>'
        '<definedNames><definedName name="古い名前">環境情報!$B$9</definedName></definedNames><calcPr calcId="191028"/></workbook>'
        % (NS, NS_R, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (n, i, i) for i, n in enumerate(sheets, 1))),
        "xl/_rels/workbook.xml.rels": head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>'
        % "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, NS_R, i)
                  for i in range(1, len(sheets) + 1)),
        "xl/sharedStrings.xml": head + '<sst xmlns="%s">%s</sst>' % (NS, "".join("<si><t>%s</t></si>" % s for s in strings or [])),
    }
    for i, body in enumerate(sheets.values(), 1):
        files["xl/worksheets/sheet%d.xml" % i] = head + '<worksheet xmlns="%s">%s</worksheet>' % (NS, body)
    files.update(extra or {})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in files.items():
            zf.writestr(name, text)


# 利用者のテンプレート: 列の順番が違い（戻す側が先）、「備考」の列が足してあり、見出しが 1 行目にある
USER_HEADERS = ROLLBACK + ["備考"] + FORWARD
USER_STRINGS = USER_HEADERS + ["値", "本番", "検証", "作業内容", "作業開始予定時刻", "作業終了予定時刻", "作業者", "監督者"]


def user_template(steps: Optional[str] = None, env: Optional[str] = None, cover: Optional[str] = None) -> Dict[str, str]:
    letters = "ABCDEFGHIJKLMNO"
    header = "".join('<c r="%s1" t="s"><v>%d</v></c>' % (letters[i], i) for i in range(15))
    sample = "".join('<c r="%s2" s="%d"/>' % (letters[i], i + 1) for i in range(15))
    validation = ('<dataValidations count="1"><dataValidation type="list" sqref="D1"><formula1>"本番,検証"</formula1>'
                  '</dataValidation></dataValidations>')
    return {
        "表紙": cover if cover is not None else "<sheetData>%s</sheetData>" % "".join(
            '<row r="%d"><c r="B%d" t="s"><v>%d</v></c></row>' % (i + 2, i + 2, 18 + i) for i in range(5)),
        "環境情報": env if env is not None else (
            '<sheetData><row r="1"><c r="D1"/></row><row r="2"><c r="B2" t="s"><v>15</v></c><c r="C2" t="s"><v>16</v></c>'
            '<c r="D2" t="s"><v>17</v></c></row><row r="3"><c r="A3" s="7"/><c r="B3" s="8"/></row></sheetData>' + validation),
        "手順書": steps if steps is not None else '<sheetData><row r="1">%s</row><row r="2">%s</row></sheetData>' % (header, sample),
    }


class OpsRunbookCase(TempDirMixin, unittest.TestCase):
    def run_cmd(self, *args: str) -> Tuple[int, str]:
        return run_script(SCRIPT, list(args), cwd=self.tmp)

    def write_runbook(self, runbook: Any = None) -> Path:
        path = self.tmp / "runbook.json"
        path.write_text(json.dumps(RUNBOOK if runbook is None else runbook, ensure_ascii=False), encoding="utf-8")
        return path

    def build(self, name: str = "v1.xlsx", *more: str) -> Path:
        self.write_runbook()
        code, out = self.run_cmd("build", "--out", name, *more)
        self.assertEqual(code, 0, out)
        return self.tmp / name

    def executed(self, name: str = "v1.xlsx", rollback: bool = False, more: Optional[Dict[str, Any]] = None) -> Path:
        """build した手順書に、実行記録と時刻を書き込む。手順の行は 3〜9 行目（大項目 1 が 3、2 が 4〜6、3 が 7〜8）"""
        path = self.build(name)
        changes: Dict[str, Any] = {}
        times = {3: 10 / 24, 4: (10 * 60 + 5) / 1440, 5: (10 * 60 + 20) / 1440, 7: (10 * 60 + 30) / 1440, 8: "10:42"}
        for row, time in times.items():
            changes["E%d" % row] = "実行した"
            changes["F%d" % row] = time
        if rollback:
            for row, time in ((4, "23:50"), (5, "23:58"), (6, "0:10"), (7, "23:30"), (8, "23:40")):
                changes["L%d" % row] = "戻した"
                changes["M%d" % row] = time
        changes.update(more or {})
        set_cells(path, "xl/worksheets/sheet3.xml", changes)
        return path


class CheckTest(OpsRunbookCase):
    def check(self, change) -> Tuple[int, str]:
        runbook = copy.deepcopy(RUNBOOK)
        change(runbook)
        self.write_runbook(runbook)
        return self.run_cmd("check")

    def assert_stops(self, change, where: str, problem: str) -> str:
        code, out = self.check(change)
        self.assertEqual(code, 1, out)
        line = [text for text in out.splitlines() if text.startswith("✗") and problem in text]
        self.assertTrue(line and where in line[0], out)
        self.assertIn("直し方:", out)
        return out

    def test_valid_runbook_passes(self):
        code, out = self.check(lambda r: None)
        self.assertEqual((code, out.strip()), (0, "止める 0 件"))

    def test_change_not_followed_by_confirm_stops(self):
        def not_followed(r):
            r["大項目"][1]["手順"].insert(1, step("準備", "date"))
        self.assert_stops(not_followed, "大項目 2「上限の変更」の手順 2-1", "「変更」の手順の次が「確認」でない")
        self.assert_stops(lambda r: r["大項目"][1]["手順"].pop(), "手順 2-1", "「変更」の手順の次が「確認」でない")

    def test_confirm_without_expected_result_stops(self):
        self.assert_stops(lambda r: r["大項目"][1]["手順"][1].update({"期待する結果": " "}), "手順 2-2", "期待する結果が空")

    def test_placeholder_for_an_undecided_value_stops(self):
        self.assert_stops(lambda r: r["大項目"][1]["手順"][1].update({"期待する結果": "【要確認】の件数"}), "手順 2-2", "決まっていない値の目印")

    def test_expected_result_must_be_the_output_itself(self):
        for prose in ("max の行が表示される", "上限が {{上限}} であること", "エラーが出ない", "数量が 36 減っている。"):
            self.assert_stops(lambda r, p=prose: r["大項目"][1]["手順"][1].update({"期待する結果": p}), "手順 2-2", "説明の文になっている")
        for output in ("max={{上限}}", "1", "OK", "（プロンプトだけが表示される）", "C-104,P-010,4", "active (running)"):
            code, out = self.check(lambda r, o=output: r["大項目"][1]["手順"][1].update({"期待する結果": o}))
            self.assertEqual(code, 0, output + "\n" + out)
        self.assert_stops(lambda r: r["大項目"][1]["手順"][0].update({"コマンド": "cp TODO /tmp/x"}), "手順 2-1", "決まっていない値の目印")

    def test_empty_purpose_or_effect_stops(self):
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"目的": ""}), "大項目 1「事前の確認」の手順 1-1", "目的が空")
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].pop("効果"), "手順 1-1", "効果が空")

    def test_multiline_purpose_or_effect_stops(self):
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"目的": "1 行目\n2 行目"}), "手順 1-1", "目的が複数行")
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"効果": "1 行目\n2 行目"}), "手順 1-1", "効果が複数行")

    def test_purpose_and_effect_over_the_limit_stop(self):
        code, out = self.check(lambda r: r["大項目"][0]["手順"][0].update({"目的": "あ" * 60, "効果": "い" * 80}))
        self.assertEqual(code, 0, out)
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"目的": "あ" * 61}), "手順 1-1", "目的が 61 字（上限は 60 字）")
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"効果": "い" * 81}), "手順 1-1", "効果が 81 字（上限は 80 字）")

    def test_purpose_or_effect_same_as_the_command_stops(self):
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"目的": "cd {{対象ディレクトリ}}"}), "手順 1-1", "目的がコマンドと同じ")
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"効果": "cd {{対象ディレクトリ}}"}), "手順 1-1", "効果がコマンドと同じ")

    def test_command_with_a_newline_stops(self):
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"コマンド": "cd /tmp\nls"}), "手順 1-1", "コマンドに改行")
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"コマンド": ""}), "手順 1-1", "コマンドが空")

    def test_variable_name_that_excel_cannot_use_stops(self):
        for name, problem in (("対象 ディレクトリ", "空白"), ("1台目", "数字で始まる"), ("A1", "セルの番地"), ("DB1", "セルの番地"),
                              ("R1C1", "R1C1 の形"), ("c", "R1C1 の形"), ("a-b", "使えない文字")):
            with self.subTest(name=name):
                self.assert_stops(lambda r: r["変数"].append({"名前": name, "本番": "x", "検証": "y"}), "変数「%s」" % name, problem)
        code, out = self.check(lambda r: r["変数"].append({"名前": "db_host.1", "本番": "x", "検証": "y"}))
        self.assertEqual(code, 0, out)

    def test_variable_that_is_not_in_the_list_stops(self):
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"コマンド": "cd {{作業場所}}"}), "手順 1-1", "{{作業場所}} が、変数の一覧に無い")
        self.assert_stops(lambda r: r["大項目"][1]["切り戻し"][2].update({"期待する結果": "{{無い}}"}), "切り戻し R2-3", "{{無い}}")

    def test_braces_that_are_not_a_name_are_plain_text(self):
        code, out = self.check(lambda r: r["大項目"][0]["手順"][0].update({"コマンド": "docker ps --format '{{.Names}}'"}))
        self.assertEqual(code, 0, out)

    def test_variable_that_looks_like_a_secret_stops(self):
        for name in ("db_password", "API_TOKEN", "secret_value", "ssh_key", "DBパスワード"):
            with self.subTest(name=name):
                self.assert_stops(lambda r: r["変数"].append({"名前": name, "本番": "x", "検証": "y"}), "変数「%s」" % name, "秘密の値らしい変数")

    def test_duplicate_variable_and_value_that_is_not_a_string_stop(self):
        self.assert_stops(lambda r: r["変数"].append({"名前": "上限", "本番": "1", "検証": "2"}), "変数「上限」", "同じ名前の変数が 2 つ")
        self.assert_stops(lambda r: r["変数"][1].update({"本番": 20}), "変数「上限」", "本番の値が文字列でない")

    def test_rollback_that_does_not_end_with_confirm_stops(self):
        self.assert_stops(lambda r: r["大項目"][1]["切り戻し"].pop(), "大項目 2「上限の変更」の切り戻し R2-2", "切り戻しの最後の手順が「確認」でない")
        self.assert_stops(lambda r: r["大項目"][1].update({"切り戻し": "あとで決める"}), "大項目 2", "切り戻しの書き方が違う")
        self.assert_stops(lambda r: r["大項目"][2].update({"切り戻し": {"種類": "戻せない"}}), "大項目 3", "切り戻しの書き方が違う")

    def test_formula_over_8000_characters_stops(self):
        self.assert_stops(lambda r: r["大項目"][0]["手順"][0].update({"コマンド": "echo {{上限}} " + "x" * 8000}), "手順 1-1", "式が")

    def test_build_does_not_write_a_file_when_the_check_stops(self):
        runbook = copy.deepcopy(RUNBOOK)
        runbook["大項目"][1]["手順"].pop()
        self.write_runbook(runbook)
        code, out = self.run_cmd("build", "--out", "v1.xlsx")
        self.assertEqual(code, 1, out)
        self.assertIn("手順 2-1", out)
        self.assertFalse((self.tmp / "v1.xlsx").exists())


class BuildTest(OpsRunbookCase):
    def test_file_is_a_valid_zip_of_well_formed_xml_with_three_sheets(self):
        book = Xlsx(self.build())  # 読み込めた時点で、全部の XML が整形式
        self.assertIsNone(book.bad_entry)
        self.assertEqual(book.sheet_names, ["表紙", "環境情報", "手順書"])
        self.assertIn("[Content_Types].xml", book.files)
        self.assertFalse([name for name in book.files if "vba" in name.lower() or "/tables/" in name or name.startswith("docProps")])

    def test_environment_sheet_has_the_switch_the_values_and_the_names(self):
        book = Xlsx(self.build())
        cells = book.cells("環境情報")
        self.assertEqual(cells["B1"][1], "検証")
        root = book.roots[book.paths["環境情報"]]
        validation = root.find(".//" + M + "dataValidation")
        self.assertEqual((validation.get("type"), validation.get("sqref"), validation.find(M + "formula1").text),
                         ("list", "B1", '"本番,検証"'))
        self.assertEqual([cells[c + "3"][1] for c in "ABCD"], ["項目", "値", "本番", "検証"])
        self.assertEqual([cells[c + "4"][1] for c in "ACD"], ["対象ディレクトリ", "/srv/app", "/srv/app-stg"])
        self.assertEqual(cells["B4"][:2], ('IF($B$1="本番",C4,D4)&""', "/srv/app-stg"))
        self.assertEqual(cells["B5"][:2], ('IF($B$1="本番",C5,D5)&""', "15"))
        self.assertEqual(book.names, {"対象ディレクトリ": "環境情報!$B$4", "上限": "環境情報!$B$5"})

    def test_steps_sheet_shows_the_environment_and_freezes_the_heading(self):
        book = Xlsx(self.build())
        cells = book.cells("手順書")
        self.assertEqual(cells["A1"][:2], ('"いまの環境: "&環境情報!$B$1', "いまの環境: 検証"))
        self.assertEqual([cells["%s2" % c][1] for c in "ABCDEFGHIJKLMN"], FORWARD + ROLLBACK)
        root = book.roots[book.paths["手順書"]]
        pane = root.find(".//" + M + "pane")
        self.assertEqual((pane.get("ySplit"), pane.get("state")), ("2", "frozen"))
        rule = root.find(".//" + M + "cfRule")
        self.assertEqual(rule.find(M + "formula").text, '環境情報!$B$1="本番"')

    def test_commands_are_formulas_with_cached_values_or_plain_strings(self):
        cells = Xlsx(self.build()).cells("手順書")
        self.assertEqual(cells["D3"][:2], ('"cd "&対象ディレクトリ', "cd /srv/app-stg"))
        # コマンドの中の二重引用符は、式の中で重ねる
        self.assertEqual(cells["D4"][:2], ('"sed -i ""s/max=.*/max="&上限&"/"" "&対象ディレクトリ&"/app.conf"',
                                           'sed -i "s/max=.*/max=15/" /srv/app-stg/app.conf'))
        # = で始まるコマンドは、式ではなく文字列
        self.assertEqual((cells["D5"][0], cells["D5"][1], cells["D5"][3]), (None, "=grep max app.conf", "inlineStr"))
        self.assertEqual(cells["G5"][:2], ('"max="&上限', "max=15"))
        self.assertEqual(cells["K5"][:2], ('"cp "&対象ディレクトリ&"/app.conf.bak "&対象ディレクトリ&"/app.conf"',
                                           "cp /srv/app-stg/app.conf.bak /srv/app-stg/app.conf"))
        self.assertEqual((cells["D7"][0], cells["D7"][1]), (None, "rm /var/log/app/old.log"))

    def test_description_has_two_lines_and_marks_steps_that_change_nothing(self):
        cells = Xlsx(self.build()).cells("手順書")
        self.assertEqual(cells["C3"][1], "目的: 設定の状態を確かめる\n効果: 何も変えません。設定の行が表示される")
        self.assertEqual(cells["C4"][1], "目的: 上限を上げる\n効果: 設定ファイルの上限が変わる")
        self.assertEqual(cells["J4"][1], "目的: 控えがあることを見る\n効果: 何も変えません。控えのファイルの名前が表示される")
        self.assertEqual(cells["J5"][1], "目的: 控えから設定を戻す\n効果: 設定ファイルが変える前に戻る")

    def test_rollback_rows_numbers_scope_merges_and_dashes(self):
        book = Xlsx(self.build())
        cells = book.cells("手順書")
        self.assertEqual([cells["B%d" % r][1] for r in range(3, 9)], ["1-1", "2-1", "2-2", "-", "3-1", "3-2"])
        self.assertEqual([cells["I%d" % r][1] for r in range(3, 9)], ["-", "R2-1", "R2-2", "R2-3", "R3-1", "R3-2"])
        self.assertEqual([cells["H%d" % r][1] for r in (3, 4, 7)], ["なし", "切り戻し 2（R2-1〜R2-3）", "戻せない（控えから戻す: R3-1〜R3-2）"])
        self.assertEqual([cells["A%d" % r][1] for r in (3, 4, 7)], ["事前の確認", "上限の変更", "古い記録の削除"])
        self.assertEqual(sorted(book.merges("手順書")), ["A1:N1", "A4:A6", "A7:A8", "H4:H6", "H7:H8"])
        # 切り戻しの行のほうが多い大項目 2 の 3 行目は、進む側が「-」。切り戻しの無い大項目 1 は、戻す側が「-」
        self.assertEqual([cells["%s6" % c][1] for c in "BCDEFG"], ["-"] * 6)
        self.assertEqual([cells["%s3" % c][1] for c in "IJKLMN"], ["-"] * 6)
        self.assertNotIn("A9", cells)
        # 実行記録と時刻は空
        self.assertEqual([cells[ref][1] for ref in ("E3", "F3", "E4", "F4", "L4", "M4")], [""] * 6)

    def test_forward_and_rollback_sides_have_different_colors_borders_and_time_format(self):
        book = Xlsx(self.build())
        cells = book.cells("手順書")
        forward, back = book.xf(cells["D4"][2]), book.xf(cells["K4"][2])
        self.assertNotEqual(forward.get("fillId"), back.get("fillId"))
        self.assertNotEqual(book.xf(cells["A2"][2]).get("fillId"), book.xf(cells["H2"][2]).get("fillId"))
        borders = book.roots["xl/styles.xml"].find(M + "borders")
        for xf in (forward, back):
            self.assertEqual(borders[int(xf.get("borderId"))].find(M + "left").get("style"), "thin")
        # 20 は Excel の組み込みの「時:分」の書式
        self.assertEqual((book.xf(cells["F4"][2]).get("numFmtId"), book.xf(cells["M4"][2]).get("numFmtId")), ("20", "20"))

    def test_cover_has_the_items_and_the_two_notes(self):
        cells = Xlsx(self.build()).cells("表紙")
        self.assertEqual((cells["A3"][1], cells["B3"][1], cells["A4"][1], cells["B4"][1]),
                         ("作業内容", "アプリの上限の変更", "作業開始予定時刻", "10:00"))
        texts = "\n".join(value for _, value, _, _ in cells.values())
        self.assertRegex(texts, r"秘密の値.*実行記録に貼る前に伏せる")
        self.assertRegex(texts, r"失敗した大項目から上の大項目へ順に、切り戻し")

    def test_build_does_not_overwrite_an_existing_file(self):
        path = self.build()
        before = path.read_bytes()
        code, out = self.run_cmd("build", "--out", "v1.xlsx")
        self.assertEqual(code, 1, out)
        self.assertIn("別の名前", out)
        self.assertEqual(path.read_bytes(), before)


class SampleFilesTest(OpsRunbookCase):
    """docs/samples の見本（マニュアルからリンクする）が、いまのスクリプトの出力と同じ"""

    SAMPLES = Path(__file__).resolve().parent.parent / "docs" / "samples"

    def test_samples_match_the_script_output(self):
        (self.tmp / "runbook.json").write_bytes((self.SAMPLES / "runbook.json").read_bytes())
        self.assertEqual(self.run_cmd("check")[0], 0)
        self.assertEqual(self.run_cmd("build", "--out", "runbook-staging-1.xlsx")[0], 0)
        self.assertEqual(self.run_cmd("export-template", "runbook-template.xlsx")[0], 0)
        for name in ("runbook-staging-1.xlsx", "runbook-template.xlsx"):
            self.assertEqual((self.tmp / name).read_bytes(), (self.SAMPLES / name).read_bytes(),
                             "docs/samples/%s が古い。docs/samples で作り直す（docs/samples/README.md）" % name)


class TemplateTest(OpsRunbookCase):
    def check_template(self, sheets: Dict[str, str], name: str = "t.xlsx", **more) -> Tuple[int, str]:
        make_xlsx(self.tmp / name, sheets, strings=USER_STRINGS, **more)
        return self.run_cmd("check-template", name)

    def test_exported_default_template_meets_the_rules(self):
        code, out = self.run_cmd("export-template", "default.xlsx")
        self.assertEqual(code, 0, out)
        self.assertIsNone(Xlsx(self.tmp / "default.xlsx").bad_entry)
        code, out = self.run_cmd("check-template", "default.xlsx")
        self.assertEqual(code, 0, out)
        self.assertIn("合わない所 0 件 / 警告 0 件", out)
        self.assertEqual(self.run_cmd("export-template", "default.xlsx")[0], 1)  # 上書きしない

    def test_user_template_with_another_column_order_is_filled_by_heading(self):
        code, out = self.check_template(user_template())
        self.assertEqual(code, 0, out)
        self.assertIn("⚠ 警告", out)  # いまの環境を表示する式が無い
        book = Xlsx(self.build("v1.xlsx", "--template", "t.xlsx"))
        self.assertIsNone(book.bad_entry)
        cells = book.cells("手順書")
        # I 列が進む側の大項目、J が No.、L が実行コマンド、D が切り戻しコマンド、H は足した列（備考）
        self.assertEqual((cells["I2"][1], cells["J2"][1], cells["B2"][1]), ("事前の確認", "1-1", "-"))
        self.assertEqual(cells["L2"][:2], ('"cd "&対象ディレクトリ', "cd /srv/app-stg"))
        self.assertEqual(cells["D4"][1], "cp /srv/app-stg/app.conf.bak /srv/app-stg/app.conf")
        # 見本の行の書式を、手順の行に写す
        self.assertEqual([cells["%s5" % c][2] for c in "ABCDEFGHIJKLMNO"], [str(i) for i in range(1, 16)])
        self.assertEqual(cells["H5"][1], "")
        self.assertEqual(sorted(book.merges("手順書")), ["A3:A5", "A6:A7", "I3:I5", "I6:I7"])
        env = book.cells("環境情報")
        self.assertEqual(env["D1"][1], "検証")
        self.assertEqual((env["A3"][1], env["A3"][2], env["B3"][0], env["B3"][2]), ("対象ディレクトリ", "7", 'IF($D$1="本番",C3,D3)&""', "8"))
        # テンプレートにあった、環境情報を指す古い名前は消し、開いたときに式を計算させる
        self.assertEqual(book.names, {"対象ディレクトリ": "環境情報!$B$3", "上限": "環境情報!$B$4"})
        self.assertEqual(book.roots["xl/workbook.xml"].find(M + "calcPr").get("fullCalcOnLoad"), "1")
        self.assertEqual(book.cells("表紙")["C2"][1], "アプリの上限の変更")

    def test_template_without_a_sheet_a_heading_a_sample_row_or_a_switch_stops(self):
        sheets = user_template()
        del sheets["環境情報"]
        code, out = self.check_template(sheets)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"シート「環境情報」が無い。直し方")

        header = "".join('<c r="%s1" t="s"><v>%d</v></c>' % ("ABCDEFGHIJKLMNO"[i], i) for i in range(1, 15))
        code, out = self.check_template(user_template(steps='<sheetData><row r="1">%s</row><row r="2"><c r="A2"/></row></sheetData>' % header))
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"見出しの行（1 行目）に、次の見出しが無い: 切り戻し範囲。直し方")

        header = "".join('<c r="%s1" t="s"><v>%d</v></c>' % ("ABCDEFGHIJKLMNO"[i], i) for i in range(15))
        code, out = self.check_template(user_template(steps='<sheetData><row r="1">%s</row></sheetData>' % header))
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"見出しのすぐ下の行（2 行目）に、書式の見本が無い。直し方")

        env = '<sheetData><row r="2"><c r="B2" t="s"><v>15</v></c><c r="C2" t="s"><v>16</v></c><c r="D2" t="s"><v>17</v></c></row></sheetData>'
        code, out = self.check_template(user_template(env=env))
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"切り替えのセル.*が 0 個ある.*直し方")

        code, out = self.check_template(user_template(env='<sheetData><row r="2"><c r="B2" t="s"><v>15</v></c></row></sheetData>'))
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"無い見出し: 本番、検証")

        code, out = self.check_template(user_template(cover='<sheetData><row r="1"><c r="A1" t="s"><v>18</v></c></row></sheetData>'))
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"項目名のセルが無い: 作業開始予定時刻、作業終了予定時刻、作業者、監督者。直し方")

    def test_template_with_macros_or_tables_cannot_be_used(self):
        code, out = self.check_template(user_template(), extra={"xl/vbaProject.bin": "x"})
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"マクロ.*使えない。直し方")
        code, out = self.check_template(user_template(), name="t2.xlsx", extra={"xl/tables/table1.xml": "<table/>"})
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"「テーブル」機能.*使えない。直し方")
        code, out = self.check_template(user_template(), name="t3.xlsm")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"\.xlsm.*使えない。直し方")
        # 使えないテンプレートでは手順書を作らない
        self.write_runbook()
        code, out = self.run_cmd("build", "--out", "v1.xlsx", "--template", "t2.xlsx")
        self.assertEqual(code, 1, out)
        self.assertFalse((self.tmp / "v1.xlsx").exists())

    def test_file_that_is_not_an_xlsx_stops(self):
        (self.tmp / "broken.xlsx").write_text("これは Excel のファイルではない", encoding="utf-8")
        code, out = self.run_cmd("check-template", "broken.xlsx")
        self.assertEqual(code, 1, out)
        self.assertIn("直し方", out)


class NextTest(OpsRunbookCase):
    def test_empty_record_or_time_stops_and_shows_the_rows(self):
        self.build()
        set_cells(self.tmp / "v1.xlsx", "xl/worksheets/sheet3.xml", {"E3": "実行した", "F3": 0.5, "E4": "実行した"})
        before = (self.tmp / "v1.xlsx").read_bytes()
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "検証", "--out", "v2.xlsx")
        self.assertEqual(code, 1, out)
        self.assertIn("実行記録か時刻が空の手順が 4 行ある", out)
        self.assertIn("Excel の 4 行目（進む側、No. 2-1）: 「時刻」が空", out)
        self.assertIn("Excel の 5 行目（進む側、No. 2-2）: 「実行記録」・「時刻」が空", out)
        self.assertNotIn("Excel の 3 行目", out)
        self.assertNotIn("Excel の 6 行目", out)  # 進む側が「-」の行
        self.assertNotIn("（切り戻しの側、", out)
        self.assertFalse((self.tmp / "v2.xlsx").exists())
        self.assertEqual((self.tmp / "v1.xlsx").read_bytes(), before)

    def test_rollback_side_is_required_only_with_the_option(self):
        self.executed()
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "検証", "--out", "v2.xlsx", "--require-rollback")
        self.assertEqual(code, 1, out)
        self.assertIn("Excel の 6 行目（切り戻しの側、No. R2-3）: 「切り戻しの実行記録」・「切り戻しの時刻」が空", out)
        self.assertNotIn("Excel の 3 行目", out)  # 切り戻しが「なし」の行
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "検証", "--out", "v2.xlsx")
        self.assertEqual(code, 0, out)

    def test_next_file_is_switched_cleared_and_has_the_previous_times(self):
        source = self.executed(rollback=True)
        before = source.read_bytes()
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "本番", "--out", "prod.xlsx", "--require-rollback")
        self.assertEqual(code, 0, out)
        self.assertEqual(source.read_bytes(), before)
        book = Xlsx(self.tmp / "prod.xlsx")
        self.assertIsNone(book.bad_entry)
        self.assertEqual(book.cells("環境情報")["B1"][1], "本番")
        self.assertEqual(book.cells("環境情報")["B4"][:2], ('IF($B$1="本番",C4,D4)&""', "/srv/app"))
        cells = book.cells("手順書")
        self.assertEqual(cells["A1"][1], "いまの環境: 本番")
        self.assertEqual(cells["D3"][:2], ('"cd "&対象ディレクトリ', "cd /srv/app"))
        self.assertEqual(cells["G5"][1], "max=20")
        self.assertEqual([cells[ref][1] for ref in ("E3", "F3", "E8", "F8", "L4", "M4")], [""] * 6)
        # 時間は時刻の差。進む側は 10:00〜10:42、大項目 2 は 10:05〜10:20、大項目 3 は 10:30〜10:42。
        # 切り戻しは下の大項目から実行するので 23:30〜（日をまたいで）0:10
        cover = [value for _, value, _, _ in book.cells("表紙").values()]
        for line in ("全体: 42 分", "大項目 1（事前の確認）: 0 分", "大項目 2（上限の変更）: 15 分", "大項目 3（古い記録の削除）: 12 分",
                     "切り戻し: 40 分"):
            self.assertIn(line, cover)
            self.assertIn(line, out)
        self.assertTrue([text for text in cover if text.startswith("前の回（検証）にかかった時間")], cover)

    def test_times_are_reported_as_missing_when_the_rollback_was_not_run(self):
        self.executed()
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "検証", "--out", "v2.xlsx")
        self.assertEqual(code, 0, out)
        self.assertIn("切り戻し: 記録なし", out)
        self.assertEqual(Xlsx(self.tmp / "v2.xlsx").cells("環境情報")["B1"][1], "検証")

    def test_edits_made_in_excel_are_listed_and_stop(self):
        self.executed(more={"D3": "cd /srv/app-stg/current", "G5": "max = 15"})
        runbook_before = (self.tmp / "runbook.json").read_text(encoding="utf-8")
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "本番", "--out", "prod.xlsx")
        self.assertEqual(code, 1, out)
        self.assertIn("人が Excel の上で直した所: 2 件", out)
        self.assertIn("大項目 1「事前の確認」の手順 1-1（Excel の 3 行目）の「実行コマンド」", out)
        self.assertIn("runbook.json から作った文字: cd /srv/app-stg", out)
        self.assertIn("実行済みのファイルの文字: cd /srv/app-stg/current", out)
        self.assertIn("変数に戻した形: cd {{対象ディレクトリ}}/current", out)
        self.assertIn("手順 2-2（Excel の 5 行目）の「期待する結果」", out)
        self.assertIn("--apply-edits", out)
        self.assertFalse((self.tmp / "prod.xlsx").exists())
        self.assertEqual((self.tmp / "runbook.json").read_text(encoding="utf-8"), runbook_before)

    def test_apply_edits_takes_edits_back_into_the_runbook(self):
        self.executed(more={"D3": "cd /srv/app-stg/current", "G5": "max = 15", "K6": "grep -n max /srv/app-stg/app.conf"})
        set_cells(self.tmp / "v1.xlsx", "xl/worksheets/sheet2.xml", {"C5": "30"})
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "本番", "--out", "prod.xlsx", "--apply-edits")
        self.assertEqual(code, 0, out)
        self.assertIn("環境情報のシートの変数 上限 の本番の値", out)
        self.assertIn("runbook.json に取り込んだ: 4 件", out)
        runbook = json.loads((self.tmp / "runbook.json").read_text(encoding="utf-8"))
        self.assertEqual(runbook["変数"][1], {"名前": "上限", "本番": "30", "検証": "15"})
        self.assertEqual(runbook["大項目"][0]["手順"][0]["コマンド"], "cd {{対象ディレクトリ}}/current")
        self.assertEqual(runbook["大項目"][1]["手順"][1]["期待する結果"], "max = {{上限}}")
        self.assertEqual(runbook["大項目"][1]["切り戻し"][2]["コマンド"], "grep -n max {{対象ディレクトリ}}/app.conf")
        cells = Xlsx(self.tmp / "prod.xlsx").cells("手順書")
        self.assertEqual((cells["D3"][1], cells["G5"][1], cells["K6"][1]),
                         ("cd /srv/app/current", "max = 30", "grep -n max /srv/app/app.conf"))
        # 取り込んだあとは、同じ実行済みのファイルとの違いが無い
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "本番", "--out", "prod2.xlsx")
        self.assertEqual(code, 0, out)
        self.assertNotIn("人が Excel の上で直した所", out)

    def test_edit_that_cannot_go_back_to_a_variable_stays_listed_and_stops(self):
        # 変数の値だった所（/srv/app-stg）を書き換えた直しは、変数に戻せない。もう 1 つの直しは取り込む
        self.executed(more={"D3": "cd /opt/app", "D7": "rm -f /var/log/app/old.log"})
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "本番", "--out", "prod.xlsx", "--apply-edits")
        self.assertEqual(code, 1, out)
        self.assertIn("取り込めない: 変数 対象ディレクトリ の値（/srv/app-stg）が、直した文字の中に無い", out)
        self.assertIn("runbook.json に取り込んだ: 1 件", out)
        self.assertIn("取り込めない直しが 1 件残っている", out)
        self.assertFalse((self.tmp / "prod.xlsx").exists())
        runbook = json.loads((self.tmp / "runbook.json").read_text(encoding="utf-8"))
        self.assertEqual(runbook["大項目"][2]["手順"][0]["コマンド"], "rm -f /var/log/app/old.log")
        self.assertEqual(runbook["大項目"][0]["手順"][0]["コマンド"], "cd {{対象ディレクトリ}}")
        # runbook.json を手で直し、実行済みのファイルと同じ文字になれば進める
        runbook["大項目"][0]["手順"][0]["コマンド"] = "cd /opt/app"
        self.write_runbook(runbook)
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "本番", "--out", "prod.xlsx")
        self.assertEqual(code, 0, out)

    def test_next_needs_the_three_options_and_does_not_overwrite(self):
        self.executed()
        self.assertEqual(self.run_cmd("next", "--from", "v1.xlsx", "--to", "開発", "--out", "x.xlsx")[0], 1)
        code, out = self.run_cmd("next", "--from", "v1.xlsx", "--to", "本番", "--out", "v1.xlsx")
        self.assertEqual(code, 1, out)
        self.assertIn("別の名前", out)


class ReadTest(OpsRunbookCase):
    def test_read_prints_the_executed_runbook_as_json(self):
        self.executed(rollback=True)
        code, out = self.run_cmd("read", "v1.xlsx")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["環境"], "検証")
        self.assertEqual(data["表紙"]["作業内容"], "アプリの上限の変更")
        self.assertEqual(data["変数"][0], {"名前": "対象ディレクトリ", "値": "/srv/app-stg", "本番": "/srv/app", "検証": "/srv/app-stg"})
        self.assertEqual([row["行"] for row in data["手順"]], [3, 4, 5, 6, 7, 8])
        row = data["手順"][2]
        self.assertEqual((row["大項目"], row["No."], row["実行コマンド"], row["実行記録"], row["時刻"]),
                         ("上限の変更", "2-2", "=grep max app.conf", "実行した", "10:20"))
        self.assertEqual((row["切り戻し範囲"], row["切り戻し No."], row["切り戻しの実行記録"], row["切り戻しの時刻"]),
                         ("切り戻し 2（R2-1〜R2-3）", "R2-2", "戻した", "23:58"))
        self.assertEqual(data["手順"][3]["No."], "-")

    def test_read_takes_strings_from_the_shared_string_list(self):
        # Excel が保存したファイルは、文字列を文字列の一覧に置き、ふりがなを持つことがある
        make_xlsx(self.tmp / "t2.xlsx", user_template(), strings=USER_STRINGS)
        files = {}
        with zipfile.ZipFile(self.tmp / "t2.xlsx") as zf:
            files = {name: zf.read(name) for name in zf.namelist()}
        shared = files["xl/sharedStrings.xml"].decode("utf-8").replace(
            "<si><t>監督者</t></si>", "<si><t>監督者</t><rPh sb=\"0\" eb=\"3\"><t>カントクシャ</t></rPh></si>")
        files["xl/sharedStrings.xml"] = shared.encode("utf-8")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        (self.tmp / "t2.xlsx").write_bytes(buffer.getvalue())
        self.assertEqual(self.run_cmd("check-template", "t2.xlsx")[0], 0)
        self.build("v1.xlsx", "--template", "t2.xlsx")
        code, out = self.run_cmd("read", "v1.xlsx")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(sorted(data["表紙"]), sorted(["作業内容", "作業開始予定時刻", "作業終了予定時刻", "作業者", "監督者"]))
        self.assertEqual(data["手順"][0]["実行コマンド"], "cd /srv/app-stg")
        self.assertIn("備考", data["手順"][0])


class UsageTest(OpsRunbookCase):
    def test_no_arguments_prints_the_usage(self):
        code, out = self.run_cmd()
        self.assertEqual(code, 1)
        self.assertTrue(re.search(r"check-template", out) and re.search(r"runbook\.json", out))


if __name__ == "__main__":
    unittest.main()
