#!/usr/bin/env python3
"""
Trace Map Checker Script

目的:
  対応表（docs/trace_map.md）を介して、詳細設計書の設計ID（DS-*）と
  ソースコードのクラス・公開関数・モジュールの対応を検証する。
  コード側には ID を書かない方式（isdd v2.0.0 以降）の整合チェッカー。

使用方法:
  python3 trace_map_checker.py <detail_design.md> <trace_map.md> <source> [<source> ...] [--strict]
      [--active-change <ポインタファイル>] [--tests <テストディレクトリ>]... [--granularity function|class]
      [--exclude <相対パスのグロブ>]...

走査の範囲（<source> と --exclude）:
  <source> はディレクトリかファイル。ファイルを指定すると、そのファイルだけを走査する（大きな既存リポジトリの
  一部のファイルだけを isdd の対象にするとき）。--exclude は走査から外す相対パスのグロブ（例: src/legacy/*、
  src/vendor）。ディレクトリ名を書けばその配下全体を外す。範囲の外のファイルは「未登録」の警告にも
  「見つからない」のエラーにもならない（対応表の行が範囲の外を指せば「見つからない」のエラー）。

テストディレクトリ（--tests。既定の運用では e2e）:
  配下のファイルはすべてテストとみなす。ソースディレクトリの中のテストファイル（test_*.py など）も同じ扱い。
  テストファイルは DS-TS の行でだけ対応表に載せられる（DS-TS → e2e/test_order.py::test_cancel_order）。
  テストディレクトリが存在するときは、詳細設計書 8-2（E2E テストのシナリオ）の DS-TS が対応表に無ければ警告する。
  テストディレクトリが無いときは警告しない（E2E の有無は implementation_completeness_checker.py が確かめる）。

粒度（--granularity。既定は function）:
  function: コードのファイル・クラス・公開関数・メソッドのすべてが対応表に要る。
  class:    ファイルとクラスが要る。公開関数は、そのファイル（トップレベル関数）かクラス（メソッド）が
            対応表にあれば未登録と扱わない。設計書に DS-FN があれば、粒度にかかわらず対応表に要る。

進行中の変更（変更フロー）:
  --active-change に渡したファイル（既定の運用では docs/active_change）があれば、その 1 行目を
  変更のディレクトリ（.history/[YYYYMMDD]-[タスク名]）とみなし、そこにある change_detail_design.md を
  （変更設計書が無く bug_report.md だけがあるのは、設計を変えない不具合修正。正本だけで判定する）
  正本の詳細設計書に重ねて判定する。有効な設計 ID は「正本 ＋ 変更設計書の ID − 変更設計書で削除する ID」。
  削除する ID は「[削除] の行にだけ現れる ID」（要件との対応だけを差し替える要素は、第 11 章で同じ ID が
  [削除] と [追加] の両方の行に現れるので、削除とみなさない。[追加] と [削除] が同じ行にある行は警告にする）。
  正本への反映は実装後に isdd-build の実装後レビューが行い、反映が終わるとポインタファイルを消す。
  ポインタファイルが無ければ、正本だけで判定する。

対応表の形式（Markdown の表。列名は「DS-ID」「修飾名」「備考」）:
  | DS-ID | 修飾名 | 備考 |
  |---|---|---|
  | `DS-MD-HELLO-MODULE` | `src/hello.py` | モジュール |
  | `DS-CL-HELLO-WORLD-PRINTER` | `src/hello.py::HelloWorldPrinter` | クラス |
  | `DS-FN-GET-HELLO-MESSAGE` | `src/hello.py::HelloWorldPrinter.get_hello_message` | メソッド |

修飾名の文法:
  <ファイルパス>                      … モジュール（ファイル）単位
  <ファイルパス>::<名前>              … トップレベルのクラスまたは関数
  <ファイルパス>::<クラス名>.<名前>   … メソッド
  ファイルパスはプロジェクトルート（カレントディレクトリ）からの相対パス。

判定:
  エラー（終了コード 1）
    - 対応表の DS-ID が詳細設計書に存在しない
    - 対応表の修飾名がコードに存在しない（改名・削除の見落とし）
    - DS-MD の行にファイル以外の修飾名、DS-MD 以外の行にファイルだけの修飾名が書かれている
    - テストファイルを DS-TS 以外の行が指している。DS-TS の行がテスト以外を指している
  警告（既定では終了コード 0。--strict 指定時は終了コード 1）
    - ファイル単位で載せる範囲（targets.json の files。プログラム言語ではない製品のファイル）のファイルが対応表に未登録、
      または範囲に当たるファイルが無い（範囲にプログラム言語のファイルがあればエラー）
    - コードにあるクラス・公開関数・ファイルが対応表に未登録（公開関数は --granularity class なら緩める）
    - 詳細設計書の DS-MD / DS-CL / DS-FN が対応表に未登録（未実装の可能性）
    - 詳細設計書の表で DS-MD と同じ行に並ぶ設計 ID（第 7 章「実現する設計 ID」。DS-IF・DS-BT・DS-EV・DS-SC など）が
      対応表に未登録（未実装の可能性）。設計書が「このファイルで実現する」と宣言した要素を拾う
    - 詳細設計書 8-2 の DS-TS が対応表に未登録（テストが無い可能性。テストディレクトリがあるときだけ）
    - 進行中の変更設計書で [削除] にした設計 ID が対応表に残っている（コードと対応表の行の消し忘れ）

公開要素の定義:
  アンダースコア始まりの名前（_private、__dunder__）は対象外。
  テストファイル（test_*.py、*_test.py、*.spec.ts、*.test.ts、conftest.py）は対象外。
  node_modules、.venv、venv、__pycache__、dist、build、.git 配下は対象外。

言語の扱い（読み方は source_scanner.py。1 つの言語を読む方法は 1 つ）:
  クラス・関数・メソッドまで確認する言語:
    Python（構文木）、C#・Java・Kotlin・Swift・TypeScript / JavaScript・Go・Rust・PHP・C / C++・Dart・Scala
    （コメントと文字列を除き、波かっこの入れ子を数える）、Ruby（行の正規表現と字下げ）。
    非公開の関数（private の修飾子、アンダースコア始まり、Rust の pub なし など）は未登録の警告を出さない。
    対応表に書いてあれば、存在は確かめる。
  Vue・Svelte（.vue、.svelte）: <script> の中身を TypeScript / JavaScript と同じく読む。最上位に無い名前（Options API の
    methods など）を指す行は、名前が <script> の中にあれば「確認対象外」、無ければエラー。
  名前がファイルにあるかだけ確認する言語: それ以外の一般的なソース拡張子（シェル、Lua、Elixir など）。
    これらのファイルを指す「::名前」付きの修飾名は、名前がファイルの中に単語としてあれば「確認対象外」として数え、
    無ければエラーにする。未登録のクラス・関数の警告は出さない。対応表に未登録のファイルは、どの言語でも警告にする。
"""

import fnmatch
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_state  # noqa: E402
import source_scanner  # noqa: E402

DS_PATTERN = re.compile(r'\bDS(?:-[A-Z0-9][A-Z0-9_]*)+')
HEADER_LABEL_PATTERN = re.compile(r'^(?:RQ|DS)(?:-[A-Z0-9]+)+-ID$')

# 走査から外すディレクトリとテストファイルの名前は source_scanner.py が持つ。ここは対応表の検査だけが外す名前
EXTRA_SKIP_DIRS = ('.history', '.agents', '.claude')

# 記号（クラス・関数・メソッド）まで抽出できる言語（読み方は source_scanner.py）
SYMBOL_LANGS = set(source_scanner.LANG_BY_EXT)
# 名前がファイルにあるかだけ確認する言語（記号の抽出はしない）
FILE_ONLY_LANGS = source_scanner.UNSCANNED_SOURCE_EXTS
# 以前の版が、メソッドを「ファイル::関数名」の形でも受け付けていた言語。対応表にその形の行があれば、存在するものとして扱う
PLAIN_METHOD_LANGS = {'ts', 'java'}


def _is_valid_ds(id_str: str) -> bool:
    if HEADER_LABEL_PATTERN.match(id_str):
        return False
    return len(id_str.split('-')) >= 3


def _is_test_file(path: Path) -> bool:
    return source_scanner.is_test_file(path)


def _names_in_text(qualified: str, text: str) -> bool:
    """修飾名の「::」より後ろの名前（クラス名.関数名）が、どれもファイルの中に単語としてあるか"""
    names = [n for n in qualified.split('::', 1)[1].split('.') if n]
    return bool(names) and all(re.search(r'(?<![\w$])' + re.escape(n) + r'(?![\w$])', text) for n in names)


class CodeSymbols:
    """ソースコードから抽出した要素（ファイル・クラス・関数・メソッド）"""

    def __init__(self):
        self.files: Set[str] = set()
        # 記号を抽出できなかった言語のファイル（存在確認だけに使う）
        self.file_only: Set[str] = set()
        # 修飾名 → 種別（'class' | 'function' | 'method'）。公開の要素（対応表への登録が要る）
        self.symbols: Dict[str, str] = {}
        # 存在はするが、未登録の警告を出さない修飾名（非公開の要素、以前の版が受け付けていた書き方）
        self.known: Set[str] = set()
        # 記号を抽出しない言語のファイルの中身（名前がファイルにあるかを見る）
        self.file_text: Dict[str, str] = {}
        # 定義も実行文も無いファイル（空の __init__.py、再公開だけのファイルなど）。対応表に載せなくても警告しない
        self.no_code: Set[str] = set()
        # テストファイルとその記号（DS-TS の行だけが指せる）
        self.test_files: Set[str] = set()
        self.test_symbols: Dict[str, str] = {}
        self.test_file_text: Dict[str, str] = {}

    def add(self, qualified: str, kind: str):
        self.symbols[qualified] = kind


def extract_symbols(rel: str, lang: str, content: str, out: CodeSymbols) -> None:
    """source_scanner で定義を取り出し、公開の要素と、存在だけ確かめる要素に分けて登録する"""
    result = source_scanner.scan(content, lang)
    if result is None:
        return
    plain_ok = source_scanner.lang_of(lang) in PLAIN_METHOD_LANGS
    for d in result.defs:
        qualified = f"{rel}::{d.owner}.{d.name}" if d.kind == 'method' else f"{rel}::{d.name}"
        if d.public:
            out.add(qualified, d.kind)
        else:
            out.known.add(qualified)
        if d.kind == 'method' and plain_ok:
            out.known.add(f"{rel}::{d.name}")


def _excluded(rel: str, excludes: Sequence[str]) -> bool:
    """相対パスが --exclude のグロブ（またはディレクトリ名）に当たるか"""
    for pat in excludes:
        pat = pat.rstrip('/')
        if fnmatch.fnmatchcase(rel, pat) or rel == pat or rel.startswith(pat + '/'):
            return True
    return False


def _walk_sources(root: Path, dirs: List[Path], excludes: Sequence[str] = ()):
    """ディレクトリ配下（またはファイルそのもの）の対応言語のファイルを (相対パス, 拡張子, 中身) で返す"""
    for base in dirs:
        base = (root / base).resolve() if not base.is_absolute() else base
        if not base.exists():
            continue
        paths = [base] if base.is_file() else sorted(base.rglob('*'))
        for path in paths:
            if path.is_dir():
                continue
            if source_scanner.in_skipped_dir(path, EXTRA_SKIP_DIRS):
                continue
            try:
                rel_for_exclude = path.resolve().relative_to(root).as_posix()
            except ValueError:
                rel_for_exclude = path.as_posix()
            if _excluded(rel_for_exclude, excludes):
                continue
            lang = path.suffix.lower()
            if lang not in SYMBOL_LANGS and lang not in FILE_ONLY_LANGS:
                continue
            try:
                content = path.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            try:
                rel = path.resolve().relative_to(root).as_posix()
            except ValueError:
                rel = path.as_posix()
            yield path, rel, lang, content


def _extract(rel: str, lang: str, content: str, out: CodeSymbols) -> None:
    out.files.add(rel)
    if source_scanner.has_no_code(content, lang):
        out.no_code.add(rel)
    if lang not in SYMBOL_LANGS:
        out.file_only.add(rel)
        out.file_text[rel] = content
    else:
        extract_symbols(rel, lang, content, out)
        if lang in source_scanner.SFC_EXTS:
            # Options API の methods など、<script> の最上位に無い名前は、ファイルにあるかだけを見る
            out.file_text[rel] = source_scanner.sfc_script(content)


def collect_code(root: Path, source_dirs: List[Path], test_dirs: Optional[List[Path]] = None,
                 excludes: Sequence[str] = (), lower_files: Sequence[str] = ()) -> CodeSymbols:
    out = CodeSymbols()
    tests = CodeSymbols()
    for path, rel, lang, content in _walk_sources(root, source_dirs, excludes):
        _extract(rel, lang, content, tests if _is_test_file(path) else out)
    for _, rel, lang, content in _walk_sources(root, test_dirs or [], excludes):
        _extract(rel, lang, content, tests)
    # 単体テスト・結合テストの DS-TS が指す、ソースと E2E のディレクトリの外のファイル
    for _, rel, lang, content in _walk_sources(root, [Path(p) for p in lower_files], ()):
        if rel not in out.files and rel not in tests.files:
            _extract(rel, lang, content, tests)
    out.test_files = tests.files
    out.test_symbols = dict(tests.symbols)
    out.test_symbols.update({q: 'function' for q in tests.known})   # テストは非公開の書き方でも DS-TS の行で指せる
    out.test_file_text = tests.file_text
    return out


class DesignIds:
    """詳細設計書（または変更設計書の有効行）から読み取った設計 ID"""

    def __init__(self):
        self.ids: Set[str] = set()
        # DS-MD と同じ表の行に並ぶ設計 ID（第 7 章の「実現する設計 ID」）。そのファイルで実現する要素
        self.code_realized: Set[str] = set()
        # 8-2「E2E テストのシナリオ」の節にある DS-TS
        self.e2e_scenarios: Set[str] = set()
        # 8-2 の「確かめる段階」（DS-TS → 単体 / 結合 / E2E）。列が無ければ空
        self.stages: Dict[str, str] = {}
        # 読み取り時の警告（変更設計書の書き方の問題）
        self.parse_warnings: List[str] = []

    def merge(self, other: 'DesignIds') -> None:
        self.ids |= other.ids
        self.code_realized |= other.code_realized
        self.e2e_scenarios |= other.e2e_scenarios
        self.stages.update(other.stages)

    def remove(self, ids: Set[str]) -> None:
        self.ids -= ids
        self.code_realized -= ids
        self.e2e_scenarios -= ids


E2E_SECTION_PATTERN = re.compile(r'E2E.*シナリオ')
HEADING_PATTERN = re.compile(r'^\s{0,3}#{1,6}\s+(.*)$')


def scan_design_lines(lines: List[str]) -> DesignIds:
    """設計書の行（[削除] 行を除いたもの）から設計 ID を集める"""
    out = DesignIds()
    in_e2e = False
    for line in lines:
        ids = [m for m in DS_PATTERN.findall(line) if _is_valid_ds(m)]
        heading = HEADING_PATTERN.match(line)
        if heading:
            in_e2e = bool(E2E_SECTION_PATTERN.search(heading.group(1)))
        out.ids.update(ids)
        if in_e2e:
            out.e2e_scenarios.update(i for i in ids if i.startswith('DS-TS-'))
        if line.lstrip().startswith('|') and any(i.startswith('DS-MD-') for i in ids):
            out.code_realized.update(i for i in ids if not i.startswith(('DS-MD-', 'DS-TS-')))
    out.stages = e2e_state.read_stages(lines)
    return out


def parse_design(design_path: Path) -> DesignIds:
    """正本の詳細設計書から設計 ID を抽出する。

    正本には [追加] [削除] の区分を書かない（isdd-build の実装後レビューが反映時に消す）ので、行を外さずに読む。
    正本の行に「[削除]」の文字があっても（機能名などの内容）、その行の ID は有効とみなす。
    """
    return scan_design_lines(design_path.read_text(encoding='utf-8').splitlines())


def parse_change_design(change_path: Path) -> Tuple[DesignIds, Set[str]]:
    """変更設計書から (追加・参照する設計 ID, 削除する DS-ID) を抽出する。

    削除する DS-ID は「[削除] の行にだけ現れる ID」。要件との対応だけを差し替える設計要素は、
    第 11 章に旧い対応の行を [削除]、新しい対応の行を [追加] で書くので、同じ ID が両方の行に現れる。
    ファイルを消してクラスを別のファイルへ移す場合も、第 7 章の旧い行が [削除]、新しい行が [追加] になる。
    [削除] 以外の行（[追加] の行、「変更なし（既存）」の行）に現れる ID はコードに残るので、削除とみなさない。
    [追加] と [削除] が同じ行にある行は判定できないので、有効な行として扱い、警告を返す。
    """
    active: List[str] = []
    on_deleted: Set[str] = set()
    on_active: Set[str] = set()
    warnings: List[str] = []
    for lineno, line in enumerate(change_path.read_text(encoding='utf-8').splitlines(), 1):
        ids = {m for m in DS_PATTERN.findall(line) if _is_valid_ds(m)}
        if '[削除]' in line and '[追加]' in line:
            if ids:
                warnings.append(f"変更設計書 {lineno} 行目: [追加] と [削除] が同じ行にあるため、削除する ID を判定できません"
                                f"（旧い行を [削除]、新しい行を [追加] に分ける）: {', '.join(sorted(ids))}")
            active.append(line)
            on_active |= ids
        elif '[削除]' in line:
            on_deleted |= ids
        else:
            active.append(line)
            on_active |= ids
    design = scan_design_lines(active)
    design.parse_warnings = warnings
    return design, on_deleted - on_active


BUG_REPORT_NAME = 'bug_report.md'  # 不具合修正の記録（isdd-spec が書く。spec-bugfix.md）


def resolve_active_change(pointer: Optional[Path]) -> Optional[Path]:
    """ポインタファイルの 1 行目（変更のディレクトリ）から change_detail_design.md のパスを返す。ポインタが無ければ None"""
    if pointer is None or not pointer.exists():
        return None
    lines = [ln.strip() for ln in pointer.read_text(encoding='utf-8').splitlines() if ln.strip()]
    if not lines:
        return None
    return Path(lines[0].rstrip('/')) / 'change_detail_design.md'


def parse_trace_map(map_path: Path) -> Tuple[List[Tuple[str, str, int]], List[str]]:
    """対応表を読み、(DS-ID, 修飾名, 行番号) の一覧と書式エラーを返す"""
    rows: List[Tuple[str, str, int]] = []
    format_errors: List[str] = []
    content = map_path.read_text(encoding='utf-8')
    ds_col: Optional[int] = None
    name_col: Optional[int] = None
    in_table = False
    for lineno, line in enumerate(content.splitlines(), 1):
        stripped = line.strip()
        if not stripped.startswith('|'):
            if in_table:
                # 対応表の表が終わった。以降の表（凡例など）は読まない
                break
            continue
        if ds_col is not None:
            in_table = True
        cells = [c.strip() for c in stripped.strip('|').split('|')]
        if all(re.fullmatch(r':?-{3,}:?', c) for c in cells if c):
            continue
        if ds_col is None:
            lowered = [c.lower() for c in cells]
            if 'ds-id' in lowered and '修飾名' in cells:
                ds_col = lowered.index('ds-id')
                name_col = cells.index('修飾名')
            continue
        if len(cells) <= max(ds_col, name_col):
            format_errors.append(f"{lineno} 行目: 列数が不足しています")
            continue
        ds_id = cells[ds_col].strip('`').strip()
        qualified = cells[name_col].strip('`').strip()
        if not ds_id or not qualified:
            format_errors.append(f"{lineno} 行目: DS-ID または修飾名が空です")
            continue
        if not DS_PATTERN.fullmatch(ds_id):
            format_errors.append(f"{lineno} 行目: DS-ID の書式が不正です: {ds_id}")
            continue
        rows.append((ds_id, qualified, lineno))
    if ds_col is None:
        format_errors.append("対応表に「DS-ID」「修飾名」の列を持つ表が見つかりません")
    return rows, format_errors


class FileTargets:
    """ファイル単位で対応表に載せる範囲（設計書第 7 章。targets.json の files）のファイル。中身は読まない"""

    def __init__(self, root: Path, test_dirs: Sequence[Path], excludes: Sequence[str] = ()):
        self.globs = e2e_state.file_targets(root)
        self.files: Set[str] = set()
        self.program: List[str] = []   # プログラム言語のファイル（この方法では載せられない）
        self.empty: List[str] = []     # 当たるファイルが無いグロブ
        if not self.globs:
            return
        scope = e2e_state.Scope([], [d.as_posix() for d in test_dirs], self.globs)
        found = [f for f in scope.files(root) if scope.in_files(f) and not scope.in_tests(f)
                 and not _excluded(f, excludes) and (root / f).is_file()]
        for rel in found:
            ext = Path(rel).suffix.lower()
            if ext in SYMBOL_LANGS or ext in FILE_ONLY_LANGS:
                self.program.append(rel)
            else:
                self.files.add(rel)
        self.empty = [g for g in self.globs if not any(e2e_state.glob_match(f, g) for f in found)]


class TraceMapChecker:
    def __init__(self, design: Path, trace_map: Path, source_dirs: List[Path], root: Path,
                 active_change: Optional[Path] = None, test_dirs: Optional[List[Path]] = None,
                 granularity: str = 'function', excludes: Optional[List[str]] = None):
        self.design = design
        self.excludes: List[str] = excludes or []
        self.active_change = active_change
        self.trace_map = trace_map
        self.source_dirs = source_dirs
        self.test_dirs = test_dirs or []
        self.granularity = granularity
        self.root = root
        self.errors: List[str] = []
        self.warnings: List[str] = []
        # 言語未対応のため記号の実在を確認できなかった行（エラーでも警告でもない）
        self.unverified: List[str] = []
        # 未マッピング一覧（acceptance_checker.py が最終報告に貼る表にする）の材料
        self.unregistered: List[str] = []
        self.rows: List[Tuple[str, str]] = []
        self.design_ids: Set[str] = set()

    def run(self) -> None:
        for p, label in ((self.design, '詳細設計書'), (self.trace_map, '対応表')):
            if not p.exists():
                self.errors.append(f"{label}が見つかりません: {p}")
        if self.errors:
            return

        design = parse_design(self.design)
        deleted_ids: Set[str] = set()
        if self.active_change is not None:
            if not self.active_change.exists():
                self.errors.append(f"進行中の変更の変更設計書が見つかりません: {self.active_change}"
                                   "（ポインタファイルの 1 行目に変更のディレクトリを書く。変更が終わっていればポインタファイルを消す）")
                return
            added, deleted_ids = parse_change_design(self.active_change)
            self.warnings.extend(added.parse_warnings)
            design.merge(added)
            design.remove(deleted_ids)
        design_ids = design.ids
        rows, format_errors = parse_trace_map(self.trace_map)
        self.design_ids = set(design_ids)
        self.rows = [(ds_id, qualified) for ds_id, qualified, _ in rows]
        self.errors.extend(format_errors)
        try:
            lower = sorted({q.split('::', 1)[0] for ds_id, q, _ in rows if design.stages.get(ds_id) in e2e_state.LOWER_STAGES})
            code = collect_code(self.root, self.source_dirs, self.test_dirs, self.excludes, lower)
        except source_scanner.TreeSitterError as e:
            print(f"✗ [tree-sitter] {e}")
            sys.exit(1)

        by_file = FileTargets(self.root, self.test_dirs, self.excludes)
        if by_file.program:
            shown = ', '.join(by_file.program[:5]) + (f" ほか {len(by_file.program) - 5} 件" if len(by_file.program) > 5 else '')
            self.errors.append(f"ファイル単位で載せる範囲（{', '.join(by_file.globs)}）に、プログラム言語のファイルがあります: {shown}")
        for g in by_file.empty:
            self.warnings.append(f"ファイル単位で載せる範囲に当たるファイルがありません: {g}")

        mapped_ids: Set[str] = set()
        mapped_names: Set[str] = set()
        for ds_id, qualified, lineno in rows:
            mapped_ids.add(ds_id)
            mapped_names.add(qualified)
            if ds_id in deleted_ids:
                self.warnings.append(f"対応表 {lineno} 行目: 進行中の変更で削除する設計 ID が残っています"
                                     f"（コードと対応表の行を消す）: {ds_id}")
            elif ds_id not in design_ids:
                self.errors.append(f"対応表 {lineno} 行目: DS-ID が詳細設計書に存在しません: {ds_id}")
            is_file_level = '::' not in qualified
            file_part = qualified.split('::', 1)[0]
            if ds_id.startswith('DS-TS-'):
                # テストの行。テストファイルかその関数を指す
                if qualified in code.test_files or qualified in code.test_symbols:
                    continue
                if file_part in code.test_file_text:
                    if _names_in_text(qualified, code.test_file_text[file_part]):
                        self.unverified.append(f"対応表 {lineno} 行目: 記号を抽出しない言語のため、名前がファイルにあることだけ確認: {qualified}")
                    else:
                        self.errors.append(f"対応表 {lineno} 行目: テストに存在しない修飾名です（改名・削除の見落とし）: {qualified}")
                    continue
                if file_part in code.test_files:
                    self.errors.append(f"対応表 {lineno} 行目: テストに存在しない修飾名です（改名・削除の見落とし）: {qualified}")
                elif ds_id in design_ids and ds_id not in design.stages and (self.root / file_part).is_file():
                    self.errors.append(f"対応表 {lineno} 行目: DS-TS の行はテスト用ディレクトリのテストを指しますが、{file_part} はその外にあり、"
                                       f"設計書 8-2 の表に {ds_id} の「確かめる段階」がありません。単体・結合テストなら、8-2 の表に {ds_id} の行を足して"
                                       f"「確かめる段階」に 単体 か 結合 と書いてください（テストのファイルは移さない。設計が済んだあとの実装の途中なら、自分で足さずに isdd-spec で設計を見直す）")
                else:
                    self.errors.append(f"対応表 {lineno} 行目: DS-TS の行はテストファイル（または e2e 配下のテスト関数。設計書 8-2 の「確かめる段階」が単体・結合なら、そのテストのファイル）を指してください: {qualified}")
                continue
            if file_part in code.test_files:
                self.errors.append(f"対応表 {lineno} 行目: テストファイルは DS-TS の行にだけ書けます: {qualified}")
                continue
            if file_part in by_file.files:
                if not (ds_id.startswith('DS-MD-') and is_file_level):
                    self.errors.append(f"対応表 {lineno} 行目: ファイル単位で載せるファイルは、DS-MD の行にファイルパスだけを書いてください: {qualified}")
                continue
            if ds_id.startswith('DS-MD-') and not is_file_level:
                self.errors.append(f"対応表 {lineno} 行目: DS-MD の修飾名はファイルパスだけにしてください: {qualified}")
            if not ds_id.startswith('DS-MD-') and is_file_level:
                self.errors.append(f"対応表 {lineno} 行目: DS-MD 以外の修飾名には「::名前」が必要です: {qualified}")
            if is_file_level:
                if qualified not in code.files:
                    ext = Path(qualified).suffix.lower()
                    if (self.root / qualified).is_file() and ext not in SYMBOL_LANGS and ext not in FILE_ONLY_LANGS:
                        self.errors.append(f"対応表 {lineno} 行目: プログラム言語ではないファイルが、ファイル単位で載せる範囲の外にあります: {qualified}")
                    else:
                        self.errors.append(f"対応表 {lineno} 行目: ファイルが見つかりません: {qualified}")
            elif qualified not in code.symbols and qualified not in code.known:
                if file_part in code.file_text and file_part not in code.file_only:
                    if _names_in_text(qualified, code.file_text[file_part]):
                        self.unverified.append(f"対応表 {lineno} 行目: <script> の最上位の関数・クラスに無いため、名前がファイルにあることだけ確認: {qualified}")
                    else:
                        self.errors.append(f"対応表 {lineno} 行目: コードに存在しない修飾名です（改名・削除の見落とし）: {qualified}")
                elif file_part in code.file_only:
                    # 記号を抽出しない言語。名前がファイルの中に単語としてあるかだけを見る（DS-MD の行は別に要る）
                    if _names_in_text(qualified, code.file_text.get(file_part, '')):
                        self.unverified.append(f"対応表 {lineno} 行目: 記号を抽出しない言語のため、名前がファイルにあることだけ確認: {qualified}")
                    else:
                        self.errors.append(f"対応表 {lineno} 行目: コードに存在しない修飾名です（改名・削除の見落とし）: {qualified}")
                elif file_part not in code.files:
                    self.errors.append(f"対応表 {lineno} 行目: ファイルが見つかりません: {qualified}")
                else:
                    self.errors.append(f"対応表 {lineno} 行目: コードに存在しない修飾名です（改名・削除の見落とし）: {qualified}")

        # 関数まで読めない言語のソースがあるのに、tree-sitter を使うかの決定が記録されていない
        decided = set(source_scanner.tree_sitter_decided())
        undecided: Dict[str, int] = {}
        for rel in code.file_only:
            ext = Path(rel).suffix.lower()
            if ext not in decided:
                undecided[ext] = undecided.get(ext, 0) + 1
        for ext, count in sorted(undecided.items()):
            self.warnings.append(f"関数まで読めない言語のファイルが {count} 件あるのに、tree-sitter を使うかの決定が記録されていない: {ext}"
                                 f"（設計の判断で承認された内容を scripts/isdd/tree_sitter.json に書く。使わないなら {{\"unused\": [\"{ext}\"]}}、"
                                 f"使うなら {{\"tree_sitter\": \"本体の版\", \"languages\": {{\"{ext}\": {{\"package\": …, \"version\": …, \"module\": …}}}}}}。"
                                 "承認が無ければ、決めずにユーザーに聞く）")
        for rel in sorted(code.files):
            if rel not in mapped_names and rel not in code.no_code:
                self.unregistered.append(rel)
                self.warnings.append(f"対応表に未登録のファイル: {rel}（DS-MD の行を追加するか、設計書に設計要素を追加する）")
        for rel in sorted(by_file.files - mapped_names):
            self.unregistered.append(rel)
            self.warnings.append(f"対応表に未登録のファイル（ファイル単位で載せる範囲）: {rel}")
        for qualified, kind in sorted(code.symbols.items()):
            if qualified in mapped_names:
                continue
            rel, tail = qualified.split('::', 1)
            # 以前の版が受け付けていた「ファイル::関数名」の形でメソッドが登録済みなら、未登録扱いにしない
            if kind == 'method' and '.' in tail:
                plain = f"{rel}::{tail.split('.', 1)[1]}"
                if plain in mapped_names and plain in code.known:
                    continue
            if self.granularity == 'class' and kind != 'class':
                # クラス粒度: メソッドはクラスが、トップレベル関数はファイルが登録済みなら未登録と扱わない
                owner = f"{rel}::{tail.split('.', 1)[0]}" if kind == 'method' and '.' in tail else rel
                if owner in mapped_names:
                    continue
            kind_label = {'class': 'クラス', 'function': '関数', 'method': 'メソッド'}[kind]
            self.unregistered.append(qualified)
            self.warnings.append(f"対応表に未登録の{kind_label}: {qualified}")

        for ds_id in sorted(design_ids):
            if ds_id.startswith(('DS-MD-', 'DS-CL-', 'DS-FN-')) and ds_id not in mapped_ids:
                self.warnings.append(f"詳細設計書の設計要素が対応表に未登録（未実装の可能性）: {ds_id}")
        for ds_id in sorted(design.code_realized):
            if not ds_id.startswith(('DS-MD-', 'DS-CL-', 'DS-FN-')) and ds_id not in mapped_ids:
                self.warnings.append(f"詳細設計書でファイルに置くとした設計要素（第 7 章の「実現する設計 ID」）が対応表に未登録"
                                     f"（未実装の可能性）: {ds_id}")
        tests_present = any((self.root / d).exists() for d in self.test_dirs)
        if tests_present:
            for ds_id in sorted(design.e2e_scenarios):
                if ds_id not in mapped_ids:
                    self.warnings.append(f"詳細設計書 8-2 のシナリオが対応表に未登録（テストが無い可能性）: {ds_id}")

        self.summary = {
            'deleted_ids': len(deleted_ids),
            'design_ids': len(design_ids),
            'rows': len(rows),
            'files': len(code.files),
            'by_file': len(by_file.files),
            'file_only': len(code.file_only),
            'symbols': len(code.symbols),
            'test_files': len(code.test_files),
        }

    def report(self, strict: bool) -> int:
        print("Trace Map Checker\n" + "=" * 50)
        print(f"詳細設計書: {self.design}")
        if getattr(self, 'bug_note', None):
            print(self.bug_note)
        if self.active_change is not None:
            deleted = self.summary['deleted_ids'] if hasattr(self, 'summary') else 0
            print(f"進行中の変更: {self.active_change}（正本に重ねて判定。削除する設計 ID {deleted} 件）")
        print(f"対応表: {self.trace_map}")
        print(f"ソース: {', '.join(str(s) for s in self.source_dirs)}")
        if self.test_dirs:
            print(f"テスト: {', '.join(str(t) for t in self.test_dirs)}（粒度: {self.granularity}）")
        else:
            print(f"粒度: {self.granularity}")
        if hasattr(self, 'summary'):
            s = self.summary
            print(f"検出: 設計ID {s['design_ids']} 件 / 対応表 {s['rows']} 行 / ファイル {s['files']} 件"
                  f"（うち記号を抽出しない言語 {s['file_only']} 件）/ クラス・関数 {s['symbols']} 件 / テストファイル {s['test_files']} 件"
                  + (f" / ファイル単位で載せる範囲 {s['by_file']} 件" if s['by_file'] else ''))
        print("\n結果レポート\n" + "-" * 50)
        if self.errors:
            print(f"✗ エラー {len(self.errors)} 件（直してからコミットすること）")
            for e in self.errors:
                print(f"  - {e}")
        if self.warnings:
            print(f"⚠ 警告 {len(self.warnings)} 件（isdd-build の完了条件では 0 件にすること）")
            for w in self.warnings:
                print(f"  - {w}")
        if self.unverified:
            print(f"ℹ 確認対象外 {len(self.unverified)} 件（関数まで読めない行。名前がファイルにあることだけ確認した）")
            for u in self.unverified:
                print(f"  - {u}")
        hints = fix_hints(self.errors + self.warnings)
        if hints:
            print("\n直し方\n" + "-" * 50)
            for h in hints:
                print(f"- {h}")
        print("\n検証サマリ\n" + "-" * 50)
        print(f"エラー: {len(self.errors)} 件")
        print(f"警告: {len(self.warnings)} 件")
        if not self.errors and not self.warnings:
            print("✓ 対応表チェックに合格しました")
            return 0
        if not self.errors:
            print("✓ エラーなし（警告あり）")
            return 1 if strict else 0
        print("✗ 対応表チェックに失敗しました")
        return 1


# エラー・警告の文に含まれる語と、その直し方。isdd のスキルを読んでいない作業者（別の人、別のエージェント）にも
# 直し方が分かるよう、チェッカーの出力に載せる（規則を指示ファイルに書かないため。2026-12-02）
FIX_HINTS = (
    (("DS-ID が詳細設計書に存在しません",),
     "設計書に無い DS-ID です。設計書に ID を書き足して通さないでください（設計 ID を決めるのは isdd-spec）。"
     "対応表の行を設計書にある DS-ID に直すか、isdd-spec で設計を見直してください。"),
    (("存在しない修飾名", "ファイルが見つかりません"),
     "関数・クラス・ファイルを改名・移動・削除したら、同じ作業の中で対応表（docs/trace_map.md）の修飾名も直してください。"),
    (("DS-TS の行はテスト", "テストファイルは DS-TS", "DS-MD の修飾名", "「::名前」が必要", "列数が不足", "が空です", "書式が不正", "列を持つ表が見つかりません"),
     "対応表の書き方: 列は「DS-ID | 修飾名 | 備考」。DS-MD の行はファイルパスだけ、それ以外は「ファイルパス::クラス名.関数名」、"
     "テストファイルは DS-TS の行にだけ書きます。"),
    (("プログラム言語のファイルがあります",),
     "プログラム言語のファイルは、ソースディレクトリの一覧（isdd_setup.py の --src）に入れ、クラス・関数まで対応表に載せてください。"
     "ファイル単位で載せる範囲（設計書第 7 章と --files）は、プログラム言語のファイルに当たらないグロブにします。"),
    (("ファイル単位で載せる範囲の外", "範囲に当たるファイルがありません"),
     "設計書第 7 章の「ファイル単位で対応表に載せる範囲」と scripts/isdd/targets.json の files を揃えてください（isdd_setup.py の --files）。"
     "設計書の範囲に無いファイルを載せたいときは、範囲を自分で広げず、isdd-spec で設計を見直してください。"),
    (("ファイル単位で載せるファイルは",),
     "ファイル単位で載せるファイルは中身を読まないので、DS-MD の行にファイルパスだけを書きます。"),
    (("対応表に未登録の",),
     "足したファイル・クラス・公開関数は、設計書にある DS-ID の行として対応表に足してください。"
     "合う DS-ID が設計書に無ければ、設計に無い要素（作りすぎ）です。設計書を自分で書き足さず、isdd-spec で設計を見直してください。"),
    (("設計要素が対応表に未登録", "「実現する設計 ID」"),
     "設計書にある設計要素の実装が対応表に見つかりません。実装して対応表に行を足すか、まだ実装していないことを報告してください。"),
    (("シナリオが対応表に未登録",),
     "設計書 8-2 のシナリオのテスト関数を、「確かめる段階」のとおりに作り、DS-TS の行で対応表に結んでください。"),
    (("削除する設計 ID が残っています",),
     "進行中の変更で [削除] にした設計 ID です。その設計要素のコードと対応表の行を消してください。"),
    (("対応表が見つかりません",),
     "対応表（docs/trace_map.md）がまだありません。実装を始めるときに isdd-build が作ります。"),
)
ALWAYS_HINT = "コードには要件 ID・設計 ID を書きません。設計とコードの対応は docs/trace_map.md だけに書きます。"


def fix_hints(messages) -> list:
    """エラー・警告の文から、載せる直し方を選ぶ（同じものは 1 回だけ）"""
    hints = []
    for keys, hint in FIX_HINTS:
        if any(k in m for m in messages for k in keys):
            hints.append(hint)
    if hints:
        hints.append(ALWAYS_HINT)
    return hints


USAGE = ("使用方法: python3 trace_map_checker.py <detail_design.md> <trace_map.md> <source_dir> [<source_dir> ...]"
         " [--strict] [--active-change <ポインタファイル>] [--tests <テストディレクトリ>]... [--granularity function|class]")
GRANULARITIES = ('function', 'class')


def main() -> None:
    args: List[str] = []
    strict = False
    pointer: Optional[Path] = None
    test_dirs: List[Path] = []
    excludes: List[str] = []
    granularity = 'function'
    argv = sys.argv[1:]
    i = 0

    def value_of(name: str) -> str:
        nonlocal i
        a = argv[i]
        if a.startswith(name + '='):
            return a.split('=', 1)[1]
        if i + 1 >= len(argv):
            print(USAGE)
            sys.exit(2)
        i += 1
        return argv[i]

    while i < len(argv):
        a = argv[i]
        if a == '--strict':
            strict = True
        elif a == '--release':
            pass  # 受け入れ判定だけが使う（check.sh は同じ引数を全部の検査に渡す）
        elif a == '--active-change' or a.startswith('--active-change='):
            pointer = Path(value_of('--active-change'))
        elif a == '--tests' or a.startswith('--tests='):
            test_dirs.append(Path(value_of('--tests')))
        elif a == '--exclude' or a.startswith('--exclude='):
            excludes.append(value_of('--exclude'))
        elif a == '--granularity' or a.startswith('--granularity='):
            granularity = value_of('--granularity')
            if granularity not in GRANULARITIES:
                print(f"--granularity は {' / '.join(GRANULARITIES)} のどれかにしてください: {granularity}")
                sys.exit(2)
        elif not a.startswith('--'):
            args.append(a)
        i += 1
    try:
        # tree_sitter.json に登録した言語は、定義まで読む言語に入れる
        SYMBOL_LANGS.update(source_scanner.tree_sitter_config()[1])
    except source_scanner.TreeSitterError as e:
        print(f"✗ [tree-sitter] {e}")
        sys.exit(1)
    root = Path.cwd().resolve()
    if len(args) < (2 if e2e_state.file_targets(root) else 3):
        print(USAGE)
        sys.exit(2)
    change_design = resolve_active_change(pointer)
    bug_note = None
    if change_design is not None and not change_design.exists() and (change_design.parent / BUG_REPORT_NAME).exists():
        # 不具合修正で、設計を変えない（コードだけを直す）場合。変更設計書は無く、正本だけで判定する
        bug_note = f"進行中の変更: {change_design.parent / BUG_REPORT_NAME}（不具合修正。変更設計書が無いので正本だけで判定）"
        change_design = None
    checker = TraceMapChecker(Path(args[0]), Path(args[1]), [Path(a) for a in args[2:]], root,
                              change_design, test_dirs, granularity, excludes)
    checker.bug_note = bug_note
    checker.run()
    sys.exit(checker.report(strict))


if __name__ == '__main__':
    main()
