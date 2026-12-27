#!/usr/bin/env python3
"""
Acceptance Checker Script（受け入れ判定）

目的:
  「要件が実装されたか」を、E2E と、要件の確かめに使う単体テスト・結合テストの結果で判定する。対応表は「テストがあるか」までしか見ないので、
  JUnit XML の結果を読んで、設計書 8-2 の DS-TS ごとに合格・不合格・未実行・要再実行を判定し、
  要件（RQ-FT・RQ-UI・RQ-EX・RQ-NF・RQ-DT・RQ-OP）ごとの実装済み判定の表を Markdown で出す。

使用方法:
  python3 acceptance_checker.py <requirements.md> <detail_design.md> <trace_map.md>
      --junit <パスかグロブ> [--junit ...] [--strict] [--active-change <ポインタファイル>]
      [--tests <テストディレクトリ>] [--src <ソースディレクトリ>]... [--release]

読むもの:
  - 要件定義書 第 7 章: 「検証する要件ID」列（RQ-TS → 検証する RQ-*）
  - 詳細設計書 第 11 章: DS-TS → RQ-TS（または RQ-NF・RQ-DT・RQ-OP へ直接）。11-1 の除外要件も判定の対象
    （設計をまとめても、要件を確かめる義務は残る）
  - 詳細設計書 8-5「テスト以外で確かめる要件」: RQ-NF・RQ-DT・RQ-OP の手動の確認（確認方法・確認結果・確認日）
  - 対応表: DS-TS の行の修飾名（e2e/test_x.py::test_y、または e2e/test_x.py）
  - 詳細設計書 8-2 の表の「流す時点」の列: 「公開前」と書いた DS-TS は、変更の完了では合格を求めない（--release で求める）
  - 詳細設計書 8-2 の表の「確かめる段階」の列: 「単体」「結合」と書いた DS-TS は、e2e_run.py が lower_commands で流した結果
    （run-lower-*.xml）だけで判定する。列が無ければ、すべて E2E とみなす
  - JUnit XML: testcase の classname・name・結果。testsuite の timestamp
  - 流した記録（e2e_run.py が結果と同じ場所に書く e2e_run.json）と、テスト用コードの宣言（scripts/isdd/e2e_inputs.json）。
    読み方は e2e_state.py
  - --active-change があれば、そのディレクトリの change_requirements.md と change_detail_design.md の
    [追加] の行を重ね、[削除] の行にだけ現れる ID（要件・RQ-TS・DS-TS）を正本から外す（変更で消す要件に
    テストを求めない。[削除] と [追加] の両方の行に現れる ID は対応の差し替えなので外さない）

照合:
  - pytest: classname "e2e.test_x" / "e2e.test_x.TestFoo" → ファイル e2e/test_x.py。name の "[...]" は除く
  - go test: name の "/サブテスト" は除く。classname はパッケージなのでファイルは不明（名前だけで結ぶ）
  - JUnit（Java）: classname の末尾のクラス名とメソッド名で "OrderTest.testCancel" の形に結ぶ
  - jest 系: name がテストの説明文で関数名が無いので、ファイル単位の行（file 属性）でだけ結ぶ
  - LuaUnit など、classname がどのテストファイルも指さない形: name がテストのディレクトリの 1 つのファイルにだけ
    単語としてあれば、そのファイルのテストとして結ぶ（2 つ以上のファイルにあれば結ばない）。name の先頭の
    "classname." は除く（LuaUnit の "TestOrder.test_x"）
  - busted: classname "e2e/sub.cancel_spec_lua:12"（ディレクトリ.ファイル名の "." を "_" にしたもの:行）を、
    テストのディレクトリのファイルと照らしてファイルに直す。name は説明文なので、ファイル単位の行でだけ結ぶ
  - テストファイルだけを指す行は、そのファイルの testcase 全部が通れば合格

判定:
  対応表の DS-TS の行（テスト関数かテストファイル）ごとに判定してから、DS-TS にまとめる。
  行:    不合格（failure か error が 1 件以上）/ 未実行（結べる testcase が無い、または skipped が 1 件以上）/
         要再実行（結果が今のコードに対するものでない）/ 合格
         流した記録のある結果は、流したときと今のファイルの中身を比べる。流し直すのは、変わったファイルに関係するテストだけ
         （分からない変更は全部）。記録の無い結果は、testcase を出した testsuite の timestamp が、--src・--tests・依存と
         ビルドの設定ファイルの最新の更新時刻より古ければ要再実行
         テストファイルだけを指す行は、ファイルのテストの一部しか結果が無ければ未実行（記録があるか、Python と Go のとき）
         終了コードが 0 でなかったテストファイルの行は、XML に失敗が無くても不合格
  DS-TS: 1 行でも不合格なら不合格、次に 1 行でも未実行なら未実行、次に 1 行でも要再実行なら要再実行、全行が合格なら合格
         単体・結合の行は、流したあとにソースかテストが変わっていれば要再実行。流した記録が無ければ未実行
  同じ testcase が複数の XML にあれば、timestamp が新しいほうだけを使う（古い結果に別の実行の結果を足しても、古い結果は古いまま）。
  1 つの XML の中に 2 つあれば、悪いほうを使う
  対応表のどの行にも結べない失敗は、警告に出す（--strict では失敗）
  要件:  実装済み（関係する DS-TS が全部合格）/ 不合格（1 件以上不合格）/ 未検証（DS-TS が無い、または実行されていない）
         RQ-NF・RQ-DT・RQ-OP は、テストの経路が無ければ 8-5 の表で「確認済み（手動）」「未確認（手動）」、
         8-5 にも無ければ「検証方法なし」（表に出すが、--strict でも失敗にしない）

終了コード:
  既定では 0（警告だけ）。--strict では、不合格・未実行・要再実行の DS-TS か、未検証・不合格の要件が
  1 件でもあれば 1。「未確認（手動）」「検証方法なし」は表と件数に出すだけで、終了コードを変えない。
"""

import ast
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_state  # noqa: E402
import source_scanner  # noqa: E402

RQ_PATTERN = re.compile(r'\bRQ(?:-[A-Z0-9][A-Z0-9_]*)+')
DS_PATTERN = re.compile(r'\bDS(?:-[A-Z0-9][A-Z0-9_]*)+')
HEADER_LABEL_PATTERN = re.compile(r'^(?:RQ|DS)(?:-[A-Z0-9]+)*-ID$')
VERIFY_COLUMN_PATTERN = re.compile(r'検証する要件\s*ID')
MAPPING_HEADING = '要件と設計の対応表'
EXCLUSION_HEADING = '除外要件'
TESTED_CATEGORIES = ('RQ-FT-', 'RQ-UI-', 'RQ-EX-')
OPTIONAL_CATEGORIES = ('RQ-NF-', 'RQ-DT-', 'RQ-OP-')  # テストか手動の確認で確かめる。確かめ方が無くても失敗にはしない
MANUAL_HEADING = 'テスト以外で確かめる'
MANUAL_DONE = '確認済み'
WHEN_COLUMN = '流す時点'
WHEN_RELEASE = '公開前'
RELEASE_VERDICT = '公開前に確認'
QUALIFIED_RE = re.compile(r'`?([^`|]+?)`?\s*$')


def _ids(pattern, text: str) -> List[str]:
    return [m for m in pattern.findall(text) if not HEADER_LABEL_PATTERN.match(m) and len(m.split('-')) >= 3]


def _split_cells(line: str) -> List[str]:
    body = line.strip()
    if body.startswith('|'):
        body = body[1:]
    if body.endswith('|'):
        body = body[:-1]
    return [c.strip() for c in body.split('|')]


def _is_separator(cells: List[str]) -> bool:
    return all(set(c) <= set('-: ') for c in cells)


def _cell(cells: List[str], cols: Dict[str, int], key: str) -> str:
    i = cols.get(key)
    return cells[i].strip() if i is not None and i < len(cells) else ''


def _mark(line: str) -> Optional[str]:
    """行の区分（[追加] か [削除]）。行の頭と終わり、表では先頭の 2 つと最後のセルの頭と終わりだけを読む"""
    text = line.strip()
    if text.startswith('|'):
        cells = [c for c in (cell.strip(' `*') for cell in _split_cells(text)) if c]
        places = cells[:2] + cells[-1:]
    else:
        places = [text.lstrip('#-* ').strip(' `*')]
    for mark in ('[追加]', '[削除]'):
        if any(place.startswith(mark) or place.endswith(mark) for place in places):
            return mark
    return None


def _is_change_document(path: Path, lines: List[str]) -> bool:
    """変更要件定義書・変更設計書か（ファイル名か、ID の行の区分で見分ける）。

    正本のシナリオの文にある「[削除]」のボタンを区分と読むと、その行のシナリオと要件を検査から外すため。
    """
    if path.name in ('change_requirements.md', 'change_detail_design.md'):
        return True
    in_fence = False
    for line in lines:
        if line.lstrip().startswith(('```', '~~~')):
            in_fence = not in_fence
        elif not in_fence and (_ids(RQ_PATTERN, line) or _ids(DS_PATTERN, line)) and _mark(line):
            return True
    return False


def _is_deleted(line: str) -> bool:
    """変更文書の、消す行か。[追加] の行の文にある「[削除]」はボタンの文字とみなす"""
    return '[削除]' in line and _mark(line) != '[追加]'


def _active_lines(path: Path) -> List[str]:
    """文書の行。[削除] の行は読まない（変更文書）。正本には区分が無いので全行"""
    lines = path.read_text(encoding='utf-8').splitlines()
    if not _is_change_document(path, lines):
        return lines
    return [l for l in lines if not _is_deleted(l)]


def _deleted_ids(path: Path, pattern) -> Set[str]:
    """変更文書で削除する ID（[削除] の行にだけ現れ、[追加] の行には現れない ID）。区分の無い正本では空"""
    lines = path.read_text(encoding='utf-8').splitlines()
    if not _is_change_document(path, lines):
        return set()
    deleted: Set[str] = set()
    added: Set[str] = set()
    for l in lines:
        if _is_deleted(l):
            deleted.update(_ids(pattern, l))
        if '[追加]' in l:
            added.update(_ids(pattern, l))
    return deleted - added


class Requirements:
    """要件定義書 第 7 章の「検証する要件ID」列"""

    def __init__(self):
        self.ts_verifies: Dict[str, Set[str]] = defaultdict(set)  # RQ-TS → RQ-*
        self.tested: Set[str] = set()  # RQ-FT・RQ-UI・RQ-EX の全 ID
        self.optional: Set[str] = set()  # RQ-NF・RQ-DT・RQ-OP の全 ID
        self.has_verify_column = False
        self.all_ids: Set[str] = set()  # 要件定義書にある全 RQ-ID

    def read(self, path: Path):
        if not path.exists():
            return
        lines = _active_lines(path)
        verify_col: Optional[int] = None
        for line in lines:
            for i in _ids(RQ_PATTERN, line):
                self.all_ids.add(i)
                if i.startswith(TESTED_CATEGORIES):
                    self.tested.add(i)
                elif i.startswith(OPTIONAL_CATEGORIES):
                    self.optional.add(i)
            stripped = line.strip()
            if not stripped.startswith('|'):
                verify_col = None
                continue
            cells = _split_cells(stripped)
            if verify_col is None:
                for i, cell in enumerate(cells):
                    if VERIFY_COLUMN_PATTERN.search(cell):
                        verify_col = i
                        self.has_verify_column = True
                        break
                continue
            if _is_separator(cells) or verify_col >= len(cells):
                continue
            own = _ids(RQ_PATTERN, cells[0])
            if own and own[0].startswith('RQ-TS-'):
                self.ts_verifies[own[0]] |= set(_ids(RQ_PATTERN, cells[verify_col]))

    def drop(self, ids: Set[str]):
        """進行中の変更で削除する要件・RQ-TS を判定の対象から外す"""
        self.tested -= ids
        self.all_ids -= ids
        self.optional -= ids
        for ts in ids:
            self.ts_verifies.pop(ts, None)
        for ts in self.ts_verifies:
            self.ts_verifies[ts] -= ids


class Design:
    """詳細設計書 第 11 章（DS-TS → RQ）、11-1（除外要件）、8-5（テスト以外で確かめる要件）"""

    def __init__(self):
        self.ts_to_rq: Dict[str, Set[str]] = defaultdict(set)  # DS-TS → RQ-TS / RQ-NF など
        self.excluded: Set[str] = set()
        self.all_ds_ts: Set[str] = set()
        self.manual: Dict[str, Tuple[str, bool]] = {}  # RQ-* → (確認方法, 確認済みか)
        self.ds_to_rq: Dict[str, Set[str]] = defaultdict(set)  # 第 11 章の全 DS-ID → RQ-*
        self.release: Set[str] = set()  # 8-2 で「公開前」に分けた DS-TS
        self.stages: Dict[str, str] = {}  # 8-2 の「確かめる段階」（DS-TS → 単体 / 結合 / E2E）。列が無ければ空

    def read(self, path: Path):
        if not path.exists():
            return
        lines = _active_lines(path)
        in_mapping = False
        in_exclusion = False
        in_manual = False
        manual_cols: Optional[Dict[str, int]] = None
        when_col: Optional[int] = None
        self.stages.update(e2e_state.read_stages(lines))
        for line in lines:
            if not line.strip().startswith('|'):
                when_col = None
            heading = re.match(r'^\s*#+\s*(.+)$', line)
            if heading:
                title = heading.group(1)
                in_exclusion = EXCLUSION_HEADING in title
                in_mapping = (MAPPING_HEADING in title) and not in_exclusion
                in_manual = MANUAL_HEADING in title
                manual_cols = None
                continue
            if in_manual and line.strip().startswith('|'):
                cells = _split_cells(line)
                if manual_cols is None:
                    manual_cols = {key: i for i, c in enumerate(cells) for key in ('確認方法', '確認結果', '確認日') if key in c}
                elif not _is_separator(cells):
                    done = MANUAL_DONE in _cell(cells, manual_cols, '確認結果') and _cell(cells, manual_cols, '確認日') not in ('', '―', '-', '—')
                    for r in _ids(RQ_PATTERN, line):
                        self.manual[r] = (_cell(cells, manual_cols, '確認方法'), done)
            ds_ids = [d for d in _ids(DS_PATTERN, line) if d.startswith('DS-TS-')]
            self.all_ds_ts.update(ds_ids)
            if line.strip().startswith('|'):
                cells = _split_cells(line)
                if when_col is None:
                    when_col = next((i for i, c in enumerate(cells) if c.strip() == WHEN_COLUMN), None)
                elif cells and when_col < len(cells):
                    for d in (d for d in _ids(DS_PATTERN, cells[0]) if d.startswith('DS-TS-')):
                        (self.release.add if cells[when_col].strip(' `*').startswith(WHEN_RELEASE) else self.release.discard)(d)
            if in_exclusion:
                self.excluded.update(_ids(RQ_PATTERN, line))
            elif in_mapping:
                for d in _ids(DS_PATTERN, line):
                    self.ds_to_rq[d] |= set(_ids(RQ_PATTERN, line))
            if in_mapping and ds_ids:
                rqs = set(_ids(RQ_PATTERN, line))
                for d in ds_ids:
                    self.ts_to_rq[d] |= rqs
        self.release -= self.lower()

    def lower(self) -> Set[str]:
        """単体テスト・結合テストで確かめる DS-TS"""
        return {d for d, stage in self.stages.items() if stage in e2e_state.LOWER_STAGES}

    def drop(self, ds_ids: Set[str], rq_ids: Set[str]):
        """進行中の変更で削除する DS-TS と、削除する RQ（RQ-TS・RQ-NF）への対応を外す"""
        self.all_ds_ts -= ds_ids
        self.release -= ds_ids
        for ds in ds_ids:
            self.stages.pop(ds, None)
        for ds in ds_ids:
            self.ts_to_rq.pop(ds, None)
        for ds in self.ts_to_rq:
            self.ts_to_rq[ds] -= rq_ids
        for r in rq_ids:
            self.manual.pop(r, None)


class TraceMap:
    """対応表の DS-TS 行"""

    def __init__(self):
        self.ts_rows: Dict[str, List[str]] = defaultdict(list)  # DS-TS → 修飾名

    def read(self, path: Path):
        if not path.exists():
            return
        for line in path.read_text(encoding='utf-8').splitlines():
            stripped = line.strip()
            if not stripped.startswith('|'):
                continue
            cells = _split_cells(stripped)
            if len(cells) < 2 or _is_separator(cells):
                continue
            ds = _ids(DS_PATTERN, cells[0])
            if not ds or not ds[0].startswith('DS-TS-'):
                continue
            qualified = cells[1].strip('`').strip()
            if qualified:
                self.ts_rows[ds[0]].append(qualified)


class TestCase:
    __slots__ = ('classname', 'name', 'file', 'status', 'base_name', 'class_simple', 'module_path', 'stamp', 'source')

    def __init__(self, classname: str, name: str, file_attr: str, status: str, stamp: Optional[datetime] = None):
        self.stamp = stamp  # この testcase を出した testsuite の時刻
        self.source = ''    # この testcase を出した XML の名前
        self.classname = classname
        self.name = name
        self.file = file_attr.replace('\\', '/') if file_attr else ''
        self.status = status  # pass / fail / skip
        # vitest と Playwright は classname にテストファイルのパスを入れる（"e2e/order.spec.ts"）
        if not self.file and _looks_like_source_path(classname):
            self.file = classname.replace('\\', '/')
            classname = ''
        # pytest "[param]"、go "/subtest"、NUnit "(引数)" を除いた名前。LuaUnit は name の先頭に "classname." を付ける
        if classname and name.startswith(classname + '.'):
            name = name[len(classname) + 1:]
        base = re.split(r'[\[/(]', name, maxsplit=1)[0].strip()
        self.base_name = base
        # pytest の classname "e2e.test_x.TestFoo" / Java "com.example.OrderTest"
        # go test の classname はパッケージのパス（"example.com/app/e2e"）なのでファイルもクラスも不明
        # jest の classname はテストの題（空白を含む文）で、ファイルもクラスも分からない
        if '/' in classname or ' ' in classname.strip():
            parts = []
        else:
            parts = classname.split('.') if classname else []
        self.class_simple = parts[-1] if parts else ''
        self.module_path = '/'.join(parts)  # "e2e/test_x/TestFoo" → ファイル候補の前方一致に使う

    def matches_file(self, rel_file: str) -> bool:
        """testcase がそのテストファイルのものか（ファイルが分かる形式のときだけ真）"""
        rel = rel_file.replace('\\', '/')
        if self.file:
            return self.file == rel or self.file.endswith('/' + rel) or rel.endswith('/' + self.file)
        if not self.module_path:
            return False
        stem = re.sub(r'\.[A-Za-z0-9]+$', '', rel)  # "e2e/test_x.py" → "e2e/test_x"
        # classname "e2e.test_x.TestFoo"（pytest）や "test_x.TestFoo"（unittest discover -s e2e）の
        # 先頭から何個かをつないだものが、ファイルのパス（拡張子なし）に一致するか末尾一致すれば同じファイル
        parts = self.module_path.split('/')
        for n in range(len(parts), 0, -1):
            prefix = '/'.join(parts[:n])
            if stem == prefix or stem.endswith('/' + prefix):
                return True
        # クラス名とファイル名をそろえる言語（C#・Java・Kotlin・Swift など）: classname は名前空間で、フォルダと一致しないことがある
        return bool(self.class_simple) and stem.rsplit('/', 1)[-1] == self.class_simple

    def file_known(self) -> bool:
        return bool(self.file) or bool(self.module_path)


def _looks_like_source_path(classname: str) -> bool:
    """classname がテストファイルのパスか（拡張子がソースのもので、フォルダの区切りがあるか、テストファイルの名前の形）"""
    if not classname or ' ' in classname:
        return False
    suffix = Path(classname).suffix.lower()
    if suffix not in source_scanner.LANG_BY_EXT and suffix not in source_scanner.UNSCANNED_SOURCE_EXTS:
        return False
    return '/' in classname or '\\' in classname or source_scanner.is_test_file(Path(classname))


def _read_nunit3(root, stamp: Optional[datetime]) -> List['TestCase']:
    """NUnit 3 形式（NUnit、Unity Test Framework）の test-case を読む"""
    out: List[TestCase] = []
    for tc in root.iter('test-case'):
        result = (tc.get('result') or '').lower()
        status = 'pass' if result in ('passed', 'warning') else 'fail' if result == 'failed' else 'skip'
        method = tc.get('methodname') or tc.get('name') or ''
        full = tc.get('fullname') or ''
        # fullname は「名前空間.クラス.メソッド(引数)」。メソッドより前がクラスの完全な名前
        head = full.split('(', 1)[0]
        classname = head.rsplit('.', 1)[0] if '.' in head else (tc.get('classname') or '')
        out.append(TestCase(classname, tc.get('name') or method, '', status, stamp))
    return out


def _suite_cases(root, path: Path):
    """(testcase, 時刻) を順に返す。時刻は、その testcase を持つ testsuite のもの。無ければ外側のもの、それも無ければ、
    XML の中で最も古い時刻（1 つも無ければファイルの更新時刻）"""
    stamps = [s for s in (_parse_timestamp(e.get('timestamp') or '', path) for e in root.iter() if e.get('timestamp')) if s]
    fallback = min(stamps) if stamps else datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)

    def walk(node, stamp):
        own = _parse_timestamp(node.get('timestamp') or '', path) if node.get('timestamp') else None
        stamp = own or stamp
        for child in node:
            tag = child.tag.split('}')[-1]
            if tag == 'testcase':
                yield child, stamp or fallback
            elif tag in ('testsuite', 'testsuites'):
                yield from walk(child, stamp)
    yield from walk(root, None)


def read_junit(paths: List[Path]) -> List[TestCase]:
    """testcase を読む。同じ testcase（classname・name・file が同じ）が複数の XML にあれば、時刻の新しいほうだけを残す。
    1 つの XML の中に 2 つあれば（本体は合格して後片付けで失敗したときなど）、悪いほうを残す"""
    latest: Dict[Tuple[str, str, str], TestCase] = {}
    rank = {'pass': 0, 'skip': 1, 'fail': 2}
    for path in paths:
        try:
            tree = ET.parse(str(path))
        except ET.ParseError as e:
            print(f"警告: JUnit XML を読めません: {path}: {e}")
            continue
        root = tree.getroot()
        found: List[TestCase] = []
        if root.tag in ('test-run', 'test-suite'):
            started = _parse_timestamp(root.get('start-time') or '', path) if root.get('start-time') else None
            found = _read_nunit3(root, started or datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc))
        else:
            for tc, stamp in _suite_cases(root, path):
                status = 'pass'
                for child in tc:
                    tag = child.tag.split('}')[-1]
                    if tag in ('failure', 'error'):
                        status = 'fail'
                        break
                    if tag == 'skipped':
                        status = 'skip'
                found.append(TestCase(tc.get('classname', '') or '', tc.get('name', '') or '', tc.get('file', '') or '', status, stamp))
        for case in found:
            case.source = path.name
            key = (case.classname, case.name, case.file)
            old = latest.get(key)
            if old is not None and old.source == case.source:
                if rank[case.status] >= rank[old.status]:
                    latest[key] = case
            elif old is None or old.stamp is None or case.stamp >= old.stamp:
                latest[key] = case
    return list(latest.values())


def _parse_timestamp(text: str, near: Optional[Path] = None) -> Optional[datetime]:
    """結果の XML の時刻を読む。時刻帯の無い時刻は、その場所の時刻で書く実行器（pytest の古い版など）と、協定世界時で書く
    実行器（.NET の JUnit 形式の出力など）があるので、両方で読んで、結果のファイル（near）の更新時刻に近いほうを採る"""
    text = text.strip()
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is not None:
        return dt
    local = dt.astimezone()
    if near is None:
        return local
    try:
        written = datetime.fromtimestamp(near.stat().st_mtime, tz=timezone.utc)
    except OSError:
        return local
    utc = dt.replace(tzinfo=timezone.utc)
    return min((local, utc), key=lambda c: abs((written - c).total_seconds()))


def newest_mtime(dirs: List[Path]) -> Optional[datetime]:
    newest = None
    for d in dirs:
        if not d.exists():
            continue
        if d.is_file():
            try:
                m = datetime.fromtimestamp(d.stat().st_mtime, tz=timezone.utc)
                if newest is None or m > newest:
                    newest = m
            except OSError:
                pass
            continue
        for root, subdirs, files in os.walk(d):
            subdirs[:] = [s for s in subdirs if s != 'results' and not source_scanner.is_skipped_dir(Path(root) / s)]
            for f in files:
                p = Path(root) / f
                try:
                    m = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
                except OSError:
                    continue
                if newest is None or m > newest:
                    newest = m
    return newest


def mapped_files(tmap: 'TraceMap') -> Set[str]:
    """対応表の DS-TS の行が指すテストファイル"""
    return {q.split('::', 1)[0] for rows in tmap.ts_rows.values() for q in rows}


def lower_files(design: 'Design', tmap: 'TraceMap') -> Set[str]:
    """単体テスト・結合テストの DS-TS の行が指すファイル"""
    lower = design.lower()
    return {q.split('::', 1)[0] for ds, rows in tmap.ts_rows.items() if ds in lower for q in rows}


def lower_state(record: dict, prints: Dict[str, str], results: Path, commands: List[str]) -> Tuple[str, List[str]]:
    """流した記録から見た、単体テスト・結合テストの状態と、要再実行の原因のファイル"""
    entry = record.get('lower')
    if not entry or entry['commands'] != commands or any(e2e_state.file_hash(results / x) != h for x, h in entry['xml'].items()):
        return '未実行', []
    causes = set(entry['during']) | set(e2e_state.changed_paths(record['snapshots'].get(entry['snapshot'], {}), prints))
    if causes:
        return '要再実行', sorted(causes)
    return ('不合格' if entry['failed'] else '合格' if entry['counts']['pass'] else '未実行'), []


def release_files(design: 'Design', tmap: 'TraceMap', impact: e2e_state.Impact) -> Set[str]:
    """「公開前」のテストファイル。結ばれた DS-TS がすべて「公開前」のものと、設定の release_tests に当たるもの"""
    owners: Dict[str, Set[str]] = defaultdict(set)
    for ds, rows in tmap.ts_rows.items():
        for q in rows:
            owners[q.split('::', 1)[0]].add(ds)
    globs = impact.config.get('release_tests') or []
    return {t for t in impact.test_files if any(e2e_state.glob_match(t, g) for g in globs)
            or (owners.get(t) and owners[t] <= design.release)}


def mixed_files(design: 'Design', tmap: 'TraceMap') -> List[str]:
    """「毎回」と「公開前」の DS-TS の両方に結ばれたテストファイル（ファイルごとに流すので、分けて流せない）"""
    owners: Dict[str, Set[str]] = defaultdict(set)
    for ds, rows in tmap.ts_rows.items():
        for q in rows:
            owners[q.split('::', 1)[0]].add(ds)
    return sorted(t for t, ds in owners.items() if ds & design.release and ds - design.release)


MIXED_HELP = "「毎回」と「公開前」のシナリオが同じテストファイルにあるので、分けて流せない（「公開前」のテストを別のファイルに移す）"


def own_cases(test: str, cases: List['TestCase'], sharers: List[str], tests: Iterable[str]) -> Tuple[List['TestCase'], List['TestCase']]:
    """1 つの XML の testcase を、(このテストファイルのもの, ほかのテストファイルのもの) に分ける。sharers は、この XML を記録に持つ
    テストファイル。ファイルの分からない testcase（go test など）は、この XML を持つファイルのものとして扱う"""
    tests = [t for t in tests if t != test]
    own, unknown, foreign = [], [], []
    for c in cases:
        (own if c.matches_file(test) else foreign if any(c.matches_file(t) for t in tests) else unknown).append(c)
    if len(sharers) > 1:
        return own + unknown, foreign
    return (own + unknown, foreign) if own or unknown else (foreign, [])


def file_state(test: str, record: dict, impact: e2e_state.Impact, results: Path) -> Tuple[str, List[str]]:
    """流した記録から見た、テストファイルの状態と、要再実行の原因のファイル"""
    entry = record['files'].get(test)
    if not entry or (entry['xml'] and e2e_state.file_hash(results / entry['xml']) != entry['xml_hash']):
        return '未実行', []
    causes = list(entry.get('during') or [])
    causes += impact.causes(test, e2e_state.changed_paths(record['snapshots'].get(entry['snapshot'], {}), impact.prints))
    if causes:
        return '要再実行', sorted(set(causes))
    if entry['failed']:
        return '不合格', []
    return ('未実行' if entry['counts']['skip'] or not entry['counts']['pass'] else '合格'), []


def missing_tests(rel: str, cases: List['TestCase']) -> List[str]:
    """テストファイルに定義があるのに、結果に無いテストの名前（Python と Go だけ。ほかは結果の名前が定義の名前と限らない）"""
    try:
        text = Path(rel).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return []
    names: List[str] = []
    if rel.endswith('.py'):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return []
        for node in tree.body:
            for f in [node] + (list(node.body) if isinstance(node, ast.ClassDef) else []):
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith('test') \
                        and (f is not node or f.name.startswith('test_')):
                    names.append(f.name)
    elif rel.endswith('_test.go'):
        names = re.findall(r'^func\s+(Test[A-Z0-9_]\w*)\s*\(\s*\w+\s+\*testing\.T\s*\)', text, re.M)
    have = {c.base_name for c in cases}
    return [n for n in dict.fromkeys(names) if n not in have]


def overlay_change(pointer: Path, req: Optional['Requirements'], design: 'Design') -> Optional[str]:
    """進行中の変更（変更要件定義書・変更設計書）を重ねる。表示する文を返す"""
    if not pointer.exists():
        return None
    first = pointer.read_text(encoding='utf-8').splitlines()
    change_dir = Path(first[0].strip()) if first and first[0].strip() else None
    if not change_dir:
        return None
    creq = change_dir / 'change_requirements.md'
    cdes = change_dir / 'change_detail_design.md'
    deleted_rq: Set[str] = set()
    if creq.exists():
        deleted_rq = _deleted_ids(creq, RQ_PATTERN)
        if req is not None:
            req.read(creq)
            req.drop(deleted_rq)
    if cdes.exists():
        design.read(cdes)
        deleted_ds = {d for d in _deleted_ids(cdes, DS_PATTERN) if d.startswith('DS-TS-')}
        design.drop(deleted_ds, deleted_rq)
    if not creq.exists() and not cdes.exists() and (change_dir / 'bug_report.md').exists():
        return f"進行中の変更: {change_dir}（不具合修正。変更する文書が無いので正本だけで判定）"
    return f"進行中の変更: {change_dir}（変更要件定義書・変更設計書の [追加] の行を重ね、[削除] の ID を外して判定）"


class TestFiles:
    """テストのディレクトリのファイル（結果の置き場所 results/ を除く）。classname がどのファイルも指さない testcase を、
    name が 1 つのファイルにだけあるときにそのファイルへ結ぶために使う"""

    def __init__(self, test_dirs: List[str], files: Iterable[str] = ()):
        self.texts: Dict[str, str] = {}
        for name in files:
            try:
                self.texts[name] = Path(name).read_text(encoding='utf-8')
            except (OSError, UnicodeDecodeError):
                continue
        for d in test_dirs:
            base = Path(d)
            if not base.is_dir():
                continue
            for f in sorted(base.rglob('*')):
                if not f.is_file() or 'results' in f.relative_to(base).parts[:-1] or f.suffix.lower() == '.xml':
                    continue
                try:
                    self.texts[f.as_posix()] = f.read_text(encoding='utf-8')
                except (OSError, UnicodeDecodeError):
                    continue
        self._owner: Dict[str, Optional[str]] = {}

    def resolve_busted(self, cases: List['TestCase']) -> None:
        """busted の classname（"e2e/sub.cancel_spec_lua:12"）が指すテストファイルを、testcase のファイルにする"""
        forms = {}
        for f in self.texts:
            parent, _, fname = f.rpartition('/')
            forms[(parent + '.' if parent else '') + fname.replace('.', '_')] = f
        for c in cases:
            m = re.fullmatch(r'(?:\./)?(.+):\d+', c.classname)
            if c.file or not m:
                continue
            hit = forms.get(m.group(1)) or next((f for k, f in forms.items() if m.group(1).endswith('/' + k)), None)
            if hit:
                c.file, c.class_simple, c.module_path = hit, '', ''

    def points_nowhere(self, case: 'TestCase') -> bool:
        """classname などから読んだファイルの手がかりが、どのテストファイルにも当たらない"""
        return bool(self.texts) and not any(case.matches_file(f) for f in self.texts)

    def only_file_with(self, name: str) -> Optional[str]:
        """name を単語として含むテストファイルが 1 つだけなら、そのパス"""
        if name not in self._owner:
            pat = re.compile(r'(?<![\w])' + re.escape(name) + r'(?![\w])')
            hits = [f for f, t in self.texts.items() if pat.search(t)]
            self._owner[name] = hits[0] if len(hits) == 1 else None
        return self._owner[name]


def match_cases(qualified: str, cases: List[TestCase], test_files: Optional[TestFiles] = None) -> List[TestCase]:
    """対応表の修飾名に結べる testcase"""
    if '::' not in qualified:
        return [c for c in cases if c.matches_file(qualified)]
    rel, tail = qualified.split('::', 1)
    if '.' in tail:
        cls, name = tail.split('.', 1)
    else:
        cls, name = '', tail
    out = []
    for c in cases:
        if c.base_name != name:
            continue
        if cls and c.class_simple and c.class_simple != cls:
            continue
        if c.file_known() and not c.matches_file(rel) and not (cls and c.class_simple == cls):
            # classname がどのテストファイルも指さない（LuaUnit の "[TestFunctions]" など）ときは、name のあるファイルが 1 つだけなら結ぶ
            if not (test_files and test_files.points_nowhere(c) and test_files.only_file_with(name) == rel):
                continue
        out.append(c)
    return out


UNMAPPED_HEADER = "| 実装要素（修飾名） | 対応表の DS-ID | 設計書に DS-ID があるか | 対応する RQ-ID | 要件定義書に RQ-ID があるか | 状態 |"
PASSED_VERDICTS = ('実装済み', '確認済み（手動）')


def unmapped_lines(req: 'Requirements', design: 'Design', design_path: Path, map_path: Path, src_dirs: List[str],
                   test_dirs: List[str], active_change: Optional[str], granularity: str) -> Optional[List[str]]:
    """未マッピング一覧の行と件数の行。対応表チェックと同じ読み方で、対応表・設計書・要件定義書を逆にたどる。

    設計書か対応表が無ければ None。
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import trace_map_checker as tmc
    except ImportError:
        return None
    change_design = tmc.resolve_active_change(Path(active_change)) if active_change else None
    if change_design is not None and not change_design.exists():
        change_design = None
    checker = tmc.TraceMapChecker(design_path, map_path, [Path(s) for s in src_dirs], Path.cwd().resolve(),
                                  change_design, [Path(t) for t in test_dirs], granularity)
    checker.run()
    if not design_path.exists() or not map_path.exists():
        return None
    lines: List[str] = []
    for qualified in checker.unregistered:
        lines.append(f"| `{qualified}` | なし | ― | ― | ― | 対応表未登録 |")
    for ds, qualified in checker.rows:
        if ds.startswith('DS-TS-'):
            continue
        if ds not in checker.design_ids:
            lines.append(f"| `{qualified}` | `{ds}` | なし | ― | ― | 設計未定義 |")
            continue
        if not design.ds_to_rq:
            continue
        rqs = sorted(design.ds_to_rq.get(ds, set()))
        missing = [r for r in rqs if r not in req.all_ids]
        if not rqs:
            lines.append(f"| `{qualified}` | `{ds}` | あり | なし | ― | 要件未定義 |")
        elif missing:
            lines.append(f"| `{qualified}` | `{ds}` | あり | {', '.join(f'`{r}`' for r in missing)} | なし | 要件未定義 |")
    if not lines:
        lines.append("| 該当なし | ― | ― | ― | ― | ― |")
    lines.append("")
    if checker.unregistered:
        lines.append(f"要件なし（作りすぎ）: 「対応表未登録」の {len(checker.unregistered)} 行のうち、設計書に合う DS-ID が無いものを数えて書く")
    else:
        lines.append("要件なし（作りすぎ）: 0 件")
    return lines


def print_changes(states, record: dict, impact: Optional[e2e_state.Impact], warnings: List[str]) -> None:
    """流したあとに変わったファイルと、流し直すテストファイル、宣言で外したテストを出す"""
    if not states or impact is None:
        return
    causes: Dict[str, Set[str]] = defaultdict(set)
    spared: Dict[str, Set[str]] = defaultdict(set)
    for t in states:
        for p in states[t][1]:
            causes[p].add(t)
        for p in e2e_state.changed_paths(record['snapshots'].get(record['files'][t]['snapshot'], {}), impact.prints):
            if p not in states[t][1] and not impact.is_test_file(p):
                spared[p].add(t)
    again = sorted(t for t in states if states[t][0] == '要再実行')
    if again:
        print("\n要再実行の原因のファイル")
        for p in sorted(causes, key=lambda x: (-len(causes[x]), x))[:20]:
            print(f"  {p}（{len(causes[p])} ファイル）")
        if len(causes) > 20:
            print(f"  ほか {len(causes) - 20} 件")
        print(f"流し直すテストファイル（{len(again)} 件。`python3 scripts/isdd/e2e_run.py` で流れる）")
        for t in again:
            print(f"  {t}")
        warnings.append(f"流したあとにコードが変わったテストファイルが {len(again)} 件ある（`python3 scripts/isdd/e2e_run.py` で流し直す）")
    if spared:
        everyone = {t for ts in spared.values() for t in ts}
        print(f"\n宣言（{e2e_state.INPUTS.as_posix()}）によって流し直しから外したテストファイル: {len(everyone)} 件")
        for p in sorted(spared):
            print(f"  {p} が変わったが、{len(spared[p])} 件は使わないと宣言されている（理由: {impact.reason(p) or '名前で参照していない'}）")
    for note in dict.fromkeys(impact.notes):
        print(f"  注意: {note}")


def unstable_tests(states, record: dict) -> List[str]:
    out = []
    for t in sorted(states):
        entry = record['files'][t]
        out += [f"{name if '（' not in name else t + name} {n} 回" for name, n in sorted((entry.get('fails') or {}).items())
                if name not in entry['failed'] and states[t][0] != '要再実行']
    return out


def reused_line(record: dict, files: List[str]) -> str:
    """最終報告の「チェッカーの結果」に写す、流した E2E と前の結果を使った E2E の件数"""
    if not files:
        return ''
    runs = {t: record['files'][t].get('run') or 0 for t in files}
    latest = sorted(t for t in runs if runs[t] == max(runs.values()))
    names = '' if len(latest) == len(files) else f"（{'、'.join(latest[:5])}{' ほか' if len(latest) > 5 else ''}）"
    return f"- E2E: 最後の実行で流した {len(latest)} ファイル{names}、それより前の結果を使った {len(files) - len(latest)} ファイル"


def report_notes(rows_out, unstable: List[str], stages: Dict[str, str]) -> List[str]:
    """判定の表と一緒に、最終報告へ写す行"""
    late = sum(1 for r in rows_out if r[4] == RELEASE_VERDICT)
    notes = []
    if stages:
        kinds = defaultdict(int)
        for kind in stages.values():
            kinds[kind] += 1
        notes.append("確かめた段階: " + '、'.join(f"{' と'.join(k.split('、')).replace('結合 と', '結合と')}{' だけ' if '、' not in k else ''} {n} 件" for k, n in sorted(kinds.items(), key=lambda x: -x[1])))
    if late:
        notes.append(f"{RELEASE_VERDICT}: {late} 件（時間のかかるシナリオなど、設計書 8-2 で「公開前」に分けたもの。公開の前に流して確かめる）")
    if unstable:
        notes.append(f"不安定なテスト（同じ中身で一度落ち、流し直すと合格した）: {'、'.join(unstable)}")
    return notes


def print_notes(notes: Iterable[str]) -> None:
    for note in notes:
        print(note + '\n')


def print_report_part(unmapped: Optional[List[str]], rows_out, notes: Iterable[str] = (), reused: str = '') -> None:
    """最終報告にそのまま貼る部分（見出しと表）を出す。rows_out が None なら受け入れ判定を省いた回"""
    print("\n最終報告に貼る部分（見出しと表をこのまま貼る。行を足すのは、スクリプトが読めない実装要素（画面・設定項目）だけ）")
    print("-" * 50)
    if reused:
        print(f"見出し「チェッカーの結果」に、ほかのチェッカーの行と並べて写す行:\n\n{reused}\n")
    print("### 未マッピング一覧\n")
    if unmapped is None:
        print("設計書か対応表が無いので、一覧を作れません。")
    else:
        print(UNMAPPED_HEADER)
        print("|---|---|---|---|---|---|")
        for line in unmapped:
            print(line)
    if rows_out is None:
        return
    print("\n### 要件ごとの実装済み判定\n")
    rest = [r for r in rows_out if r[4] not in PASSED_VERDICTS]
    print_notes(notes)
    if not rest:
        print(f"{len(rows_out)} 件すべて合格")
        return
    print("| RQ-ID | RQ-TS | DS-TS | テスト | 結果 |")
    print("|---|---|---|---|---|")
    for rq, ts, ds, tests, verdict in rest:
        print(f"| `{rq}` | {ts} | {ds} | {tests} | {verdict} |")


def isolated_run_warning(xml_paths: List[Path], outside: List[str]) -> Optional[str]:
    """外部連携のあるプロジェクトで、E2E の結果が、認証情報の無い複製での実行（e2e_isolated.py）のものかを確かめる。
    outside は、作業中のフォルダで流した記録のあるテストファイル"""
    profile = Path('scripts') / 'isdd' / 'completeness.json'
    runner = Path('scripts') / 'isdd' / 'e2e_isolated.py'
    if not xml_paths or not profile.is_file() or not runner.is_file():
        return None
    try:
        if not json.loads(profile.read_text(encoding='utf-8')).get('external'):
            return None
    except (ValueError, OSError):
        return None
    how = "`scripts/isdd/e2e_run.json` の isolated を書いて `python3 scripts/isdd/e2e_run.py` で回し直す（e2e_isolated.py で直接回してもよい）"
    record = xml_paths[0].parent / 'isolated_run.json'
    try:
        at = float(json.loads(record.read_text(encoding='utf-8'))['at'])
    except (ValueError, OSError, KeyError, TypeError):
        return f"外部連携があるのに、E2E を認証情報の無い複製で回した記録（{record}）が無い。{how}"
    if outside:
        return f"認証情報の無い複製で流していないテストがある: {', '.join(outside[:5])}{' ほか' if len(outside) > 5 else ''}。{how}"
    newest = max(p.stat().st_mtime for p in xml_paths)
    if newest - at > 5:
        return f"E2E の結果が、認証情報の無い複製での実行（{record}）より新しい（作業中のフォルダで回し直されている）。{how}"
    return None


def main() -> int:
    args = sys.argv[1:]
    positional: List[str] = []
    junit_patterns: List[str] = []
    src_dirs: List[str] = []
    test_dirs: List[str] = []
    strict = False
    at_release = False
    active_change: Optional[str] = None
    granularity = 'function'
    i = 0
    while i < len(args):
        a = args[i]
        if a == '--strict':
            strict = True
        elif a == '--release':
            at_release = True
        elif a in ('--junit', '--src', '--tests', '--active-change', '--granularity'):
            if i + 1 >= len(args):
                print(f"エラー: {a} に値がありません")
                return 2
            v = args[i + 1]
            i += 1
            if a == '--junit':
                junit_patterns.append(v)
            elif a == '--src':
                src_dirs.append(v)
            elif a == '--tests':
                test_dirs.append(v)
            elif a == '--granularity':
                granularity = v
            else:
                active_change = v
        elif a.startswith('--junit='):
            junit_patterns.append(a.split('=', 1)[1])
        else:
            positional.append(a)
        i += 1
    if len(positional) != 3:
        print(__doc__)
        return 2
    req_path, design_path, map_path = (Path(p) for p in positional)

    print("Acceptance Checker（受け入れ判定）\n" + "=" * 50)
    warnings: List[str] = []
    for p in (req_path, design_path, map_path):
        if not p.exists():
            warnings.append(f"ファイルが見つかりません: {p}")
    req = Requirements()
    req.read(req_path)
    design = Design()
    design.read(design_path)
    tmap = TraceMap()
    tmap.read(map_path)

    # 進行中の変更を重ねる
    overlaid = overlay_change(Path(active_change), req, design) if active_change else None
    if overlaid:
        print(overlaid)

    if test_dirs and not any(Path(d).exists() for d in test_dirs):
        print(f"テストディレクトリ（{', '.join(test_dirs)}）が無いので受け入れ判定を省く（E2E の有無は implementation_completeness_checker.py が確かめる）")
        if strict:
            print_report_part(unmapped_lines(req, design, design_path, map_path, src_dirs, test_dirs, active_change, granularity), None)
        return 0

    xml_paths: List[Path] = []
    for pat in junit_patterns:
        xml_paths.extend(Path(p) for p in sorted(glob.glob(pat, recursive=True)))
    # 流した記録（e2e_run.py）がある結果は、ファイルの中身で判定する
    root = Path.cwd()
    results_dir = Path(test_dirs[0]) / 'results' if test_dirs else (xml_paths[0].parent if xml_paths else Path('e2e') / 'results')
    record = e2e_state.load_record(results_dir)
    file_globs = e2e_state.file_targets(root)
    scope = e2e_state.Scope(src_dirs, test_dirs, file_globs, mapped_files(tmap))
    impact = e2e_state.Impact(root, scope, scope.prints(root) if record['files'] or (root / e2e_state.INPUTS).exists() else {},
                              mapped_files(tmap)) if test_dirs else None
    states: Dict[str, Tuple[str, List[str]]] = {}
    if impact and record['files']:
        states = {t: file_state(t, record, impact, results_dir) for t in record['files'] if t in impact.prints}
        states = {t: s for t, s in states.items() if not (record['files'][t]['xml']
                  and e2e_state.file_hash(results_dir / record['files'][t]['xml']) != record['files'][t]['xml_hash'])}
    if impact:
        warnings.extend(impact.errors)
    recorded: Dict[str, List[str]] = defaultdict(list)   # 結果の XML → 記録のあるテストファイル
    for t in states:
        if record['files'][t]['xml']:
            recorded[record['files'][t]['xml']].append(t)
    # 記録のあるテストファイルの結果は、その記録の XML だけから読む（同じ名前のテストが、別のファイルの結果に隠されないように）
    owner: Dict[int, str] = {}
    own: Dict[str, List[TestCase]] = {t: [] for t in states}
    strays: List[TestCase] = []       # 別のテストファイルの testcase の失敗
    for path in (p for p in xml_paths if p.name in recorded):
        for t in recorded[path.name]:
            mine, foreign = own_cases(t, read_junit([path]), recorded[path.name], impact.test_files)
            for c in mine:
                owner[id(c)] = t
                if len(recorded[path.name]) == 1 and not c.matches_file(t):   # 結果にファイルが出ない形式（go test など）
                    c.file = t
            own[t] = mine
            if len(recorded[path.name]) == 1:
                strays.extend(c for c in foreign if c.status == 'fail')
    # 記録の無い結果のうち、記録のあるテストファイルのもの（別のコマンドで流した分）は、記録より新しいときだけ使う
    latest_record = max((record['files'][t]['started'] for t in states), default=0.0)
    covered_all = bool(states) and impact is not None and all(t in states for t in impact.test_files)
    plain: List[TestCase] = []
    for c in read_junit([p for p in xml_paths if p.name not in recorded and not e2e_state.is_own_result(p.name)]):
        mine_t = next((t for t in states if c.matches_file(t)), '')
        at = c.stamp.timestamp() if c.stamp else 0.0
        if mine_t:
            if at > record['files'][mine_t]['started'] + record['files'][mine_t]['seconds']:
                own[mine_t] = [o for o in own[mine_t] if (o.classname, o.name) != (c.classname, c.name)] + [c]
        elif not (covered_all and at <= latest_record):
            plain.append(c)
    cases = [c for t in own for c in own[t]] + strays + plain
    crashed = {t for t in states if record['files'][t]['exit_code'] and record['files'][t]['failed']
               and record['files'][t]['counts']['fail'] == 0}

    def pool(q: str) -> List[TestCase]:
        """対応表の行の判定に使う testcase"""
        rel = q.split('::', 1)[0]
        return own[rel] if rel in states else plain

    test_files = TestFiles(test_dirs)
    test_files.resolve_busted(cases)

    # 単体テスト・結合テスト。流した記録のある結果だけを使う
    lower_ts = design.lower()
    lower_paths = lower_files(design, tmap)
    lower_cases: List[TestCase] = []
    lower_verdict, lower_causes, lower_crash = '未実行', [], False
    lower_tests = test_files
    lower_commands = [c for c in impact.config.get('lower_commands') or [] if c.strip()] if impact else []
    if lower_commands:
        lower_scope = e2e_state.LowerScope(src_dirs, test_dirs, lower_paths, file_globs)
        prints = lower_scope.prints(root)
        lower_verdict, lower_causes = lower_state(record, prints, results_dir, lower_commands)
        if lower_verdict != '未実行' or (record.get('lower') or {}).get('commands') == lower_commands:
            for x, h in (record.get('lower') or {}).get('xml', {}).items():
                if e2e_state.file_hash(results_dir / x) == h:
                    lower_cases += read_junit([results_dir / x])   # 別の XML の同じ名前のテストに隠されないように、1 枚ずつ読む
            lower_crash = any(name.startswith('（終了コード') for name in record['lower']['failed'])
        lower_tests = TestFiles([], [p for p in prints if source_scanner.is_test_file(Path(p)) or p in lower_paths])
        lower_tests.resolve_busted(lower_cases)
    elif lower_ts:
        warnings.append(f"設計書 8-2 に単体テスト・結合テストで確かめるシナリオがあるのに、{e2e_state.CONFIG.as_posix()} の lower_commands が空"
                        "（詳細設計書 8-1 の実行コマンドを書いて `python3 scripts/isdd/e2e_run.py` で流す）")
    print(f"結果ファイル: {len(xml_paths)} 件、testcase: {len(cases)} 件" + (f"、単体テスト・結合テストの testcase: {len(lower_cases)} 件" if lower_commands else ''))

    build_files = [root / f for f in scope.files(root) if f not in scope.untracked and impact.declared(f) != set()
                   and (scope.outside(f) or e2e_state.is_build_file(f) or scope.in_files(f))] if test_dirs and plain else []
    code_newest = newest_mtime([Path(d) for d in src_dirs + test_dirs] + build_files) if plain else None
    stale_plain = False

    def is_stale(c: TestCase) -> bool:
        nonlocal stale_plain
        if id(c) in owner:
            return states[owner[id(c)]][0] == '要再実行'
        # timestamp を秒で丸める実行系があるので、2 秒の猶予を置く
        old = bool(c.stamp and code_newest and (code_newest - c.stamp).total_seconds() > 2)
        stale_plain = stale_plain or old
        return old

    def owned_by(c: TestCase, rel: str) -> bool:
        return rel in states and c.source == record['files'][rel]['xml']

    def row_verdict(q: str, found: List[TestCase]) -> str:
        rel = q.split('::', 1)[0]
        if rel in crashed and states[rel][0] != '要再実行' or '::' not in q and any(owned_by(c, rel) for c in strays) or any(c.status == 'fail' for c in found):
            return '不合格'
        if not found or any(c.status == 'skip' for c in found):
            return '未実行'
        if '::' not in q:
            missing = missing_tests(rel, found)
            if missing:
                partial_rows.append(f"{rel}（結果が無い: {', '.join(missing[:5])}{' ほか' if len(missing) > 5 else ''}）")
                return '未実行'
        return '要再実行' if any(is_stale(c) for c in found) else '合格'

    def lower_row_verdict(q: str, found: List[TestCase]) -> str:
        if lower_verdict == '未実行':
            return '未実行'
        if lower_crash and lower_verdict != '要再実行' or any(c.status == 'fail' for c in found):
            return '不合格'
        if not found or any(c.status == 'skip' for c in found):
            return '未実行'
        missing = missing_tests(q, found) if '::' not in q else []
        if missing:
            partial_rows.append(f"{q}（結果が無い: {', '.join(missing[:5])}{' ほか' if len(missing) > 5 else ''}）")
            return '未実行'
        return '要再実行' if lower_verdict == '要再実行' else '合格'

    e2e_scope = e2e_state.Scope([], test_dirs)
    misplaced: List[str] = []
    partial_rows: List[str] = []
    matched: Set[int] = set()
    if req.tested and not req.has_verify_column:
        warnings.append("要件定義書 第 7 章の表に「検証する要件ID」列が無い（要件ごとの判定ができない）")

    # DS-TS ごとの判定
    ts_result: Dict[str, str] = {}
    ts_tests: Dict[str, List[str]] = defaultdict(list)
    skipped_rows: List[str] = []
    for ds in sorted(design.all_ds_ts):
        rows = tmap.ts_rows.get(ds, [])
        if not rows:
            ts_result[ds] = '未実行'
            continue
        # 行（テスト関数かテストファイル）ごとに判定してからまとめる。1 行の合格で、ほかの行の未実行を隠さない
        row_results: List[str] = []
        for q in rows:
            ts_tests[ds].append(q)
            if ds in design.stages and e2e_scope.in_tests(e2e_state.norm(q.split('::', 1)[0])) == (ds in lower_ts):
                misplaced.append(f"{ds}（{design.stages[ds]}）→ {q}")
            if ds in lower_ts:
                found = match_cases(q, lower_cases, lower_tests)
                matched.update(id(c) for c in found)
                row_results.append(lower_row_verdict(q, found))
                if any(c.status == 'skip' for c in found):
                    skipped_rows.append(q)
                continue
            found = match_cases(q, pool(q), test_files)
            matched.update(id(c) for c in found + match_cases(q, plain, test_files))
            row_results.append(row_verdict(q, found))
            if found and any(c.status == 'skip' for c in found) and (at_release or ds not in design.release):
                skipped_rows.append(q)
        for verdict in ('不合格', '未実行', '要再実行', '合格'):
            if verdict in row_results:
                ts_result[ds] = verdict
                break

    # 結果はあるのに、ファイルが分からない形式のためにテストファイルの行へ結べなかったとき、出し方を案内する
    unmatched_file_rows = [q for ds, rows in ts_tests.items() for q in rows if '::' not in q
                           and not (match_cases(q, lower_cases, lower_tests) if ds in lower_ts else match_cases(q, pool(q), test_files))]
    if unmatched_file_rows and any(not c.file_known() for c in cases + lower_cases):
        warnings.append("結果の XML に、どのテストファイルの結果かが入っていない testcase がある（" + "、".join(unmatched_file_rows[:3])
                        + " に結べない）。jest-junit は addFileAttribute を \"true\" にする（環境変数 JEST_JUNIT_ADD_FILE_ATTRIBUTE=true）。"
                        "ほかの実行器は、testcase の file 属性か classname にテストファイルが出る設定にする")

    # 対応表のどの行にも結べない失敗。合格に見えないように出す
    waived_files = set() if at_release or not impact else release_files(design, tmap, impact)
    loose = sorted({f"{c.classname}.{c.name}".strip('.') for c in cases
                    if c.status == 'fail' and id(c) not in matched and not any(c.matches_file(t) for t in waived_files)}
                   | {f"{t}（終了コード {record['files'][t]['exit_code']}）" for t in crashed - waived_files if t not in mapped_files(tmap)}
                   | {f"{c.classname}.{c.name}".strip('.') for c in lower_cases if c.status == 'fail' and id(c) not in matched}
                   | {name for name in (record['lower']['failed'] if lower_crash else []) if name.startswith('（終了コード')})
    release_ts = {d for d in design.release if d in ts_result}
    waived = set() if at_release else release_ts    # 変更の完了では合格を求めない

    print("\nDS-TS ごとの判定")
    print("-" * 50)
    counts = defaultdict(int)
    for ds, r in ts_result.items():
        if ds not in waived:
            counts[r] += 1
        print(f"  {ds}: {'公開前（いまの結果: ' + r + '）' if ds in waived else r}" + (f"（{', '.join(ts_tests[ds])}）" if ts_tests[ds] else "（対応表に行が無い）"))
    if not ts_result:
        print("  8-2 の DS-TS が無い")
    if not xml_paths and (ts_result or req.tested):
        warnings.append("JUnit XML が 1 つも無い（8-4 の実行コマンドで E2E を回して e2e/results/ に結果を出す）")
    mixed = mixed_files(design, tmap)
    if mixed:
        warnings.append(f"{MIXED_HELP}: {', '.join(mixed)}")
    # 「公開前」のテストが古い・落ちていることでは、変更の完了を止めない
    late_files = release_files(design, tmap, impact) if impact else set()
    late_xml = {record['files'][t]['xml'] for t in late_files if t in states}
    in_use = {owner[id(c)] for c in cases if id(c) in owner} | crashed
    print_changes({t: s for t, s in states.items() if t in in_use and (at_release or t not in late_files)}, record, impact, warnings)
    if lower_causes:
        print("\n単体テスト・結合テストの要再実行の原因のファイル")
        for p in lower_causes[:20]:
            print(f"  {p}")
        if len(lower_causes) > 20:
            print(f"  ほか {len(lower_causes) - 20} 件")
        warnings.append("単体テスト・結合テストを流したあとにコードが変わった（`python3 scripts/isdd/e2e_run.py` で流し直す）")
    elif lower_commands and lower_verdict == '未実行':
        warnings.append("単体テスト・結合テストの結果が無い（`python3 scripts/isdd/e2e_run.py` で流す）")
    if misplaced:
        warnings.append("設計書 8-2 の「確かめる段階」と、テストの置き場所が合わない（E2E は E2E のディレクトリ、単体・結合はその外に置く）: "
                        + '、'.join(misplaced[:5]) + (' ほか' if len(misplaced) > 5 else ''))
    if not at_release:
        partial_rows = [r for r in partial_rows if r.split('（', 1)[0] not in late_files]
    if stale_plain:
        warnings.append("結果ファイルがコードより古い（E2E を回し直す）")
    if partial_rows:
        warnings.append("テストファイルの一部しか流していない: " + '、'.join(sorted(set(partial_rows))))
    if loose:
        warnings.append(f"対応表のどの行にも結べない失敗が {len(loose)} 件ある（対応表に行を足すか、テストを直す。もう無いテストなら、古い結果の XML を消す）: "
                        + '、'.join(loose[:10]) + (' ほか' if len(loose) > 10 else ''))
    if at_release and impact and impact.config.get('command'):
        full = record.get('full') or {}
        old = [t for t in impact.test_files if t not in late_files
               and (t not in states or record['files'][t]['started'] < full.get('started', float('inf')))]
        lower_old = lower_commands and ((record.get('lower') or {}).get('started') or 0) < full.get('started', float('inf'))
        if old or lower_old or not full.get('finished'):
            warnings.append("公開の前の判定には、全部を流し直した結果が要る（`python3 scripts/isdd/e2e_run.py --all`）。"
                            + (f"まだのテストファイル {len(old)} 件" if full else "--all で流した記録が無い"))
    isolated = isolated_run_warning([p for p in xml_paths if p.name not in late_xml],
                                    [t for t in states if t not in late_files and not record['files'][t].get('isolated')]
                                    + (['単体テスト・結合テスト'] if lower_cases and not record['lower'].get('isolated') else []))
    if isolated:
        warnings.append(isolated)
    if skipped_rows:
        warnings.append("skipped の testcase がある行は未実行として扱う（skip を外して実行する）: " + ', '.join(sorted(set(skipped_rows))))
    excluded_ts = sorted(r for r in design.excluded if r.startswith('RQ-TS-'))
    if excluded_ts:
        warnings.append("11-1 の除外要件にテスト用利用シナリオがある（シナリオは除外できない。吸収先の設計を確かめる DS-TS に結び直す）: " + ', '.join(excluded_ts))

    # 要件ごとの判定（RQ-TS → DS-TS、RQ-NF → DS-TS 直接）
    rq_to_ts: Dict[str, Set[str]] = defaultdict(set)  # RQ-* → RQ-TS
    for ts, rqs in req.ts_verifies.items():
        for r in rqs:
            rq_to_ts[r].add(ts)
    rqts_to_ds: Dict[str, Set[str]] = defaultdict(set)  # RQ-TS / RQ-NF → DS-TS
    for ds, rqs in design.ts_to_rq.items():
        for r in rqs:
            rqts_to_ds[r].add(ds)
    no_e2e = sorted(r for r, ds in rqts_to_ds.items() if r.startswith('RQ-TS-') and ds and ds <= lower_ts)
    if no_e2e:
        warnings.append("E2E の無いシナリオがある（代表の 1 つを確かめる E2E の DS-TS を、isdd-spec で設計に足す）: " + ', '.join(no_e2e))
    # 11-1 の除外要件も対象に残す（設計を吸収先にまとめても、要件を確かめる義務は残る）
    targets = set(req.tested) | set(req.optional) | {r for r in rq_to_ts if r.startswith(OPTIONAL_CATEGORIES)} \
        | {r for r in rqts_to_ds if r.startswith(OPTIONAL_CATEGORIES)} | {r for r in design.manual if r.startswith(OPTIONAL_CATEGORIES)}

    rows_out: List[Tuple[str, str, str, str, str]] = []
    rq_result: Dict[str, str] = {}
    rq_stages: Dict[str, str] = {}    # 要件 → 確かめた段階（「E2E、単体」など）。設計書に段階の列があるときだけ
    for rq in sorted(targets):
        ts_list = sorted(rq_to_ts.get(rq, set()))
        ds_list: Set[str] = set()
        for ts in ts_list:
            ds_list |= rqts_to_ds.get(ts, set())
        ds_list |= rqts_to_ds.get(rq, set())  # RQ-NF・RQ-DT・RQ-OP → DS-TS 直接
        later = sorted(ds_list & waived)
        results = [ts_result.get(d, '未実行') for d in sorted(ds_list) if d not in waived]
        manual_note = ''
        if not ts_list and not ds_list and rq.startswith(OPTIONAL_CATEGORIES):
            # テストの経路が無い RQ-NF・RQ-DT・RQ-OP は、8-5 の手動の確認を見る。それも無ければ「検証方法なし」として表に残す
            if rq in design.manual:
                method, done = design.manual[rq]
                verdict = '確認済み（手動）' if done else '未確認（手動）'
                manual_note = f"手動: {method}" if method else '手動'
            else:
                verdict = '検証方法なし'
        elif any(r == '不合格' for r in results):
            verdict = '不合格'
        elif later and all(r == '合格' for r in results):
            verdict = RELEASE_VERDICT
        elif not results or all(r == '未実行' for r in results):
            verdict = '未検証'
        elif all(r == '合格' for r in results):
            verdict = '実装済み'
        else:
            verdict = '未検証'  # 一部が未実行・要再実行
        rq_result[rq] = verdict
        if design.stages and ds_list and verdict == '実装済み':
            used = {design.stages.get(d, e2e_state.STAGE_E2E) for d in ds_list}
            rq_stages[rq] = '、'.join(s for s in (e2e_state.STAGE_E2E, '結合', '単体') if s in used)
        tests = []
        for d in sorted(ds_list):
            tests.extend(ts_tests.get(d, []))
        rows_out.append((rq, ', '.join(f'`{t}`' for t in ts_list) or '―',
                         ', '.join(f'`{d}`' for d in sorted(ds_list)) or '―',
                         ', '.join(f'`{t}`' for t in tests) or manual_note or '―', verdict))

    unstable = unstable_tests(states, record)
    if lower_verdict == '合格':
        unstable += [f"{name} {n} 回" for name, n in sorted(record['lower']['fails'].items())]
    notes = report_notes(rows_out, unstable, rq_stages)
    reused = reused_line(record, [t for t in states if t not in late_files and states[t][0] != '要再実行'])
    print("\n### 要件ごとの実装済み判定\n")
    print_notes(notes)   # 末尾の「最終報告に貼る部分」でなく、この表が報告に写されることもある
    print("| RQ-ID | RQ-TS | DS-TS | テスト | 結果 |")
    print("|---|---|---|---|---|")
    if rows_out:
        for rq, ts, ds, tests, verdict in rows_out:
            print(f"| `{rq}` | {ts} | {ds} | {tests} | {verdict}{f'（{rq_stages[rq]}）' if rq in rq_stages else ''} |")
    else:
        print("| 該当なし | ― | ― | ― | ― |")

    rq_counts = defaultdict(int)
    for v in rq_result.values():
        rq_counts[v] += 1

    print("\n結果レポート")
    print("-" * 50)
    print(f"  DS-TS: 合格 {counts['合格']} / 不合格 {counts['不合格']} / 未実行 {counts['未実行']} / 要再実行 {counts['要再実行']}（全 {len(ts_result)}）")
    print(f"  要件: 実装済み {rq_counts['実装済み']} / 不合格 {rq_counts['不合格']} / 未検証 {rq_counts['未検証']}（全 {len(rq_result)}）")
    if rq_counts['確認済み（手動）'] or rq_counts['未確認（手動）'] or rq_counts['検証方法なし']:
        print(f"  テスト以外: 確認済み（手動） {rq_counts['確認済み（手動）']} / 未確認（手動） {rq_counts['未確認（手動）']} / 検証方法なし {rq_counts['検証方法なし']}"
              "（RQ-NF・RQ-DT・RQ-OP。終了コードは変えない。未確認と検証方法なしはユーザーに示す）")
    if release_ts:
        late = defaultdict(int)
        for d in release_ts:
            late[ts_result[d]] += 1
        print(f"  公開前: シナリオ {len(release_ts)} 件（合格 {late['合格']} / 不合格 {late['不合格']} / 未実行 {late['未実行']} / 要再実行 {late['要再実行']}）"
              + ("" if at_release else f"、{RELEASE_VERDICT}の要件 {rq_counts[RELEASE_VERDICT]} 件（変更の完了は止めない。公開の前に --strict --release で確かめる）"))
    if unstable:
        print("  不安定（同じ中身で一度落ち、流し直すと合格した。終了コードは変えない）: " + '、'.join(unstable))
    for w in warnings:
        print(f"  警告: {w}")

    bad_ts = counts['不合格'] + counts['未実行'] + counts['要再実行']
    bad_rq = rq_counts['不合格'] + rq_counts['未検証']
    if bad_ts == 0 and bad_rq == 0 and not warnings:
        print("✓ 受け入れ判定に合格しました")
    elif strict:
        print("✗ 受け入れ判定に失敗しました（--strict）")
    if strict:
        print_report_part(unmapped_lines(req, design, design_path, map_path, src_dirs, test_dirs, active_change, granularity), rows_out, notes, reused)
    if bad_ts == 0 and bad_rq == 0 and not warnings:
        return 0
    if strict:
        return 1
    print("△ 受け入れ判定に未完了があります（--strict では失敗扱い）")
    return 0


if __name__ == '__main__':
    sys.exit(main())
