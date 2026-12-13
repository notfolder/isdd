#!/usr/bin/env python3
"""
Ops Runbook Script

目的:
  検証環境と本番環境に適用する作業の手順書（Excel）を、手順のデータ（runbook.json）から作ります
  （isdd-operations）。手順書を実行するのは人で、このスクリプトはどの環境にもつなぎません。
  Excel のファイルは zip と XML として読み書きします。マクロは使いません。

使用方法:
  python3 ops_runbook.py check [--runbook runbook.json]
      手順のデータを検査する。
  python3 ops_runbook.py build [--runbook runbook.json] --out <新しい xlsx> [--template <xlsx>]
      検証の 1 回目の手順書を作る（環境情報のシートの切り替えのセルは「検証」）。
  python3 ops_runbook.py next --from <実行済みの xlsx> --to 検証|本番 --out <新しい xlsx>
                              [--runbook runbook.json] [--template <xlsx>] [--require-rollback] [--apply-edits]
      実行済みの手順書から、次の回（検証の 2 回目、本番）の手順書を作る。実行済みのファイルは変えない。
      実行記録か時刻が空の手順があれば止まる（切り戻しの側は --require-rollback を付けたときだけ必須）。
      人が Excel の上で直した所（コマンド、期待する結果、変数の値）を一覧で出し、直しが残っていれば止まる。
      --apply-edits を付けると、{{変数}} に戻せる直しを runbook.json に取り込む。
  python3 ops_runbook.py read <xlsx>
      手順書（実行記録を含む）を JSON で出力する。
  python3 ops_runbook.py check-template <xlsx>
      利用者のテンプレートが約束事に合うかを確かめる。
  python3 ops_runbook.py export-template <出力先の xlsx>
      既定のテンプレートを書き出す（枠や色を変える元にする）。

手順のデータ（runbook.json）:
  {"表紙": {"作業内容": "…", "作業開始予定時刻": "…", "作業終了予定時刻": "…", "作業者": "…", "監督者": "…"},
   "変数": [{"名前": "対象ディレクトリ", "本番": "/srv/app", "検証": "/srv/app-stg"}],
   "大項目": [{"名前": "…",
               "手順": [{"種類": "準備|変更|確認", "目的": "…", "効果": "…", "コマンド": "cd {{対象ディレクトリ}}",
                         "期待する結果": "…"}],
               "切り戻し": [手順と同じ形の一覧]}]}
  切り戻しは、手順の一覧のほかに、"なし"（何も変えない大項目）か、
  {"種類": "戻せない", "控えから戻す手順": [手順と同じ形の一覧]} を書ける。
  コマンドと期待する結果の中の {{名前}} は、環境情報のシートの値に置き換わる（名前は「変数」の一覧にあるもの）。
  {{.Names}} のように、名前の形でないものは、そのままの文字として扱う。

check が止めるもの（終了コード 1。どの大項目のどの手順かと直し方を出力する）:
  - 種類が「変更」の手順の次が「確認」でない
  - 種類が「確認」の手順の期待する結果が空
  - 目的か効果が、空・複数行・上限（目的 60 字、効果 80 字）を超える・コマンドと同じ
  - コマンドが空、コマンドに改行がある
  - 変数の名前が Excel の名前に使えない（空白、数字で始まる、A1 や DB1 のようなセルの番地の形、R1C1 の形）
  - 使っている変数が一覧に無い、同じ名前の変数が 2 つある、変数の値が文字列でない
  - 秘密の値らしい変数（名前に password、secret、token、key などを含む）
  - 切り戻しが「なし」でも「戻せない」でもないのに、最後の手順が「確認」でない
  - コマンドを組み立てる式が 8,000 字を超える

テンプレートの約束事（check-template が確かめる）:
  - シートが 3 枚（表紙、環境情報、手順書）ある。マクロ（.xlsm）と Excel の「テーブル」機能は使えない
  - 手順書のシートに、14 個の見出しの文字が 1 行に並ぶ（列の順番と、列を足すことは自由）
  - 見出しのすぐ下の 1 行が書式の見本（その行の書式を手順の行に写す。その行から下は作るときに消える）
  - 環境情報のシートに、見出し（値、本番、検証）の行と、切り替えのセル
    （「本番,検証」を選ぶ入力規則の付いたセル 1 つ。見出しの行か、それより上に置く）がある
  - 表紙のシートに、5 つの項目名（作業内容、作業開始予定時刻、作業終了予定時刻、作業者、監督者）のセルがある
    （値は、項目名の右隣のセルに入る）

終了コード:
  0: 作った・合っている
  1: 止めた（理由と直し方を出力する）
"""

import html
import io
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

NS_MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
NS_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
M = '{%s}' % NS_MAIN

SHEET_COVER, SHEET_ENV, SHEET_STEPS = '表紙', '環境情報', '手順書'
PROD, STAGING = '本番', '検証'
ENVS = (PROD, STAGING)
COVER_KEYS = ('作業内容', '作業開始予定時刻', '作業終了予定時刻', '作業者', '監督者')
KIND_PREPARE, KIND_CHANGE, KIND_CONFIRM = '準備', '変更', '確認'
KINDS = (KIND_PREPARE, KIND_CHANGE, KIND_CONFIRM)
NO_ROLLBACK, IRREVERSIBLE, RESTORE_STEPS = 'なし', '戻せない', '控えから戻す手順'
NO_CHANGE = '何も変えません。'
DASH = '-'
PURPOSE_MAX, EFFECT_MAX, FORMULA_MAX = 60, 80, 8000

# 手順書のシートの見出し。進む側 7 列、戻す側 7 列
H_ITEM, H_NO, H_DESC, H_CMD, H_LOG, H_TIME, H_EXPECT = (
    '大項目', 'No.', '説明', '実行コマンド', '実行記録', '時刻', '期待する結果')
H_SCOPE, H_RNO, H_RDESC, H_RCMD, H_RLOG, H_RTIME, H_REXPECT = (
    '切り戻し範囲', '切り戻し No.', '切り戻しの説明', '切り戻しコマンド', '切り戻しの実行記録', '切り戻しの時刻',
    '切り戻しの期待する結果')
FORWARD_HEADERS = (H_ITEM, H_NO, H_DESC, H_CMD, H_LOG, H_TIME, H_EXPECT)
ROLLBACK_HEADERS = (H_SCOPE, H_RNO, H_RDESC, H_RCMD, H_RLOG, H_RTIME, H_REXPECT)
STEP_HEADERS = FORWARD_HEADERS + ROLLBACK_HEADERS
H_VALUE, H_NAME = '値', '項目'
ENV_HEADERS = (H_VALUE, PROD, STAGING)

SECRET_WORDS = ('password', 'passwd', 'pwd', 'secret', 'token', 'key', 'credential', 'パスワード', '秘密', 'トークン', '暗証')
VAR = re.compile(r'\{\{([^\W\d][\w.]*)\}\}')
COVER_NOTES = (
    '注意: パスワードなどの秘密の値や、氏名・連絡先などの個人の情報は、実行記録に貼る前に伏せる（別の文字に置き換える）。',
    '決まり: 手順が失敗したときは先へ進まず、失敗した大項目から上の大項目へ順に、切り戻しのコマンドを実行する。',
    '決まり: 始める前に、環境情報のシートの切り替えのセルが、作業する環境（本番・検証）になっていることを確かめる。',
)

WORKSHEET_ORDER = [
    'sheetPr', 'dimension', 'sheetViews', 'sheetFormatPr', 'cols', 'sheetData', 'sheetCalcPr', 'sheetProtection',
    'protectedRanges', 'scenarios', 'autoFilter', 'sortState', 'dataConsolidate', 'customSheetViews', 'mergeCells',
    'phoneticPr', 'conditionalFormatting', 'dataValidations', 'hyperlinks', 'printOptions', 'pageMargins', 'pageSetup',
    'headerFooter', 'rowBreaks', 'colBreaks', 'customProperties', 'cellWatches', 'ignoredErrors', 'smartTags',
    'drawing', 'legacyDrawing', 'legacyDrawingHF', 'picture', 'oleObjects', 'controls', 'webPublishItems',
    'tableParts', 'extLst']
WORKBOOK_ORDER = [
    'fileVersion', 'fileSharing', 'workbookPr', 'workbookProtection', 'bookViews', 'sheets', 'functionGroups',
    'externalReferences', 'definedNames', 'calcPr', 'oleSize', 'customWorkbookViews', 'pivotCaches', 'smartTagPr',
    'smartTagTypes', 'webPublishing', 'fileRecoveryPr', 'webPublishObjects', 'extLst']

Cell = Tuple[str, Optional[str]]  # (r を除いた属性の文字列, 中身の XML。空のセルは None)


class Stop(Exception):
    """止める理由。lines は出力する行"""

    def __init__(self, lines: List[str]):
        super().__init__('\n'.join(lines))
        self.lines = lines


# ---------- 文字とセルの番地 ----------

def col_letter(number: int) -> str:
    letters = ''
    while number:
        number, rest = divmod(number - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def split_ref(ref: str) -> Tuple[int, int]:
    """'$B$12' → (2, 12)"""
    m = re.fullmatch(r'\$?([A-Za-z]+)\$?(\d+)', ref)
    if not m:
        raise ValueError(ref)
    col = 0
    for ch in m.group(1).upper():
        col = col * 26 + ord(ch) - 64
    return col, int(m.group(2))


def ref(col: int, row: int) -> str:
    return '%s%d' % (col_letter(col), row)


def esc(text: str) -> str:
    text = re.sub('[\x00-\x08\x0b\x0c\x0e-\x1f\r￾￿]', '', text)
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def clean(text: str) -> str:
    """Excel が保存した文字列の改行の書き方をそろえる"""
    text = re.sub(r'_x000[dD]_', '', text)
    return text.replace('\r\n', '\n').replace('\r', '\n')


def norm(text: str) -> str:
    """見出しを照らすために、空白と改行を除く"""
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))


def attr(attrs: str, name: str) -> Optional[str]:
    m = re.search(r'(?:^|\s)%s="([^"]*)"' % re.escape(name), attrs)
    return html.unescape(m.group(1)) if m else None


def drop_attr(attrs: str, name: str) -> str:
    return re.sub(r'\s%s="[^"]*"' % re.escape(name), '', attrs)


def style_attr(style: Optional[str]) -> str:
    return ' s="%s"' % style if style else ''


def text_cell(text: str, style: Optional[str] = None) -> Cell:
    """文字列のセル。= や - で始まる文字も、式ではなく文字列として入る"""
    if text == '':
        return style_attr(style), None
    return style_attr(style) + ' t="inlineStr"', '<is><t xml:space="preserve">%s</t></is>' % esc(text)


def formula_cell(formula: str, value: Optional[str], style: Optional[str] = None) -> Cell:
    """式と、計算済みの値のセル"""
    cached = '' if value is None else '<v>%s</v>' % esc(value)
    return style_attr(style) + ' t="str"', '<f>%s</f>%s' % (esc(formula), cached)


def set_element(text: str, root: str, order: List[str], tag: str, fragment: str) -> str:
    """root の子 tag を fragment に置き換える。無ければ、決まった並び順の位置に足す"""
    text = re.sub(r'<%s\b[^>]*?(?:/>|>.*?</%s\s*>)' % (tag, tag), '', text, count=1, flags=re.S)
    if not fragment:
        return text
    for later in order[order.index(tag) + 1:]:
        m = re.search(r'<%s(?=[\s/>])' % later, text)
        if m:
            return text[:m.start()] + fragment + text[m.start():]
    end = text.rfind('</%s>' % root)
    if end < 0:
        raise Stop(['Excel のファイルの XML が読めない形（%s の終わりが見つからない）。直し方: Excel で開いて保存し直す' % root])
    return text[:end] + fragment + text[end:]


# ---------- Excel のファイルを読む・書く ----------

ROW_RE = re.compile(r'<row\b([^>]*?)(?:/>|>(.*?)</row>)', re.S)
CELL_RE = re.compile(r'<c\b([^>]*?)(?:/>|>(.*?)</c>)', re.S)


class Sheet:
    """1 枚のシート。sheetData の行とセルだけを作り直し、ほかの所は読んだ文字のまま残す"""

    def __init__(self, text: str, shared: List[str], name: str):
        m = re.search(r'<sheetData\s*/>|<sheetData\s*>(.*?)</sheetData\s*>', text, re.S)
        if not m:
            raise Stop(['「%s」のシートの XML が読めない形。直し方: Excel で開いて、Excel ブック（.xlsx）で保存し直す' % name])
        self.shared = shared
        self.before, self.after = text[:m.start()], text[m.end():]
        self.rows: Dict[int, Dict[int, Cell]] = {}
        self.row_attrs: Dict[int, str] = {}
        row_no = 0
        for rm in ROW_RE.finditer(m.group(1) or ''):
            row_no = int(attr(rm.group(1), 'r') or row_no + 1)
            cells: Dict[int, Cell] = {}
            col = 0
            for cm in CELL_RE.finditer(rm.group(2) or ''):
                where = attr(cm.group(1), 'r')
                col = split_ref(where)[0] if where else col + 1
                cells[col] = (drop_attr(cm.group(1), 'r'), cm.group(2))
            self.rows[row_no] = cells
            self.row_attrs[row_no] = drop_attr(drop_attr(rm.group(1), 'r'), 'spans')
        mm = re.search(r'<mergeCells\b[^>]*?(?:/>|>.*?</mergeCells\s*>)', self.after, re.S)
        self.merges: List[str] = re.findall(r'<mergeCell\b[^>]*?ref="([^"]+)"', mm.group(0)) if mm else []
        if mm:
            self.after = self.after[:mm.start()] + self.after[mm.end():]

    def cell(self, row: int, col: int) -> Optional[Cell]:
        return self.rows.get(row, {}).get(col)

    def style(self, row: int, col: int) -> Optional[str]:
        cell = self.cell(row, col)
        return attr(cell[0], 's') if cell else None

    def formula(self, row: int, col: int) -> Optional[str]:
        """属性の無い <f> の式。共有の式などは None"""
        cell = self.cell(row, col)
        if not cell or cell[1] is None:
            return None
        m = re.search(r'<f>(.*?)</f>', cell[1], re.S)
        return html.unescape(m.group(1)) if m else None

    def value(self, row: int, col: int) -> str:
        cell = self.cell(row, col)
        if not cell or cell[1] is None:
            return ''
        attrs, inner = cell
        kind = attr(attrs, 't')
        if kind == 'inlineStr':
            inner = re.sub(r'<rPh\b.*?</rPh>', '', inner, flags=re.S)
            return clean(''.join(html.unescape(t) for t in re.findall(r'<t(?:\s[^>]*)?>(.*?)</t>', inner, re.S)))
        m = re.search(r'<v(?:\s[^>]*)?>(.*?)</v>', inner, re.S)
        if not m:
            return ''
        value = html.unescape(m.group(1))
        if kind == 's':
            try:
                return clean(self.shared[int(value)])
            except (ValueError, IndexError):
                return ''
        return clean(value)

    def set(self, row: int, col: int, cell: Cell) -> None:
        self.rows.setdefault(row, {})[col] = cell
        self.row_attrs.setdefault(row, '')

    def drop_rows_below(self, row: int) -> None:
        for number in [r for r in self.rows if r > row]:
            del self.rows[number]
            del self.row_attrs[number]
        self.merges = [m for m in self.merges if split_ref(m.split(':')[-1])[1] <= row]

    def validations(self) -> List[Tuple[str, str, str]]:
        """入力規則の (種類, 範囲, 1 つ目の式)"""
        found = []
        for m in re.finditer(r'<dataValidation\b([^>]*?)(?:/>|>(.*?)</dataValidation>)', self.before + self.after, re.S):
            f1 = re.search(r'<formula1>(.*?)</formula1>', m.group(2) or '', re.S)
            found.append((attr(m.group(1), 'type') or '', attr(m.group(1), 'sqref') or '',
                          html.unescape(f1.group(1)) if f1 else ''))
        return found

    def xml(self) -> str:
        rows = []
        for number in sorted(self.rows):
            cells = ''.join(
                '<c r="%s"%s%s' % (ref(col, number), attrs, '/>' if inner is None else '>%s</c>' % inner)
                for col, (attrs, inner) in sorted(self.rows[number].items()))
            rows.append('<row r="%d"%s>%s</row>' % (number, self.row_attrs[number], cells))
        text = self.before + '<sheetData>' + ''.join(rows) + '</sheetData>' + self.after
        text = re.sub(r'<dimension\b[^>]*/>', '', text, count=1)
        if self.merges:
            merges = ''.join('<mergeCell ref="%s"/>' % m for m in self.merges)
            text = set_element(text, 'worksheet', WORKSHEET_ORDER, 'mergeCells',
                               '<mergeCells count="%d">%s</mergeCells>' % (len(self.merges), merges))
        return text


class Book:
    """Excel のファイル（zip）。中のファイルを名前で持つ"""

    WORKBOOK, RELS, SHARED, TYPES = 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels', 'xl/sharedStrings.xml', '[Content_Types].xml'

    def __init__(self, data: bytes, label: str):
        self.label = label
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                self.files: Dict[str, bytes] = {info.filename: zf.read(info) for info in zf.infolist()}
        except (zipfile.BadZipFile, OSError, ValueError):
            raise Stop(['%s が Excel のファイル（.xlsx）として読めない。直し方: Excel で開いて、Excel ブック（.xlsx）で保存し直す' % label])
        self._shared: Optional[List[str]] = None
        self._sheets: Optional[Dict[str, str]] = None

    def text(self, name: str) -> str:
        return self.files[name].decode('utf-8-sig')

    def sheets(self) -> Dict[str, str]:
        """シートの名前 → zip の中のファイル名"""
        if self._sheets is None:
            try:
                targets = {rel.get('Id'): rel.get('Target') or '' for rel in ET.fromstring(self.files[self.RELS])}
                found: Dict[str, str] = {}
                for sheet in ET.fromstring(self.files[self.WORKBOOK]).iter(M + 'sheet'):
                    target = targets.get(sheet.get('{%s}id' % NS_REL), '')
                    found[sheet.get('name') or ''] = target.lstrip('/') if target.startswith('/') else 'xl/' + target
            except (KeyError, ET.ParseError):
                raise Stop(['%s のシートの一覧が読めない。直し方: Excel で開いて、Excel ブック（.xlsx）で保存し直す' % self.label])
            self._sheets = found
        return self._sheets

    def shared(self) -> List[str]:
        if self._shared is None:
            self._shared = []
            if self.SHARED in self.files:
                try:
                    root = ET.fromstring(self.files[self.SHARED])
                except ET.ParseError:
                    raise Stop(['%s の文字列の一覧が読めない。直し方: Excel で開いて保存し直す' % self.label])
                for item in root.findall(M + 'si'):
                    # ふりがな（rPh）の文字は読まない
                    parts = [t.text or '' for t in item.findall(M + 't')]
                    parts += [t.text or '' for run in item.findall(M + 'r') for t in run.findall(M + 't')]
                    self._shared.append(''.join(parts))
        return self._shared

    def sheet(self, name: str) -> Sheet:
        path = self.sheets()[name]
        if path not in self.files:
            raise Stop(['%s の「%s」のシートの中身が無い。直し方: Excel で開いて保存し直す' % (self.label, name)])
        return Sheet(self.text(path), self.shared(), name)

    def put_sheet(self, name: str, sheet: Sheet) -> None:
        self.files[self.sheets()[name]] = sheet.xml().encode('utf-8')

    def save(self) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
            for name, data in self.files.items():
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, data)
        return out.getvalue()


# ---------- 手順のデータの検査 ----------

def name_problem(name: str) -> Optional[str]:
    if not name:
        return '名前が空'
    if re.search(r'\s', name):
        return '名前に空白がある'
    if name[0].isdigit():
        return '名前が数字で始まる'
    if not re.fullmatch(r'[^\W\d][\w.]*', name):
        return '名前に使えない文字がある（使えるのは、文字、数字、下線、ピリオド）'
    if re.fullmatch(r'[A-Za-z]{1,3}\d+', name):
        return '名前がセルの番地の形（A1、DB1 など）'
    if re.fullmatch(r'[Rr]\d*(?:[Cc]\d*)?|[Cc]\d*', name):
        return '名前が R1C1 の形（R1C1、R1、C など）'
    if len(name) > 255 or name.upper() in ('TRUE', 'FALSE'):
        return '名前が Excel の名前に使えない（255 字を超える、TRUE、FALSE）'
    return None


def split_template(template: str) -> List[Tuple[bool, str]]:
    """'cd {{x}}' → [(False, 'cd '), (True, 'x')]"""
    parts = VAR.split(template)
    return [(i % 2 == 1, part) for i, part in enumerate(parts) if part or i % 2 == 1]


def render(template: str, values: Dict[str, str]) -> str:
    return ''.join(values.get(part, '') if is_var else part for is_var, part in split_template(template))


def formula_for(template: str) -> Optional[str]:
    """変数があれば、文字列を結ぶ式（先頭の = は付けない）。無ければ None"""
    parts = split_template(template)
    if not any(is_var for is_var, _ in parts):
        return None
    out = []
    for is_var, part in parts:
        if is_var:
            out.append(part)
        else:
            # Excel の式の中の文字列は 255 字までなので、分けて結ぶ
            out += ['"%s"' % part[i:i + 200].replace('"', '""') for i in range(0, len(part), 200)]
    return '&'.join(out)


def check_text(errors: List[Tuple[str, str, str]], where: str, label: str, text: Any, limit: int, command: Any) -> None:
    if not isinstance(text, str) or not text.strip():
        errors.append((where, '%sが空' % label, '%sを、専門でない人が読んで分かる 1 行の文で書く' % label))
    elif '\n' in text or '\r' in text:
        errors.append((where, '%sが複数行' % label, '%sを 1 行にまとめる' % label))
    elif len(text) > limit:
        errors.append((where, '%sが %d 字（上限は %d 字）' % (label, len(text), limit), '%sを %d 字以内に縮める' % (label, limit)))
    elif isinstance(command, str) and text.strip() == command.strip():
        errors.append((where, '%sがコマンドと同じ' % label,
                       '%sに、コマンドの写しではなく、何のために行うか・何が変わるかを書く' % label))


# 期待する結果は、実行記録と文字どおり比べる。説明の文（「〜が表示される」「〜であること」）を止める
NO_OUTPUT = '（プロンプトだけが表示される）'
PROSE_EXPECT = re.compile(r'。\s*$|(こと|される|されている|されない|である|ます|ません|ている|ていない|になる|が出る|終わる|ない|ある|いる|する)\s*$'
                          r'|表示され|出力され|を確認|であること|含まれ|減って|増えて|と同じ|のまま')


def check_steps(errors: List[Tuple[str, str, str]], item: str, title: str, prefix: str, steps: Any, names: Dict[str, Any]) -> None:
    for index, step in enumerate(steps, 1):
        where = '%sの%s %s%d' % (item, title, prefix, index)
        if not isinstance(step, dict):
            errors.append((where, '手順が { } の形でない', '種類、目的、効果、コマンド、期待する結果を持つ形で書く'))
            continue
        kind, command, expect = step.get('種類'), step.get('コマンド'), step.get('期待する結果', '')
        if kind not in KINDS:
            errors.append((where, '種類が「準備」「変更」「確認」のどれでもない', '種類を、準備（変える前の用意）・変更・確認のどれかにする'))
        check_text(errors, where, '目的', step.get('目的'), PURPOSE_MAX, command)
        check_text(errors, where, '効果', step.get('効果'), EFFECT_MAX, command)
        if not isinstance(command, str) or not command.strip():
            errors.append((where, 'コマンドが空', '実行するコマンドを 1 行で書く'))
            command = ''
        elif re.search(r'[\x00-\x1f]', command):
            errors.append((where, 'コマンドに改行か制御文字がある', 'コマンドを 1 行にする。複数のコマンドは、手順を分けるか && でつなぐ'))
        if not isinstance(expect, str):
            errors.append((where, '期待する結果が文字列でない', '期待する結果を文字列で書く'))
            expect = ''
        if kind == KIND_CONFIRM and not expect.strip():
            errors.append((where, '種類が「確認」の手順の期待する結果が空', '確認のコマンドで何が表示されれば正しいかを、期待する結果に書く'))
        if expect.strip() and expect.strip() != NO_OUTPUT and PROSE_EXPECT.search(expect):
            errors.append((where, '期待する結果が、ターミナルに表示される出力そのものでなく、説明の文になっている',
                           '成功したときにターミナルに表示される出力を、一字一句そのまま書く。出力が長い・毎回変わるコマンドは、'
                           '決まった短い出力になるように直す（件数だけを出す、値だけを出す、成り立てば OK と出す）。'
                           'エラーが無ければ何も表示されず、次のプロンプトだけが出るコマンドは %s と書く' % NO_OUTPUT))
        for label, template in (('コマンド', command), ('期待する結果', expect)):
            if isinstance(template, str) and re.search(r'要確認|要確定|TODO|TBD', template):
                errors.append((where, '%s に、決まっていない値の目印（要確認、TODO など）が残っている' % label,
                               '実行する人がそのまま使える値を書く。分からない値は、手順書を作る前に利用者に聞く。環境で変わる値は変数にする'))
            for name in sorted({part for is_var, part in split_template(template) if is_var and part not in names}):
                errors.append((where, '%sが使う変数 {{%s}} が、変数の一覧に無い' % (label, name),
                               '「変数」の一覧に %s を足す（本番と検証の値を書く）か、名前の誤りを直す' % name))
            formula = formula_for(template)
            if formula and len(formula) + 1 > FORMULA_MAX:
                errors.append((where, '%sを組み立てる式が %d 字（上限は %d 字）' % (label, len(formula) + 1, FORMULA_MAX),
                               '%sを短くするか、手順を分ける' % label))
        if kind == KIND_CHANGE and (index == len(steps) or not isinstance(steps[index], dict) or steps[index].get('種類') != KIND_CONFIRM):
            errors.append((where, '種類が「変更」の手順の次が「確認」でない', 'この手順のすぐ次に、変更が効いたことを見る「確認」の手順を足す'))


def check(runbook: Any) -> List[Tuple[str, str, str]]:
    """止める理由の一覧。1 件は (場所, 問題, 直し方)"""
    errors: List[Tuple[str, str, str]] = []
    if not isinstance(runbook, dict):
        return [('runbook.json', '全体が { } の形でない', '表紙、変数、大項目を持つ形で書く（形は、このスクリプトを引数なしで実行すると出る）')]
    cover = runbook.get('表紙')
    if not isinstance(cover, dict) or not isinstance(cover.get('作業内容'), str) or not cover['作業内容'].strip():
        errors.append(('表紙', '作業内容が空', '「表紙」の「作業内容」に、何の作業かを書く'))
    if isinstance(cover, dict):
        for key, value in cover.items():
            if key not in COVER_KEYS:
                errors.append(('表紙', '「%s」は表紙の項目でない' % key, '表紙の項目は %s の 5 つにする' % '、'.join(COVER_KEYS)))
            elif not isinstance(value, str):
                errors.append(('表紙', '「%s」が文字列でない' % key, '値を文字列で書く'))
    variables = runbook.get('変数', [])
    names: Dict[str, Any] = {}
    if not isinstance(variables, list):
        errors.append(('変数', '一覧（[ ]）の形でない', '変数を {"名前": …, "本番": …, "検証": …} の一覧で書く'))
        variables = []
    for index, variable in enumerate(variables, 1):
        if not isinstance(variable, dict) or not isinstance(variable.get('名前'), str):
            errors.append(('変数 %d' % index, '名前が無い', '{"名前": …, "本番": …, "検証": …} の形で書く'))
            continue
        name = variable['名前']
        where = '変数「%s」' % name
        problem = name_problem(name)
        if problem:
            errors.append((where, problem + '。Excel の名前に使えない', '名前を、文字で始まり空白の無い名前に変える（例: 対象ディレクトリ、db_host）'))
        if any(n.casefold() == name.casefold() for n in names):
            errors.append((where, '同じ名前の変数が 2 つある（Excel は大文字と小文字を区別しない）', '片方の名前を変える'))
        if any(word in name.casefold() for word in SECRET_WORDS):
            errors.append((where, '秘密の値らしい変数',
                           '秘密の値は手順書に書かない。実行する人がその場で入力するコマンドに変えて、この変数を消す。秘密の値でなければ名前を変える'))
        for env in ENVS:
            if not isinstance(variable.get(env), str):
                errors.append((where, '%sの値が文字列でない' % env, '%sの値を文字列で書く（数も引用符で囲む）' % env))
            elif re.search(r'[\x00-\x1f]', variable[env]):
                errors.append((where, '%sの値に改行か制御文字がある' % env, '値を 1 行にする'))
        names[name] = variable
    items = runbook.get('大項目')
    if not isinstance(items, list) or not items:
        errors.append(('大項目', '大項目が 1 つも無い', '「大項目」に、名前、手順、切り戻しを持つ項目を 1 つ以上書く'))
        items = []
    for number, item in enumerate(items, 1):
        if not isinstance(item, dict):
            errors.append(('大項目 %d' % number, '{ } の形でない', '名前、手順、切り戻しを持つ形で書く'))
            continue
        where = '大項目 %d「%s」' % (number, item.get('名前', ''))
        if not isinstance(item.get('名前'), str) or not item['名前'].strip():
            errors.append((where, '名前が空', '大項目の名前を書く'))
        steps = item.get('手順')
        if not isinstance(steps, list) or not steps:
            errors.append((where, '手順が 1 つも無い', '「手順」に 1 つ以上の手順を書く'))
        else:
            check_steps(errors, where, '手順', '%d-' % number, steps, names)
        rollback = item.get('切り戻し')
        if rollback == NO_ROLLBACK:
            continue
        if isinstance(rollback, list) and rollback:
            check_steps(errors, where, '切り戻し', 'R%d-' % number, rollback, names)
            if not isinstance(rollback[-1], dict) or rollback[-1].get('種類') != KIND_CONFIRM:
                errors.append(('%sの切り戻し R%d-%d' % (where, number, len(rollback)), '切り戻しの最後の手順が「確認」でない',
                               '切り戻しの最後に、変える前の状態に戻ったことを見る「確認」の手順を足す'))
        elif isinstance(rollback, dict) and rollback.get('種類') == IRREVERSIBLE and isinstance(rollback.get(RESTORE_STEPS), list) \
                and rollback[RESTORE_STEPS]:
            check_steps(errors, where, '切り戻し', 'R%d-' % number, rollback[RESTORE_STEPS], names)
        else:
            errors.append((where, '切り戻しの書き方が違う',
                           '切り戻しを、手順の一覧、"なし"（何も変えない大項目）、{"種類": "戻せない", "控えから戻す手順": [手順の一覧]} のどれかで書く'))
    return errors


def print_errors(errors: List[Tuple[str, str, str]]) -> None:
    for where, problem, fix in errors:
        print('✗ 止める: %s: %s' % (where, problem))
        print('  直し方: %s' % fix)


def load_runbook(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except OSError:
        raise Stop(['手順のデータ %s が読めない。直し方: --runbook で runbook.json の場所を指す' % path])
    except ValueError as error:
        raise Stop(['手順のデータ %s が JSON として読めない（%s）。直し方: その行の引用符、カンマ、かっこを直す' % (path, error)])


def checked_runbook(path: Path) -> Dict[str, Any]:
    runbook = load_runbook(path)
    errors = check(runbook)
    if errors:
        print_errors(errors)
        raise Stop(['手順のデータ %s に止めるものが %d 件ある。直してから、もう一度実行する' % (path, len(errors))])
    return runbook


# ---------- 手順書の行の組み立て ----------

def plan(runbook: Dict[str, Any]) -> List[Dict[str, Any]]:
    """大項目ごとの、進む側の行（forward）、戻す側の行（rollback）、切り戻し範囲の文字（scope）"""
    groups = []
    for number, item in enumerate(runbook['大項目'], 1):
        rollback = item['切り戻し']
        if rollback == NO_ROLLBACK:
            back, scope = [], NO_ROLLBACK
        else:
            back = rollback if isinstance(rollback, list) else rollback[RESTORE_STEPS]
            span = 'R%d-1' % number if len(back) == 1 else 'R%d-1〜R%d-%d' % (number, number, len(back))
            scope = '切り戻し %d（%s）' % (number, span) if isinstance(rollback, list) else '%s（控えから戻す: %s）' % (IRREVERSIBLE, span)
        groups.append({
            'number': number, 'name': item['名前'], 'scope': scope,
            'forward': [planned(step, '%d-%d' % (number, i)) for i, step in enumerate(item['手順'], 1)],
            'rollback': [planned(step, 'R%d-%d' % (number, i)) for i, step in enumerate(back, 1)],
        })
    return groups


def planned(step: Dict[str, Any], number: str) -> Dict[str, Any]:
    effect = (NO_CHANGE if step['種類'] in (KIND_PREPARE, KIND_CONFIRM) else '') + step['効果']
    return {'no': number, 'desc': '目的: %s\n効果: %s' % (step['目的'], effect), 'step': step}


def template_cell(template: str, values: Dict[str, str], style: Optional[str]) -> Cell:
    formula = formula_for(template)
    if formula is None:
        return text_cell(template, style)
    return formula_cell(formula, render(template, values), style)


def evaluate(formula: str, switch: Tuple[int, int], env: str, values: Dict[str, str]) -> Optional[str]:
    """文字列、切り替えのセル、変数の名前を & で結んだ式の値。それ以外の式は None"""
    token = re.compile(r'\s*(?:"((?:[^"]|"")*)"|\'?%s\'?!(\$?[A-Za-z]+\$?\d+)|([^\W\d][\w.]*))\s*' % SHEET_ENV)
    out, pos = [], 0
    while True:
        m = token.match(formula, pos)
        if not m:
            return None
        if m.group(1) is not None:
            out.append(m.group(1).replace('""', '"'))
        elif m.group(2):
            if split_ref(m.group(2)) != switch:
                return None
            out.append(env)
        elif m.group(3) in values:
            out.append(values[m.group(3)])
        else:
            return None
        pos = m.end()
        if pos == len(formula):
            return ''.join(out)
        if formula[pos] != '&':
            return None
        pos += 1


# ---------- テンプレート ----------

def find_header_row(sheet: Sheet, wanted: Tuple[str, ...]) -> Tuple[Optional[int], Dict[str, int]]:
    """wanted の見出しが最も多く並ぶ行と、見出し → 列"""
    keys = {norm(h): h for h in wanted}
    best: Tuple[Optional[int], Dict[str, int]] = (None, {})
    for row in sorted(sheet.rows):
        cols: Dict[str, int] = {}
        for col in sorted(sheet.rows[row]):
            header = keys.get(norm(sheet.value(row, col)))
            if header and header not in cols:
                cols[header] = col
        if len(cols) > len(best[1]):
            best = (row, cols)
    return best


def analyze(book: Book) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """テンプレート（と、作った手順書）の約束事を確かめる。(場所の情報, 合わない所, 警告)"""
    errors: List[str] = []
    warnings: List[str] = []
    info: Dict[str, Any] = {}
    names = [n.lower() for n in book.files]
    if any(n.endswith('vbaproject.bin') for n in names):
        errors.append('マクロが入っている（vbaProject.bin）。マクロ入りのファイルは使えない。'
                      '直し方: Excel で開き、「名前を付けて保存」で「Excel ブック（.xlsx）」を選んで保存し直す（マクロは消える）')
    if any('/tables/' in n for n in names):
        errors.append('Excel の「テーブル」機能が使われている。テーブルのあるファイルは使えない。'
                      '直し方: Excel でテーブルの中のセルを選び、「テーブル デザイン」の「範囲に変換」を押してから保存し直す')
    if errors:
        return info, errors, warnings
    sheets = book.sheets()
    missing = [name for name in (SHEET_COVER, SHEET_ENV, SHEET_STEPS) if name not in sheets]
    if missing:
        errors.append('シート「%s」が無い。直し方: シートの名前を「%s」「%s」「%s」の 3 つにする'
                      % ('」「'.join(missing), SHEET_COVER, SHEET_ENV, SHEET_STEPS))
        return info, errors, warnings

    steps = book.sheet(SHEET_STEPS)
    row, cols = find_header_row(steps, STEP_HEADERS)
    lacking = [h for h in STEP_HEADERS if h not in cols]
    if row is None:
        errors.append('「%s」のシートに見出しの行が無い。直し方: 1 行に、次の見出しの文字のセルを並べる（列の順番は自由）: %s'
                      % (SHEET_STEPS, '、'.join(STEP_HEADERS)))
    else:
        if lacking:
            errors.append('「%s」のシートの見出しの行（%d 行目）に、次の見出しが無い: %s。直し方: 見出しの行のセルに、この文字のとおりに足す（列の順番は自由）'
                          % (SHEET_STEPS, row, '、'.join(lacking)))
        if not steps.rows.get(row + 1):
            errors.append('「%s」のシートの見出しのすぐ下の行（%d 行目）に、書式の見本が無い。'
                          '直し方: %d 行目の各列のセルに、手順の行に付けたい枠・色・時刻の書式を付ける（文字は入れなくてよい）'
                          % (SHEET_STEPS, row + 1, row + 1))
        shows_env = any(SHEET_ENV in (steps.formula(r, c) or '') for r in steps.rows if r <= row for c in steps.rows[r])
        if not shows_env:
            warnings.append('「%s」のシートの見出しより上に、切り替えのセルを見る式が無い。このままでは、いまの環境（本番・検証）が手順書のシートに表示されない。'
                            '直し方: 見出しの上に 1 行を足し、目立つ書式のセルに ="いまの環境: "&%s!（切り替えのセルの番地）の式を入れる'
                            % (SHEET_STEPS, SHEET_ENV))
        info['steps'] = {'row': row, 'cols': cols}

    env = book.sheet(SHEET_ENV)
    row, cols = find_header_row(env, ENV_HEADERS + (H_NAME,))
    lacking = [h for h in ENV_HEADERS if h not in cols]
    if row is None or lacking:
        errors.append('「%s」のシートに、見出し「%s」が 1 行に並んでいない（無い見出し: %s）。直し方: 1 行に「値」「本番」「検証」のセルを並べ、その左に項目名の列を置く'
                      % (SHEET_ENV, '」「'.join(ENV_HEADERS), '、'.join(lacking or ENV_HEADERS)))
    else:
        name_col = cols.get(H_NAME, cols[H_VALUE] - 1)
        if name_col < 1:
            errors.append('「%s」のシートに、項目名を書く列が無い。直し方: 「値」の見出しの左に 1 列を足す（見出しに「項目」と書いてもよい）' % SHEET_ENV)
        switches = [sqref for kind, sqref, f1 in env.validations()
                    if kind == 'list' and PROD in f1 and STAGING in f1 and re.fullmatch(r'\$?[A-Za-z]+\$?\d+', sqref)]
        if len(switches) != 1:
            errors.append('「%s」のシートに、切り替えのセル（「本番」「検証」を選ぶ入力規則の付いたセル）が %d 個ある（1 個にする）。'
                          '直し方: セルを 1 つ選び、「データ」の「データの入力規則」で「リスト」を選び、元の値に 本番,検証 と入力する'
                          % (SHEET_ENV, len(switches)))
        elif split_ref(switches[0])[1] > row:
            errors.append('「%s」のシートの切り替えのセル（%s）が、見出しの行（%d 行目）より下にある。見出しより下の行は、変数の行に置き換わる。'
                          '直し方: 切り替えのセルを、見出しの行か、それより上に動かす' % (SHEET_ENV, switches[0], row))
        elif name_col >= 1:
            info['env'] = {'row': row, 'name': name_col, 'switch': split_ref(switches[0]),
                           H_VALUE: cols[H_VALUE], PROD: cols[PROD], STAGING: cols[STAGING]}

    cover = book.sheet(SHEET_COVER)
    places: Dict[str, Tuple[int, int]] = {}
    for r in sorted(cover.rows):
        for c in sorted(cover.rows[r]):
            key = norm(cover.value(r, c)).rstrip(':')
            if key in COVER_KEYS and key not in places:
                places[key] = (r, c)
    lacking = [key for key in COVER_KEYS if key not in places]
    if lacking:
        errors.append('「%s」のシートに、次の項目名のセルが無い: %s。直し方: 項目名のセルを足す（値は、その右隣のセルに入る）'
                      % (SHEET_COVER, '、'.join(lacking)))
    info['cover'] = places
    return info, errors, warnings


def analyzed(book: Book) -> Dict[str, Any]:
    info, errors, _ = analyze(book)
    if errors:
        raise Stop(['%s が約束事に合わない:' % book.label] + ['  - ' + e for e in errors]
                   + ['約束事の全部は、python3 ops_runbook.py check-template <xlsx> で確かめられる'])
    return info


def xf(font: int = 0, fill: int = 0, border: int = 0, fmt: int = 0, align: str = '') -> str:
    return ('<xf numFmtId="%d" fontId="%d" fillId="%d" borderId="%d" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" '
            'applyBorder="1" applyAlignment="1">%s</xf>' % (fmt, font, fill, border, align))


def default_template() -> bytes:
    """既定のテンプレート。進む側は青、戻す側は橙で、枠を付ける"""
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    solid = '<fill><patternFill patternType="solid"><fgColor rgb="%s"/><bgColor indexed="64"/></patternFill></fill>'
    fills = ['FF9DC3E6', 'FFF4B183', 'FFEAF3FB', 'FFFDEEE3', 'FF1F4E79', 'FFD9D9D9', 'FFFFF2CC']  # fillId 2〜8
    side = '<%s style="thin"><color auto="1"/></%s>'
    wrap = '<alignment vertical="top" wrapText="1"/>'
    center = '<alignment horizontal="center" vertical="center" wrapText="1"/>'
    xfs = [
        xf(),                                    # 0 既定
        xf(1, 2, 1, align=center),               # 1 見出し（進む側）
        xf(1, 3, 1, align=center),               # 2 見出し（戻す側）
        xf(0, 4, 1, align=wrap),                 # 3 手順（進む側）
        xf(0, 5, 1, align=wrap),                 # 4 手順（戻す側）
        xf(0, 4, 1, fmt=49, align=wrap),         # 5 実行記録（進む側。文字列の書式）
        xf(0, 5, 1, fmt=49, align=wrap),         # 6 実行記録（戻す側）
        xf(0, 4, 1, fmt=20, align=center),       # 7 時刻（進む側。h:mm）
        xf(0, 5, 1, fmt=20, align=center),       # 8 時刻（戻す側）
        xf(2, 6, 0, align='<alignment vertical="center"/>'),  # 9 いまの環境の表示
        xf(3),                                   # 10 表紙の題
        xf(1, 7, 1, align=wrap),                 # 11 項目名
        xf(0, 0, 1, align=wrap),                 # 12 値
        xf(1, 8, 1, align=center),               # 13 切り替えのセル
    ]
    styles = (
        head + '<styleSheet xmlns="%s">' % NS_MAIN
        + '<fonts count="4"><font><sz val="11"/><name val="Yu Gothic"/></font>'
          '<font><b/><sz val="11"/><name val="Yu Gothic"/></font>'
          '<font><b/><sz val="14"/><color rgb="FFFFFFFF"/><name val="Yu Gothic"/></font>'
          '<font><b/><sz val="16"/><name val="Yu Gothic"/></font></fonts>'
        + '<fills count="%d"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>%s</fills>'
          % (len(fills) + 2, ''.join(solid % color for color in fills))
        + '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border>%s<diagonal/></border></borders>'
          % ''.join(side % (s, s) for s in ('left', 'right', 'top', 'bottom'))
        + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        + '<cellXfs count="%d">%s</cellXfs>' % (len(xfs), ''.join(xfs))
        + '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        + '<dxfs count="1"><dxf><font><b/><color rgb="FFFFFFFF"/></font><fill><patternFill><bgColor rgb="FFC00000"/></patternFill></fill></dxf></dxfs>'
        + '</styleSheet>')

    def cells(row: int, items: List[Tuple[str, int]]) -> str:
        out = ''
        for col, (text, style) in enumerate(items, 1):
            attrs, inner = text_cell(text, str(style))
            out += '<c r="%s"%s%s' % (ref(col, row), attrs, '/>' if inner is None else '>%s</c>' % inner)
        return '<row r="%d">%s</row>' % (row, out)

    def sheet(body: str, widths: List[int], rest: str = '', view: str = '<sheetView workbookViewId="0"/>') -> str:
        cols = ''.join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i, i, w) for i, w in enumerate(widths, 1))
        return (head + '<worksheet xmlns="%s"><sheetViews>%s</sheetViews><sheetFormatPr defaultRowHeight="18"/><cols>%s</cols>'
                '<sheetData>%s</sheetData>%s<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'
                '</worksheet>' % (NS_MAIN, view, cols, body, rest))

    cover = sheet(cells(1, [('作業手順書', 10)]) + ''.join(cells(3 + i, [(key, 11), ('', 12)]) for i, key in enumerate(COVER_KEYS)),
                  [24, 80], view='<sheetView tabSelected="1" workbookViewId="0"/>')
    env = sheet(
        cells(1, [('環境', 11), (STAGING, 13), ('← このセルで本番か検証を選ぶ。手順書のコマンドが、選んだ環境の値に変わる', 0)])
        + cells(3, [(H_NAME, 11), (H_VALUE, 11), (PROD, 11), (STAGING, 11)]) + cells(4, [('', 12)] * 4),
        [28, 40, 40, 40],
        '<dataValidations count="1"><dataValidation type="list" allowBlank="0" showErrorMessage="1" sqref="B1">'
        '<formula1>"%s,%s"</formula1></dataValidation></dataValidations>' % (PROD, STAGING))
    last = col_letter(len(STEP_HEADERS))
    banner_attrs, banner_inner = formula_cell('"いまの環境: "&%s!$B$1' % SHEET_ENV, 'いまの環境: ' + STAGING, '9')
    banner = '<row r="1" ht="30" customHeight="1"><c r="A1"%s>%s</c>%s</row>' % (
        banner_attrs, banner_inner, ''.join('<c r="%s" s="9"/>' % ref(c, 1) for c in range(2, len(STEP_HEADERS) + 1)))
    body_styles = [3, 3, 3, 3, 5, 7, 3, 4, 4, 4, 4, 6, 8, 4]
    steps = sheet(
        banner + cells(2, [(h, 1) for h in FORWARD_HEADERS] + [(h, 2) for h in ROLLBACK_HEADERS]) + cells(3, [('', s) for s in body_styles]),
        [18, 7, 40, 50, 30, 8, 30, 24, 10, 40, 50, 30, 8, 30],
        '<mergeCells count="1"><mergeCell ref="A1:%s1"/></mergeCells>'
        '<conditionalFormatting sqref="A1:%s1"><cfRule type="expression" dxfId="0" priority="1"><formula>%s!$B$1="%s"</formula></cfRule>'
        '</conditionalFormatting>' % (last, last, SHEET_ENV, PROD),
        '<sheetView workbookViewId="0"><pane ySplit="2" topLeftCell="A3" activePane="bottomLeft" state="frozen"/></sheetView>')
    kind = 'application/vnd.openxmlformats-officedocument.spreadsheetml.'
    types = (head + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" ContentType="%ssheet.main+xml"/>' % kind
             + ''.join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="%sworksheet+xml"/>' % (i, kind) for i in (1, 2, 3))
             + '<Override PartName="/xl/styles.xml" ContentType="%sstyles+xml"/></Types>' % kind)
    rel = '<Relationship Id="%s" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/%s" Target="%s"/>'
    package = 'http://schemas.openxmlformats.org/package/2006/relationships'
    files = {
        '[Content_Types].xml': types,
        '_rels/.rels': head + '<Relationships xmlns="%s">%s</Relationships>' % (package, rel % ('rId1', 'officeDocument', 'xl/workbook.xml')),
        'xl/workbook.xml': head + '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>' % (
            NS_MAIN, NS_REL, ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (name, i, i)
                                     for i, name in enumerate((SHEET_COVER, SHEET_ENV, SHEET_STEPS), 1))),
        'xl/_rels/workbook.xml.rels': head + '<Relationships xmlns="%s">%s%s</Relationships>' % (
            package, ''.join(rel % ('rId%d' % i, 'worksheet', 'worksheets/sheet%d.xml' % i) for i in (1, 2, 3)),
            rel % ('rId4', 'styles', 'styles.xml')),
        'xl/styles.xml': styles,
        'xl/worksheets/sheet1.xml': cover, 'xl/worksheets/sheet2.xml': env, 'xl/worksheets/sheet3.xml': steps,
    }
    book = Book.__new__(Book)
    book.files = {name: text.encode('utf-8') for name, text in files.items()}
    return book.save()


def open_template(path: Optional[str]) -> Book:
    if not path:
        return Book(default_template(), '既定のテンプレート')
    return Book(read_bytes(path), 'テンプレート %s' % path)


def read_bytes(path: str) -> bytes:
    if path.lower().endswith('.xlsm'):
        raise Stop(['%s はマクロ入りのファイル（.xlsm）で、使えない。直し方: Excel で開き、「Excel ブック（.xlsx）」で保存し直す（マクロは消える）' % path])
    try:
        return Path(path).read_bytes()
    except OSError:
        raise Stop(['%s が読めない。直し方: ファイルの場所を確かめる' % path])


# ---------- 手順書を作る ----------

def fill(book: Book, runbook: Dict[str, Any], env: str, cover_lines: List[str]) -> bytes:
    """テンプレートに手順のデータを書き込み、xlsx の中身を返す"""
    info = analyzed(book)
    variables = runbook.get('変数', [])
    values = {v['名前']: v[env] for v in variables}

    place = info['env']
    sheet = book.sheet(SHEET_ENV)
    switch_col, switch_row = place['switch']
    first = place['row'] + 1
    styles = {key: sheet.style(first, place[key]) for key in ('name', H_VALUE, PROD, STAGING)}
    sheet.set(switch_row, switch_col, text_cell(env, sheet.style(switch_row, switch_col)))
    sheet.drop_rows_below(place['row'])
    names = []
    for row, variable in enumerate(variables, first):
        sheet.set(row, place['name'], text_cell(variable['名前'], styles['name']))
        # &"" は、値が空のときに 0 と表示されるのを防ぐ
        choose = 'IF($%s$%d="%s",%s,%s)&""' % (col_letter(switch_col), switch_row, PROD, ref(place[PROD], row), ref(place[STAGING], row))
        sheet.set(row, place[H_VALUE], formula_cell(choose, values[variable['名前']], styles[H_VALUE]))
        sheet.set(row, place[PROD], text_cell(variable[PROD], styles[PROD]))
        sheet.set(row, place[STAGING], text_cell(variable[STAGING], styles[STAGING]))
        names.append('<definedName name="%s">%s!$%s$%d</definedName>' % (esc(variable['名前']), SHEET_ENV, col_letter(place[H_VALUE]), row))
    book.put_sheet(SHEET_ENV, sheet)

    place = info['steps']
    sheet = book.sheet(SHEET_STEPS)
    head_row, cols = place['row'], place['cols']
    sample = {col: attr(attrs, 's') for col, (attrs, _) in sheet.rows[head_row + 1].items()}
    sheet.drop_rows_below(head_row)
    for row in list(sheet.rows):  # 見出しより上の、いまの環境を表示する式の、計算済みの値を直す
        for col in list(sheet.rows[row]):
            formula = sheet.formula(row, col)
            if formula:
                value = evaluate(formula, (switch_col, switch_row), env, values)
                if value is not None or SHEET_ENV in formula:
                    sheet.set(row, col, formula_cell(formula, value, sheet.style(row, col)))
    row = head_row + 1
    for group in plan(runbook):
        count = max(len(group['forward']), len(group['rollback']))
        for i in range(count):
            for col, style in sample.items():
                sheet.set(row + i, col, text_cell('', style))
            put = lambda header, cell_of: sheet.set(row + i, cols[header], cell_of(sample.get(cols[header])))  # noqa: E731
            put(H_ITEM, lambda s: text_cell(group['name'] if i == 0 else '', s))
            put(H_SCOPE, lambda s: text_cell(group['scope'] if i == 0 else '', s))
            for side, headers in ((group['forward'], FORWARD_HEADERS[1:]), (group['rollback'], ROLLBACK_HEADERS[1:])):
                h_no, h_desc, h_cmd, h_log, h_time, h_expect = headers
                if i >= len(side):
                    for header in headers:
                        put(header, lambda s: text_cell(DASH, s))
                    continue
                line = side[i]
                put(h_no, lambda s: text_cell(line['no'], s))
                put(h_desc, lambda s: text_cell(line['desc'], s))
                put(h_cmd, lambda s: template_cell(line['step']['コマンド'], values, s))
                put(h_log, lambda s: text_cell('', s))
                put(h_time, lambda s: text_cell('', s))
                put(h_expect, lambda s: template_cell(line['step'].get('期待する結果', ''), values, s))
        if count > 1:
            for header in (H_ITEM, H_SCOPE):
                sheet.merges.append('%s:%s' % (ref(cols[header], row), ref(cols[header], row + count - 1)))
        row += count
    book.put_sheet(SHEET_STEPS, sheet)

    sheet = book.sheet(SHEET_COVER)
    for key, (r, c) in info['cover'].items():
        sheet.set(r, c + 1, text_cell(runbook['表紙'].get(key, ''), sheet.style(r, c + 1)))
    note_row = max(sheet.rows) + 2
    note_col = min(c for _, c in info['cover'].values())
    for offset, line in enumerate(list(COVER_NOTES) + cover_lines):
        sheet.set(note_row + offset, note_col, text_cell(line))
    book.put_sheet(SHEET_COVER, sheet)

    # 名前を付け直し、開いたときに全部の式を計算させる。古い計算の順番の記録は消す
    workbook = book.text(Book.WORKBOOK)
    kept = []
    ours = {v['名前'].casefold() for v in variables}
    m = re.search(r'<definedNames\b[^>]*>(.*?)</definedNames\s*>', workbook, re.S)
    for dm in re.finditer(r'<definedName\b([^>]*)>(.*?)</definedName>', m.group(1) if m else '', re.S):
        name = attr(dm.group(1), 'name') or ''
        if name.startswith('_xlnm.') or (SHEET_ENV not in dm.group(2) and name.casefold() not in ours):
            kept.append(dm.group(0))
    defined = '<definedNames>%s</definedNames>' % ''.join(kept + names) if kept or names else ''
    workbook = set_element(workbook, 'workbook', WORKBOOK_ORDER, 'definedNames', defined)
    m = re.search(r'<calcPr\b([^>]*?)/>', workbook)
    workbook = set_element(workbook, 'workbook', WORKBOOK_ORDER, 'calcPr',
                           '<calcPr%s fullCalcOnLoad="1"/>' % (drop_attr(m.group(1), 'fullCalcOnLoad') if m else ''))
    book.files[Book.WORKBOOK] = workbook.encode('utf-8')
    if book.files.pop('xl/calcChain.xml', None) is not None:
        book.files[Book.TYPES] = re.sub(r'<Override\b[^>]*calcChain[^>]*/>', '', book.text(Book.TYPES)).encode('utf-8')
        book.files[Book.RELS] = re.sub(r'<Relationship\b[^>]*calcChain[^>]*/>', '', book.text(Book.RELS)).encode('utf-8')
    return book.save()


def write_new(path: str, data: bytes) -> None:
    try:
        with open(path, 'xb') as handle:
            handle.write(data)
    except FileExistsError:
        raise Stop(['%s は既にある。前に作った手順書（実行記録が入っていることがある）を上書きしない。直し方: --out に別の名前を指す' % path])
    except OSError as error:
        raise Stop(['%s に書けない（%s）。直し方: 出力先のフォルダがあるかを確かめる' % (path, error)])


# ---------- 実行済みの手順書を読む ----------

def parse_time(value: str) -> Optional[float]:
    """時刻を、日を 1 とする数にする。Excel の時刻の数と、13:05 の形の文字を読む"""
    text = unicodedata.normalize('NFKC', value).strip()
    if not text:
        return None
    try:
        number = float(text)
        return number if 0 <= number < 1e7 else None
    except ValueError:
        pass
    m = re.search(r'(\d{1,2}):(\d{2})(?::(\d{2}))?', text)
    if not m:
        return None
    return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3) or 0)) / 86400.0


def show_time(value: str) -> str:
    try:
        minutes = int(round((float(value) % 1) * 1440)) % 1440
    except ValueError:
        return value
    return '%02d:%02d' % divmod(minutes, 60)


def read_book(book: Book) -> Dict[str, Any]:
    info = analyzed(book)
    place = info['env']
    env = book.sheet(SHEET_ENV)
    variables = []
    for row in sorted(r for r in env.rows if r > place['row']):
        name = env.value(row, place['name'])
        if name:
            variables.append({'名前': name, H_VALUE: env.value(row, place[H_VALUE]), PROD: env.value(row, place[PROD]),
                              STAGING: env.value(row, place[STAGING])})
    cover = book.sheet(SHEET_COVER)
    place_steps = info['steps']
    steps = book.sheet(SHEET_STEPS)
    canonical = {col: header for header, col in place_steps['cols'].items()}
    headers = {col: canonical.get(col) or steps.value(place_steps['row'], col).strip()
               for col in sorted(steps.rows[place_steps['row']])}
    rows = []
    carried = {H_ITEM: '', H_SCOPE: ''}
    for row in sorted(r for r in steps.rows if r > place_steps['row']):
        line: Dict[str, Any] = {'行': row}
        for col, header in headers.items():
            if header:
                value = steps.value(row, col)
                line[header] = show_time(value) if header in (H_TIME, H_RTIME) else value
        if not any(v for k, v in line.items() if k != '行'):
            continue
        for header in carried:  # 結合したセルは、先頭の行にだけ値がある
            carried[header] = line[header] = line.get(header) or carried[header]
        rows.append(line)
    cols, raw = place_steps['cols'], {}
    for line in rows:
        raw[line['行']] = (steps.value(line['行'], cols[H_TIME]), steps.value(line['行'], cols[H_RTIME]))
    return {'環境': env.value(place['switch'][1], place['switch'][0]),
            '表紙': {key: cover.value(r, c + 1) for key, (r, c) in info['cover'].items()},
            '変数': variables, '手順': rows, '_times': raw}


def minutes_text(minutes: int) -> str:
    return '%d 分' % minutes if minutes < 60 else '%d 時間 %d 分' % divmod(minutes, 60)


def span(times: List[float]) -> Optional[int]:
    """最初の時刻から最後の時刻までの分。時刻が前より小さくなったら、日をまたいだとみなす"""
    if not times:
        return None
    first = previous = times[0]
    for t in times[1:]:
        while t < previous:
            t += 1
        previous = t
    return int(round((previous - first) * 1440))


def previous_times(data: Dict[str, Any], groups: List[Dict[str, Any]]) -> List[str]:
    """表紙に書く、前の回の時間の行"""
    forward: Dict[int, List[float]] = {}
    back: Dict[int, List[float]] = {}
    for line in data['手順']:
        raw_forward, raw_back = data['_times'][line['行']]
        for number, raw, store in ((line.get(H_NO, ''), raw_forward, forward), (line.get(H_RNO, ''), raw_back, back)):
            m = re.fullmatch(r'R?(\d+)-\d+', number)
            t = parse_time(raw)
            if m and t is not None:
                store.setdefault(int(m.group(1)), []).append(t)
    show = lambda minutes: '記録なし' if minutes is None else minutes_text(minutes)  # noqa: E731
    lines = ['前の回（%s）にかかった時間（各手順の時刻の差。最初の手順の時刻から最後の手順の時刻まで）' % data['環境'],
             '全体: %s' % show(span([t for n in sorted(forward) for t in forward[n]]))]
    for group in groups:
        lines.append('大項目 %d（%s）: %s' % (group['number'], group['name'], show(span(forward.get(group['number'], [])))))
    # 切り戻しは、下の大項目から上へ実行する
    lines.append('切り戻し: %s' % show(span([t for n in sorted(back, reverse=True) for t in back[n]])))
    return lines


def back_to_template(new: str, old_template: str, values: Dict[str, str]) -> Tuple[Optional[str], str]:
    """人が直した文字を、もとの文が使っていた {{変数}} に戻す。戻せなければ (None, 理由)"""
    used = sorted({part for is_var, part in split_template(old_template) if is_var})
    by_value: Dict[str, str] = {}
    for name in used:
        value = values.get(name, '')
        if not value:
            return None, '変数 %s の値が空で、直した文字のどこが変数かを決められない' % name
        if value not in new:
            return None, '変数 %s の値（%s）が、直した文字の中に無い' % (name, value)
        if any(value in other or other in value for other in by_value):
            return None, '変数 %s の値が、ほかの変数の値と重なり、どちらの変数かを決められない' % name
        by_value[value] = name
    if not by_value:
        return new, ''
    pattern = '|'.join(re.escape(v) for v in sorted(by_value, key=len, reverse=True))
    return re.sub(pattern, lambda m: '{{%s}}' % by_value[m.group(0)], new), ''


def find_edits(runbook: Dict[str, Any], data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """実行済みの手順書と runbook.json の違い。apply があれば取り込める"""
    edits: List[Dict[str, Any]] = []
    env = data['環境']
    in_file = {v['名前']: v for v in data['変数']}
    values: Dict[str, str] = {}
    for variable in runbook.get('変数', []):
        name = variable['名前']
        if name not in in_file:
            edits.append({'where': '環境情報のシート', 'problem': '変数 %s の行が無い' % name,
                          'reason': '実行済みのファイルに変数の行を戻すか、runbook.json の変数とコマンドを手で直す'})
            values[name] = variable[env]
            continue
        values[name] = in_file[name][env]
        for side in ENVS:
            if in_file[name][side] != variable[side]:
                def apply(variable: Dict[str, Any] = variable, side: str = side, value: str = in_file[name][side]) -> None:
                    variable[side] = value
                edits.append({'where': '環境情報のシートの変数 %s の%sの値' % (name, side), 'old': variable[side],
                              'new': in_file[name][side], 'apply': apply})
    for name in in_file:
        if name not in values:
            edits.append({'where': '環境情報のシート', 'problem': '変数 %s が runbook.json に無い' % name,
                          'reason': 'runbook.json の「変数」に %s を足す' % name})
    lines: Dict[str, Tuple[Dict[str, Any], str, str, str]] = {}
    for line in data['手順']:
        for h_no, h_cmd, h_expect in ((H_NO, H_CMD, H_EXPECT), (H_RNO, H_RCMD, H_REXPECT)):
            number = line.get(h_no, '').strip()
            if number and number != DASH:
                lines[number] = (line, h_cmd, h_expect, h_no)
    for group in plan(runbook):
        for item in group['forward'] + group['rollback']:
            where = '大項目 %d「%s」の手順 %s' % (group['number'], group['name'], item['no'])
            if item['no'] not in lines:
                edits.append({'where': where, 'problem': '実行済みのファイルに、この手順の行が無い',
                              'reason': '手順を消したのなら、runbook.json からも手で消す'})
                continue
            line, h_cmd, h_expect, _ = lines.pop(item['no'])
            for key, header in (('コマンド', h_cmd), ('期待する結果', h_expect)):
                old = item['step'].get(key, '')
                new = line.get(header, '')
                if new.strip() == render(old, values).strip():
                    continue
                edit = {'where': '%s（Excel の %d 行目）の「%s」' % (where, line['行'], header), 'old': render(old, values), 'new': new}
                template, reason = back_to_template(new.strip(), old, values)
                if template is None:
                    edit['reason'] = reason + '。runbook.json のこの手順の「%s」を手で直す（{{変数}} を使い、%sの値に置き換えた結果が実行済みのファイルと同じ文字になるようにする）' % (key, env)
                else:
                    def apply(step: Dict[str, Any] = item['step'], key: str = key, template: str = template) -> None:
                        step[key] = template
                    edit['apply'], edit['template'] = apply, template
                edits.append(edit)
    for number, (line, _, _, h_no) in lines.items():
        edits.append({'where': '手順書のシートの %d 行目' % line['行'], 'problem': '「%s」が %s の行が、runbook.json に無い' % (h_no, number),
                      'reason': '足した手順を、runbook.json の同じ大項目に手で足す'})
    return edits


def print_edits(edits: List[Dict[str, Any]]) -> None:
    print('人が Excel の上で直した所: %d 件' % len(edits))
    for edit in edits:
        if 'problem' in edit:
            print('  - %s: %s' % (edit['where'], edit['problem']))
        else:
            print('  - %s' % edit['where'])
            print('      runbook.json から作った文字: %s' % edit['old'])
            print('      実行済みのファイルの文字: %s' % edit['new'])
        if 'apply' in edit:
            print('      取り込める%s' % ('（変数に戻した形: %s）' % edit['template'] if 'template' in edit else ''))
        else:
            print('      取り込めない: %s' % edit['reason'])


# ---------- サブコマンド ----------

def cmd_check(options: Dict[str, Any]) -> int:
    path = Path(options['positional'][0] if options['positional'] else options['--runbook'])
    errors = check(load_runbook(path))
    print_errors(errors)
    print('止める %d 件' % len(errors))
    return 1 if errors else 0


def cmd_build(options: Dict[str, Any]) -> int:
    if not options['--out']:
        raise Stop(['使い方が違う: --out <新しい xlsx> が要る'])
    runbook = checked_runbook(Path(options['--runbook']))
    write_new(options['--out'], fill(open_template(options['--template']), runbook, STAGING, []))
    print('手順書を作った: %s（環境: %s。検証の 1 回目）' % (options['--out'], STAGING))
    print('次に行うこと: 人が、このファイルの手順書のシートを上から実行し、実行記録と時刻を書き込む。'
          '検証では、適用する・切り戻す・もう一度適用する、の順に行う。次の回のファイルは next で作る')
    return 0


def cmd_next(options: Dict[str, Any]) -> int:
    source, target, out = options['--from'], options['--to'], options['--out']
    if not source or not out or target not in ENVS:
        raise Stop(['使い方が違う: next --from <実行済みの xlsx> --to 検証|本番 --out <新しい xlsx> の 3 つが要る'])
    path = Path(options['--runbook'])
    runbook = checked_runbook(path)
    data = read_book(Book(read_bytes(source), '実行済みのファイル %s' % source))
    if data['環境'] not in ENVS:
        raise Stop(['実行済みのファイルの切り替えのセルが「本番」でも「検証」でもない（%s）。直し方: 環境情報のシートの切り替えのセルを、実行した環境に戻す' % data['環境']])

    blanks = []
    sides = [('進む側', H_NO, H_LOG, H_TIME)] + ([('切り戻しの側', H_RNO, H_RLOG, H_RTIME)] if options['--require-rollback'] else [])
    for line in data['手順']:
        for side, h_no, h_log, h_time in sides:
            number = line.get(h_no, '').strip()
            empty = [h for h in (h_log, h_time) if not line.get(h, '').strip()]
            if number and number != DASH and empty:
                blanks.append('  - Excel の %d 行目（%s、No. %s）: %sが空' % (line['行'], side, number, '・'.join('「%s」' % h for h in empty)))
    edits = find_edits(runbook, data)
    if edits:
        print_edits(edits)
    if blanks:
        print('✗ 止める: 実行記録か時刻が空の手順が %d 行ある' % len(blanks))
        print('\n'.join(blanks))
        raise Stop(['直し方: 実行済みのファイルの空の所に、実行した記録と時刻を書き込んでから、もう一度実行する。'
                    '実行していない手順があれば、先に実行する（切り戻しの側は、--require-rollback を付けたときだけ必須）'])
    if edits:
        can = [e for e in edits if 'apply' in e]
        if not options['--apply-edits']:
            raise Stop(['✗ 止める: 直した所が runbook.json に入っていない（取り込める %d 件、取り込めない %d 件）' % (len(can), len(edits) - len(can)),
                        '直し方: --apply-edits を付けて実行すると、取り込めるものを runbook.json に取り込む。'
                        '取り込めないものは、runbook.json を手で直してから、もう一度実行する'])
        for edit in can:
            edit['apply']()
        errors = check(runbook)
        if errors:
            print_errors(errors)
            raise Stop(['✗ 止める: 直した所を取り込むと、手順のデータに止めるものが %d 件できる。runbook.json は変えていない' % len(errors),
                        '直し方: 上の直し方に合わせて runbook.json を手で直してから、もう一度実行する'])
        if can:
            path.write_text(json.dumps(runbook, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print('runbook.json に取り込んだ: %d 件（%s）' % (len(can), path))
        if len(can) < len(edits):
            raise Stop(['✗ 止める: 取り込めない直しが %d 件残っている' % (len(edits) - len(can)),
                        '直し方: 上の「取り込めない」の行を、runbook.json を手で直してから、もう一度実行する'])
    times = previous_times(data, plan(runbook))
    write_new(out, fill(open_template(options['--template']), runbook, target, times))
    print('手順書を作った: %s（環境: %s）' % (out, target))
    print('\n'.join(times))
    print('次に行うこと: 人が、新しいファイルの環境情報のシートの切り替えのセルが「%s」であることを確かめてから、手順書のシートを上から実行する' % target)
    return 0


def cmd_read(options: Dict[str, Any]) -> int:
    if len(options['positional']) != 1:
        raise Stop(['使い方が違う: read <xlsx>'])
    path = options['positional'][0]
    data = read_book(Book(read_bytes(path), path))
    del data['_times']
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def cmd_check_template(options: Dict[str, Any]) -> int:
    if len(options['positional']) != 1:
        raise Stop(['使い方が違う: check-template <xlsx>'])
    path = options['positional'][0]
    _, errors, warnings = analyze(Book(read_bytes(path), 'テンプレート %s' % path))
    for text in errors:
        print('✗ 合わない: ' + text)
    for text in warnings:
        print('⚠ 警告: ' + text)
    print('合わない所 %d 件 / 警告 %d 件' % (len(errors), len(warnings)))
    if not errors:
        print('このテンプレートは使える。見出しのすぐ下の行から下は、手順書を作るときに手順の行に置き換わる')
    return 1 if errors else 0


def cmd_export_template(options: Dict[str, Any]) -> int:
    if len(options['positional']) != 1:
        raise Stop(['使い方が違う: export-template <出力先の xlsx>'])
    write_new(options['positional'][0], default_template())
    print('既定のテンプレートを書き出した: %s' % options['positional'][0])
    print('枠、色、列の幅、列の順番を変えてよい。変えたあとは check-template で確かめる')
    return 0


COMMANDS: Dict[str, Callable[[Dict[str, Any]], int]] = {
    'check': cmd_check, 'build': cmd_build, 'next': cmd_next, 'read': cmd_read,
    'check-template': cmd_check_template, 'export-template': cmd_export_template}


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] not in COMMANDS:
        print(__doc__)
        return 1
    options: Dict[str, Any] = {'--runbook': 'runbook.json', '--out': None, '--template': None, '--from': None, '--to': None,
                               '--require-rollback': False, '--apply-edits': False, 'positional': []}
    rest = args[1:]
    i = 0
    while i < len(rest):
        if rest[i] in ('--require-rollback', '--apply-edits'):
            options[rest[i]] = True
            i += 1
        elif rest[i].startswith('--'):
            if rest[i] not in options or i + 1 >= len(rest):
                print('使い方が違う: %s' % rest[i])
                return 1
            options[rest[i]] = rest[i + 1]
            i += 2
        else:
            options['positional'].append(rest[i])
            i += 1
    try:
        return COMMANDS[args[0]](options)
    except Stop as stop:
        print('\n'.join(stop.lines))
        return 1


if __name__ == '__main__':
    sys.exit(main())
