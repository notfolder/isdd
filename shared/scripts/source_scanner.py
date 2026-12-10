#!/usr/bin/env python3
"""
Source Scanner

目的:
  ソースコードから、型（クラス・構造体・インターフェースなど）と関数・メソッドの定義、名前空間・パッケージの宣言を
  取り出す。trace_map_checker.py（対応表チェック）と dependency_checker.py（依存チェック）が読み込んで使う。
  Python 3.9 と標準ライブラリだけで動く。1 つの言語を読む方法は 1 つに固定する。

読み方:
  Python                … ast（構文木）
  波かっこの言語        … コメントと文字列を空白に置き換えてから、波かっこの入れ子を数える
                          （C#、Java、Kotlin、Swift、TypeScript / JavaScript、Go、Rust、PHP、C / C++、Dart、Scala）
  Ruby                  … 行の正規表現と字下げ
  Vue・Svelte           … <script> の中身だけを残し（<template> と <style> は空白に置き換える）、TypeScript / JavaScript として読む
  それ以外              … 読まない（scan は None を返す。呼ぶ側が、名前がファイルにあるかだけを見る）
  tree-sitter           … 使うか使わないかの決定を scripts/isdd/tree_sitter.json に書く（使わない拡張子は unused の一覧）。
                          使うのは、上のどれでも読めない言語で、プロジェクトが scripts/isdd/tree_sitter.json に登録した拡張子だけ。
                          言語のパッケージに入っている、定義を拾う問い合わせ（tags.scm）で型と関数の名前を取る。
                          登録したのに tree-sitter・言語のパッケージ・版・問い合わせが揃わなければ TreeSitterError で止める
                          （読めないまま通すと、未登録のコードを見逃すため）。これだけは標準ライブラリの外を使う。

返すもの（scan）:
  Scan.defs       … 定義の一覧。Def(kind, name, owner, public)
                    kind は 'class'（型）/ 'function'（型の外の関数）/ 'method'（型の中の関数）。owner はメソッドを持つ型の名前
  Scan.namespace  … ファイルが宣言する名前空間・パッケージ（無ければ空文字。複数あれば最初のもの）
  Scan.code       … コメントと文字列を空白に置き換えた本文（行の位置は元のまま）

公開かどうか（Def.public）:
  アンダースコアで始まる名前は非公開。そのほかは言語の書き方で決める（private の修飾子、Rust の pub など）。
  非公開の定義も一覧に入れる（対応表に書いてあれば存在は確かめられる。未登録の警告は出さない）。

限界（近似）:
  マクロ、条件付きコンパイル、Scala 3 の波かっこを書かない書き方、C++ のテンプレートの込み入った宣言は読み違えることがある。
"""

import ast
import json
import re
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple, Set


class Def(NamedTuple):
    kind: str            # 'class' | 'function' | 'method'
    name: str
    owner: str           # メソッドを持つ型の名前（型の外なら空文字）
    public: bool


class Scan(NamedTuple):
    defs: List[Def]
    namespace: str
    code: str
    nested: frozenset = frozenset()   # 型の内側に定義された型の名前（外側の名前を付けないと使えない）


LANG_BY_EXT: Dict[str, str] = {
    '.py': 'python',
    '.ts': 'ts', '.tsx': 'ts', '.js': 'ts', '.jsx': 'ts', '.mjs': 'ts', '.cjs': 'ts', '.mts': 'ts', '.cts': 'ts',
    '.java': 'java', '.go': 'go', '.cs': 'csharp', '.kt': 'kotlin', '.kts': 'kotlin', '.swift': 'swift',
    '.rs': 'rust', '.php': 'php', '.dart': 'dart', '.scala': 'scala', '.rb': 'ruby',
    '.c': 'c', '.h': 'c', '.cpp': 'c', '.hpp': 'c', '.cc': 'c', '.hh': 'c', '.cxx': 'c', '.hxx': 'c',
    '.vue': 'ts', '.svelte': 'ts',
}
# 単一ファイルコンポーネント（Vue、Svelte）。<script> の中身だけを TypeScript / JavaScript として読む
SFC_EXTS = ('.vue', '.svelte')
_SFC_SCRIPT = re.compile(r'<script\b[^>]*>(.*?)</script\s*>', re.S | re.I)

KEYWORDS = {
    'if', 'else', 'for', 'foreach', 'while', 'do', 'switch', 'case', 'default', 'catch', 'try', 'finally', 'return',
    'new', 'throw', 'using', 'lock', 'when', 'await', 'yield', 'sizeof', 'typeof', 'nameof', 'synchronized', 'function',
    'fixed', 'checked', 'unchecked', 'delete', 'in', 'is', 'as', 'guard', 'defer', 'match', 'loop', 'unsafe', 'where',
    'super', 'this', 'base', 'assert', 'constructor', 'get', 'set', 'init', 'deinit', 'operator', 'static', 'var',
    'let', 'const', 'and', 'or', 'not', 'select', 'go', 'range', 'import', 'export', 'from',
}

# 関数の宣言が専用の語（fun、func、fn、def、function）で始まらない言語。制御文や式を関数と読み違えないよう、予約語を名前から外す
# ソースだが、定義も依存も読まない言語の拡張子（対応表チェックは名前がファイルにあるかだけを見て、依存チェックは警告を出す）
UNSCANNED_SOURCE_EXTS = {
    '.sh', '.bash', '.bats', '.pl', '.pm', '.lua', '.ex', '.exs', '.erl',
    '.hs', '.ml', '.fs', '.clj', '.cljs', '.m', '.mm', '.r', '.jl', '.groovy', '.ps1', '.vb', '.sql',
}
# テストファイルの名前（対応表チェックはテスト関数として読み、依存チェックは規則の対象から外す）
TEST_FILE_PATTERNS = tuple(re.compile(p) for p in (
    r'^test_.*\.py$', r'.*_test\.py$', r'^conftest\.py$',
    r'.*\.spec\.[cm]?[jt]sx?$', r'.*\.test\.[cm]?[jt]sx?$',
    r'.*_test\.go$',
    r'.*Tests?\.(?:java|kt|cs|swift|php)$',
    r'.*_spec\.rb$', r'.*_test\.rb$',
    r'.*_test\.(?:dart|rs|c|cc|cpp)$',
    r'.*(?:Test|Spec)\.scala$',
    r'.*\.bats$', r'.*_test\.(?:sh|bash)$', r'.*_(?:spec|test)\.lua$', r'.*_test\.exs$',
))

# 名前だけで走査から外すディレクトリ（依存パッケージ、キャッシュ、ビルドの出力）
SKIP_DIR_NAMES = {'node_modules', '.venv', 'venv', '__pycache__', 'dist', 'build', '.git', '.mypy_cache', '.pytest_cache',
                  '.tox', '.build', '.gradle', '.dart_tool', 'Pods', '.idea', '.vs'}
# 自分のコードの置き場所にも使われる名前。同じ階層に印のファイルがあるときだけ、ビルドの出力・取り込んだライブラリとして外す
SKIP_DIR_MARKERS = {
    'bin': ('*.csproj', '*.fsproj', '*.vbproj', '*.sln'),
    'obj': ('*.csproj', '*.fsproj', '*.vbproj', '*.sln'),
    'target': ('Cargo.toml', 'pom.xml', 'build.sbt'),
    'vendor': ('go.mod', 'composer.json', 'Gemfile'),
}
_skip_cache: Dict[Tuple[str, Tuple[str, ...]], bool] = {}


def is_test_file(path: Path) -> bool:
    return any(p.match(path.name) for p in TEST_FILE_PATTERNS)


def is_isdd_tools_dir(directory: Path) -> bool:
    """プロジェクトの根（実行した場所）の scripts/isdd か。isdd 自身の検査の道具なので、ソースディレクトリに scripts を入れても読まない"""
    if directory.name != 'isdd' or directory.parent.name != 'scripts':
        return False
    try:
        return directory.parent.parent.resolve() == Path.cwd().resolve()
    except OSError:
        return False


def is_skipped_dir(directory: Path, extra_names: Tuple[str, ...] = ()) -> bool:
    """このディレクトリ自身が、走査から外すディレクトリか"""
    name = directory.name
    if name in SKIP_DIR_NAMES or name in extra_names:
        return True
    if is_isdd_tools_dir(directory):
        return True
    markers = SKIP_DIR_MARKERS.get(name)
    if not markers:
        return False
    parent = directory.parent
    try:
        return any(next(parent.glob(m), None) is not None for m in markers)
    except OSError:
        return False


def in_skipped_dir(path: Path, extra_names: Tuple[str, ...] = ()) -> bool:
    """ファイルが、走査から外すディレクトリの下にあるか。見るのは実行した場所（プロジェクトの根）より下のディレクトリだけ"""
    hit = False
    root = Path.cwd().resolve()
    for directory in path.parents:
        if not directory.name or directory == root:
            break
        key = (str(directory), extra_names)
        if key not in _skip_cache:
            _skip_cache[key] = is_skipped_dir(directory, extra_names)
        if _skip_cache[key]:
            hit = True
            break
    return hit


KEYWORD_LANGS = {'csharp', 'java', 'dart', 'c', 'ts'}
# 文の終わりにセミコロンを書かない言語。宣言のあとに波かっこが来ないまま行が終われば、その宣言には本体が無い
NEWLINE_LANGS = {'kotlin', 'swift', 'go', 'scala', 'ts'}


def lang_of(ext: str) -> Optional[str]:
    return LANG_BY_EXT.get(ext.lower())


def sfc_script(content: str) -> str:
    """単一ファイルコンポーネントの <script> の中身だけを残し、ほか（<template>、<style>、タグ）を空白にする。
    文字の位置と行番号は変えない"""
    keep = [False] * len(content)
    for m in _SFC_SCRIPT.finditer(content):
        for i in range(m.start(1), m.end(1)):
            keep[i] = True
    return ''.join(ch if keep[i] or ch == '\n' else ' ' for i, ch in enumerate(content))


# ---------------------------------------------------------------------------
# コメントと文字列を空白に置き換える
# ---------------------------------------------------------------------------

def _blank(text: str) -> str:
    return re.sub(r'[^\n]', ' ', text)


def strip_code(content: str, lang: str) -> str:
    """コメントと文字列リテラルを同じ長さの空白に置き換える（改行は残す）。"""
    if lang == 'ruby':
        return _strip_ruby(content)
    out: List[str] = []
    i, n = 0, len(content)
    hash_comment = lang == 'php'
    backtick = lang in ('ts', 'go')
    triple = lang in ('csharp', 'kotlin', 'swift', 'scala', 'dart', 'java')
    single_is_string = lang in ('ts', 'php', 'dart')
    while i < n:
        c = content[i]
        two = content[i:i + 2]
        if two == '//' or (hash_comment and c == '#' and content[i:i + 2] != '#['):
            j = content.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif two == '/*':
            j = content.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(_blank(content[i:j]))
            i = j
        elif triple and content[i:i + 3] == '"""':
            j = content.find('"""', i + 3)
            j = n if j < 0 else j + 3
            while j < n and content[j] == '"':
                j += 1
            out.append('""' + _blank(content[i + 2:j]))
            i = j
        elif lang == 'dart' and content[i:i + 3] == "'''":
            j = content.find("'''", i + 3)
            j = n if j < 0 else j + 3
            out.append('""' + _blank(content[i + 2:j]))
            i = j
        elif lang == 'csharp' and c == '"' and i > 0 and content[i - 1] == '@':
            # 逐語的文字列（@"..."）。"" が引用符のエスケープ
            j = i + 1
            while j < n:
                if content[j] == '"':
                    if content[j + 1:j + 2] == '"':
                        j += 2
                        continue
                    break
                j += 1
            j = min(n, j + 1)
            out.append('""' + _blank(content[i + 2:j]))
            i = j
        elif lang == 'rust' and c == 'r' and re.match(r'r#*"', content[i:i + 12]) and (i == 0 or not (content[i - 1].isalnum() or content[i - 1] == '_')):
            hashes = len(re.match(r'r(#*)"', content[i:i + 12]).group(1))
            end = '"' + '#' * hashes
            j = content.find(end, i + 2 + hashes)
            j = n if j < 0 else j + len(end)
            out.append('""' + _blank(content[i + 2:j]))
            i = j
        elif lang == 'ts' and c == '/' and _regex_can_start(content, i):
            j = _end_of_regex(content, i)
            out.append('""' + _blank(content[i + 2:j]) if j - i >= 2 else content[i:j])
            i = j
        elif c == '"' or (c == "'" and single_is_string) or (c == '`' and backtick):
            j = _end_of_template(content, i) if (c == '`' and lang == 'ts') else _end_of_string(content, i, c)
            out.append('""' + _blank(content[i + 2:j]) if j - i >= 2 else content[i:j])
            i = j
        elif c == "'":
            # 文字リテラル（'a'、'\n'）。Rust の寿命（'a）や Kotlin のラベルは残す
            m = re.match(r"'(?:\\.[^']{0,8}|[^'\\\n])'", content[i:i + 12])
            if m:
                out.append('  ' + ' ' * (m.end() - 2))
                i += m.end()
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def _end_of_string(content: str, start: int, quote: str) -> int:
    """start の引用符で始まる文字列の終わり（閉じる引用符の次）の位置を返す。"""
    j, n = start + 1, len(content)
    while j < n:
        ch = content[j]
        if ch == '\\':
            j += 2
            continue
        if ch == quote:
            return j + 1
        if ch == '\n' and quote != '`':
            return j  # 閉じていない文字列は行末まで
        j += 1
    return n


def _end_of_template(content: str, start: int) -> int:
    """JavaScript のテンプレート文字列の終わりの位置。${ } の中の文字列と入れ子のテンプレートを飛ばす。"""
    j, n = start + 1, len(content)
    while j < n:
        ch = content[j]
        if ch == '\\':
            j += 2
        elif ch == '`':
            return j + 1
        elif ch == '$' and content[j + 1:j + 2] == '{':
            depth, j = 1, j + 2
            while j < n and depth:
                ch = content[j]
                if ch == '`':
                    j = _end_of_template(content, j)
                    continue
                if ch in ('"', "'"):
                    j = max(j + 1, _end_of_string(content, j, ch))
                    continue
                if ch == '/' and _regex_can_start(content, j):
                    j = _end_of_regex(content, j)
                    continue
                depth += (ch == '{') - (ch == '}')
                j += 1
        else:
            j += 1
    return n


def _regex_can_start(content: str, i: int) -> bool:
    """JavaScript の「/」が、割り算ではなく正規表現リテラルの始まりか（直前の語で決める近似）。"""
    if content[i + 1:i + 2] in ('/', '*', ''):
        return False
    j = i - 1
    while j >= 0 and content[j] in ' \t':
        j -= 1
    if j < 0 or content[j] in '\n(,=:[!&|?{};+-*%<>~^':
        return True
    m = re.search(r'\b(return|typeof|case|in|of|delete|void|throw|new|else|do|yield|await)$', content[max(0, j - 10):j + 1])
    return bool(m)


def _end_of_regex(content: str, start: int) -> int:
    j, n = start + 1, len(content)
    in_class = False
    while j < n:
        ch = content[j]
        if ch == '\\':
            j += 2
            continue
        if ch == '\n':
            return start + 1          # 行の中で閉じなければ、正規表現ではなかった
        if ch == '[':
            in_class = True
        elif ch == ']':
            in_class = False
        elif ch == '/' and not in_class:
            return j + 1
        j += 1
    return start + 1


def _strip_ruby(content: str) -> str:
    out: List[str] = []
    in_block = False
    for line in content.split('\n'):
        if in_block:
            if line.startswith('=end'):
                in_block = False
            out.append(' ' * len(line))
            continue
        if line.startswith('=begin'):
            in_block = True
            out.append(' ' * len(line))
            continue
        buf: List[str] = []
        i, n = 0, len(line)
        while i < n:
            c = line[i]
            if c == '#':
                buf.append(' ' * (n - i))
                break
            if c in ('"', "'"):
                j = _end_of_string(line, i, c)
                buf.append(c * 2 + ' ' * (j - i - 2) if j - i >= 2 else line[i:j])
                i = j
                continue
            buf.append(c)
            i += 1
        out.append(''.join(buf))
    return '\n'.join(out)


# ---------------------------------------------------------------------------
# 言語ごとの宣言の形
# ---------------------------------------------------------------------------

_MODS = r'(?:(?:public|private|protected|internal|static|final|abstract|virtual|override|async|sealed|extern|unsafe|new|partial|readonly|synchronized|native|default|strictfp|open|inline|suspend|operator|infix|tailrec|external|required|mutating|nonmutating|convenience|dynamic|lazy|weak|fileprivate|nonisolated|export|declare|const|volatile|explicit|constexpr|friend|factory|covariant|late|implicit|lateinit|data|enum|annotation|inner|value|case|indirect)\s+)*'
_ATTRS = r'(?:(?:\[[^\]\n]*\]|@[\w.]+(?:\([^)\n]*\))?)\s*)*'
_TYPED = r'[\w<>\[\],.?:&*\s]+?[\s*&>\]?]\s*'


def _rx(pattern: str) -> 're.Pattern':
    return re.compile(pattern)


class _Lang(NamedTuple):
    type_rx: 're.Pattern'                 # 型の宣言。group('name')。group('kw') は種類
    func_rxs: Tuple['re.Pattern', ...]    # 型の外の関数。group('name')
    method_rxs: Tuple['re.Pattern', ...]  # 型の中の関数。group('name')
    ns_rx: Optional['re.Pattern']         # 名前空間・パッケージの宣言。group('name')
    private_rx: Optional['re.Pattern']    # 行にあれば非公開
    public_rx: Optional['re.Pattern']     # これが無い行は非公開（None なら見ない）


_JAVA_LIKE_METHOD = _rx(r'^\s*' + _ATTRS + _MODS + r'(?:<[^>\n]+>\s*)?' + _TYPED + r'(?P<name>\w+)\s*(?:<[^>\n]*>)?\s*\(')
_TS_FUNCS = (
    _rx(r'^\s*(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:async\s+)?function\s*\*?\s*(?P<name>\w+)\s*[(<]'),
    _rx(r'^\s*(?:export\s+)?(?:declare\s+)?(?:const|let|var)\s+(?P<name>\w+)\s*(?::[^=\n]+)?=\s*(?:async\s*)?(?:\([^)\n]*\)|\w+)\s*(?::[^=\n]+)?=>'),
    _rx(r'^\s*(?:export\s+)?(?:declare\s+)?(?:const|let|var)\s+(?P<name>\w+)\s*(?::[^=\n]+)?=\s*(?:async\s+)?function\b'),
)
_TS_METHODS = (
    _rx(r'^\s*(?:@[\w.]+(?:\([^)\n]*\))?\s*)*(?:(?:public|private|protected|static|async|readonly|override|abstract|get|set)\s+)*\*?\s*(?P<name>#?\w+)\s*(?:<[^>\n]*>)?\s*\('),
    _rx(r'^\s*(?:(?:public|private|protected|static|readonly|override)\s+)*(?P<name>#?\w+)\s*(?::[^=\n]+)?=\s*(?:async\s*)?(?:\([^)\n]*\)|\w+)\s*(?::[^=\n]+)?=>'),
)

LANGS: Dict[str, _Lang] = {
    'csharp': _Lang(
        _rx(r'\b(?P<kw>class|struct|interface|enum|record)\s+(?:class\s+|struct\s+)?(?P<name>\w+)'),
        (), (_JAVA_LIKE_METHOD,),
        _rx(r'^\s*namespace\s+(?P<name>[\w.]+)'),
        _rx(r'\bprivate\b'), _rx(r'\b(?:public|internal|protected)\b'),
    ),
    'java': _Lang(
        _rx(r'(?<![\w.])(?P<kw>class|interface|enum|record)\s+(?P<name>\w+)'),
        (), (_JAVA_LIKE_METHOD,),
        _rx(r'^\s*package\s+(?P<name>[\w.]+)'),
        _rx(r'\bprivate\b'), None,
    ),
    'kotlin': _Lang(
        _rx(r'(?<![\w.])(?P<kw>class|interface|object)\s+(?P<name>\w+)'),
        (_rx(r'\bfun\s+(?:<[^>\n]+>\s*)?(?:[\w<>?,.\s]+\.)?(?P<name>\w+)\s*\('),),
        (_rx(r'\bfun\s+(?:<[^>\n]+>\s*)?(?:[\w<>?,.\s]+\.)?(?P<name>\w+)\s*\('),),
        _rx(r'^\s*package\s+(?P<name>[\w.]+)'),
        _rx(r'\bprivate\b'), None,
    ),
    'swift': _Lang(
        _rx(r'(?<![\w.])(?P<kw>class|struct|enum|protocol|actor|extension)\s+(?!func\b|var\b|let\b|subscript\b)(?P<name>\w+)'),
        (_rx(r'\bfunc\s+(?P<name>\w+)\s*[<(]'),),
        (_rx(r'\bfunc\s+(?P<name>\w+)\s*[<(]'),),
        None,
        _rx(r'\b(?:private|fileprivate)\b'), None,
    ),
    'ts': _Lang(
        _rx(r'(?<![\w.$])(?P<kw>class)\s+(?P<name>\w+)'),
        _TS_FUNCS, _TS_METHODS,
        None,
        _rx(r'\bprivate\b|^\s*(?:static\s+)?#'), None,
    ),
    'go': _Lang(
        _rx(r'^type\s+(?P<name>\w+)\s+(?P<kw>struct|interface)\b'),
        (_rx(r'^func\s+(?P<name>\w+)\s*[(\[]'),), (),
        _rx(r'^package\s+(?P<name>\w+)'),
        None, None,
    ),
    'rust': _Lang(
        _rx(r'(?<![\w.])(?P<kw>struct|enum|trait|union|impl)\b(?:\s*<[^>\n]*>)?\s+(?:[\w:<>,\s]+?\s+for\s+)?(?P<name>\w+)'),
        (_rx(r'\bfn\s+(?P<name>\w+)'),),
        (_rx(r'\bfn\s+(?P<name>\w+)'),),
        None,
        None, _rx(r'\bpub\b'),
    ),
    'php': _Lang(
        _rx(r'(?<![\w$>:])(?P<kw>class|interface|trait|enum)\s+(?P<name>\w+)'),
        (_rx(r'\bfunction\s+&?\s*(?P<name>\w+)\s*\('),),
        (_rx(r'\bfunction\s+&?\s*(?P<name>\w+)\s*\('),),
        _rx(r'^\s*namespace\s+(?P<name>[\w\\]+)'),
        _rx(r'\bprivate\b'), None,
    ),
    'dart': _Lang(
        _rx(r'(?<![\w.])(?P<kw>class|mixin|enum|extension)\s+(?!on\b)(?P<name>\w+)'),
        (_rx(r'^\s*' + _ATTRS + _MODS + r'(?:' + _TYPED + r')?(?P<name>\w+)\s*(?:<[^>\n]*>)?\s*\([^;]*$'),),
        (_rx(r'^\s*' + _ATTRS + _MODS + r'(?:' + _TYPED + r')?(?P<name>\w+)\s*(?:<[^>\n]*>)?\s*\([^;]*$'),
         _rx(r'^\s*' + _ATTRS + _MODS + _TYPED + r'(?P<name>\w+)\s*(?:<[^>\n]*>)?\s*\('),),
        None,
        None, None,
    ),
    'scala': _Lang(
        _rx(r'(?<![\w.])(?P<kw>class|trait|object|enum)\s+(?P<name>\w+)'),
        (_rx(r'\bdef\s+(?P<name>\w+)'),),
        (_rx(r'\bdef\s+(?P<name>\w+)'),),
        _rx(r'^\s*package\s+(?P<name>[\w.]+)'),
        _rx(r'\bprivate\b'), None,
    ),
    'c': _Lang(
        _rx(r'(?<![\w.])(?P<kw>class|struct|union|enum)\s+(?:class\s+)?(?P<name>\w+)(?!\s*[\w*&(;,)>=])'),
        (_rx(r'^\s*(?:[\w:<>,*&~\[\]]+\s+)+[*&]*(?:(?P<owner>\w+)::)?(?P<name>~?\w+)\s*\('),),
        (_rx(r'^\s*(?:[\w:<>,*&~\[\]]+\s+)+[*&]*(?P<name>\w+)\s*\('),),
        _rx(r'^\s*namespace\s+(?P<name>[\w:]+)'),
        None, None,
    ),
}

GO_METHOD_RX = _rx(r'^func\s+\(\s*\w*\s*\*?\s*(?P<owner>\w+)(?:\[[^\]]*\])?\s*\)\s+(?P<name>\w+)\s*[(\[]')
# 型として数えない宣言（中の関数は、名前の型のメソッドとして数える）
TRANSPARENT_KW = {'extension', 'impl'}


# ---------------------------------------------------------------------------
# 定義を取り出す
# ---------------------------------------------------------------------------

TREE_SITTER_CONFIG = Path('scripts') / 'isdd' / 'tree_sitter.json'
_TS_TYPE_KINDS = ('definition.class', 'definition.module', 'definition.interface', 'definition.type', 'definition.struct',
                  'definition.enum', 'definition.trait', 'definition.object')
_TS_FUNC_KINDS = ('definition.function', 'definition.method', 'definition.macro')


class TreeSitterError(Exception):
    """tree_sitter.json に登録した言語を読めない（設定の誤り、パッケージが無い、版が違う、問い合わせが無い）"""


class TreeSitterLang(NamedTuple):
    ext: str
    package: str         # 配布パッケージの名前（例: tree-sitter-lua）
    version: str         # 固定した版
    module: str          # import する名前（例: tree_sitter_lua）
    function: str        # 文法を返す関数の名前（多くは language）


_ts_config_cache: Dict[str, Tuple[str, Dict[str, TreeSitterLang]]] = {}
_ts_unused_cache: Dict[str, List[str]] = {}
_ts_query_cache: Dict[str, tuple] = {}


def tree_sitter_config(root: Optional[Path] = None) -> Tuple[str, Dict[str, TreeSitterLang]]:
    """scripts/isdd/tree_sitter.json を読み、(tree-sitter 本体の版, 拡張子 → 言語の設定) を返す。ファイルが無ければ空"""
    path = (root or Path.cwd()) / TREE_SITTER_CONFIG
    key = str(path)
    if key in _ts_config_cache:
        return _ts_config_cache[key]
    result: Tuple[str, Dict[str, TreeSitterLang]] = ('', {})
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (ValueError, OSError) as e:
            raise TreeSitterError(f"{TREE_SITTER_CONFIG} を読めない: {e}")
        core = str(data.get('tree_sitter', '')) if isinstance(data, dict) else ''
        langs: Dict[str, TreeSitterLang] = {}
        entries = data.get('languages', {}) if isinstance(data, dict) else {}
        unused = data.get('unused', []) if isinstance(data, dict) else []
        _ts_unused_cache[key] = [str(e).lower() for e in unused] if isinstance(unused, list) else []
        if not isinstance(entries, dict) or (entries and not core):
            raise TreeSitterError(f"{TREE_SITTER_CONFIG} の languages に言語を書くときは、tree_sitter（本体の版）が要る")
        for ext, item in entries.items():
            ext = ext.lower()
            if ext in LANG_BY_EXT:
                raise TreeSitterError(f"{TREE_SITTER_CONFIG}: {ext} は同梱の処理で読む言語なので登録できない（1 つの言語を読む方法は 1 つ）")
            if not isinstance(item, dict) or not all(item.get(k) for k in ('package', 'version', 'module')):
                raise TreeSitterError(f"{TREE_SITTER_CONFIG}: {ext} に package・version・module が要る")
            langs[ext] = TreeSitterLang(ext, str(item['package']), str(item['version']), str(item['module']),
                                        str(item.get('function') or 'language'))
        result = (core, langs)
    _ts_config_cache[key] = result
    return result


def tree_sitter_decided(root: Optional[Path] = None) -> List[str]:
    """tree-sitter を使うか使わないかを決めた拡張子（languages に登録したものと、unused に書いたもの）"""
    _, langs = tree_sitter_config(root)
    return sorted(set(langs) | set(_ts_unused_cache.get(str((root or Path.cwd()) / TREE_SITTER_CONFIG), [])))


def _ts_installed_version(package: str) -> str:
    try:
        from importlib import metadata
        return metadata.version(package)
    except Exception:
        return ''


def _ts_query(core: str, lang: TreeSitterLang) -> tuple:
    """(Parser, Query, QueryCursor のクラス) を返す。揃わなければ TreeSitterError"""
    if lang.ext in _ts_query_cache:
        return _ts_query_cache[lang.ext]
    how = f"`python3 -m pip install tree-sitter=={core} {lang.package}=={lang.version}` で入れる（{TREE_SITTER_CONFIG} の版）"
    try:
        import importlib
        from tree_sitter import Language, Parser, Query, QueryCursor
        module = importlib.import_module(lang.module)
    except ImportError as e:
        raise TreeSitterError(f"{lang.ext} を読む tree-sitter が無い（{e}）。{how}")
    for package, want in (('tree-sitter', core), (lang.package, lang.version)):
        got = _ts_installed_version(package)
        if got != want:
            raise TreeSitterError(f"{package} の版が違う（固定した版 {want}、入っている版 {got or '不明'}）。{how}")
    source = getattr(module, 'TAGS_QUERY', None)
    if not source:
        tags = Path(module.__file__).parent / 'queries' / 'tags.scm'
        source = tags.read_text(encoding='utf-8') if tags.is_file() else ''
    if not source:
        raise TreeSitterError(f"{lang.package} に定義を拾う問い合わせ（tags.scm）が入っていないので、{lang.ext} は tree-sitter で読めない。{TREE_SITTER_CONFIG} から外す")
    try:
        language = Language(getattr(module, lang.function)())
        loaded = (Parser(language), Query(language, source), QueryCursor)
    except Exception as e:
        raise TreeSitterError(f"{lang.package} の文法か問い合わせを読み込めない: {e}")
    _ts_query_cache[lang.ext] = loaded
    return loaded


def _scan_tree_sitter(content: str, core: str, lang: TreeSitterLang) -> Scan:
    parser, query, cursor_class = _ts_query(core, lang)
    tree = parser.parse(content.encode('utf-8'))
    found = []   # (開始, 終了, 型か, 名前)
    for _, captures in cursor_class(query).matches(tree.root_node):
        kind = next((k for k in captures if k.startswith('definition.')), None)
        if kind is None or 'name' not in captures or kind not in _TS_TYPE_KINDS + _TS_FUNC_KINDS:
            continue
        node = captures[kind][0]
        name = captures['name'][0].text.decode('utf-8', errors='replace')
        found.append((node.start_byte, node.end_byte, kind in _TS_TYPE_KINDS, name))
    defs: List[Def] = []
    seen = set()
    types = [f for f in found if f[2]]
    for start, end, is_type, name in sorted(set(found)):
        if is_type:
            item = Def('class', name, '', _public_name(name))
        else:
            # いちばん内側で囲んでいる型を持ち主にする
            owners = [t for t in types if t[0] <= start and end <= t[1]]
            owner = min(owners, key=lambda t: t[1] - t[0])[3] if owners else ''
            short = name.rsplit('.', 1)[-1].rsplit(':', 1)[-1]
            item = Def('method' if owner else 'function', short, owner, _public_name(short))
        if item not in seen:
            seen.add(item)
            defs.append(item)
    return Scan(defs, '', _ts_blank_comments_and_strings(content, tree.root_node))


def _ts_blank_comments_and_strings(content: str, root) -> str:
    """コメントと文字列の節を空白にした本文（行の位置は元のまま）。依存チェックが名前の出現を探すのに使う"""
    if not hasattr(root, 'children'):
        return content
    data = bytearray(content.encode('utf-8'))
    stack = [root]
    while stack:
        node = stack.pop()
        kind = node.type
        if 'comment' in kind or kind in ('string', 'string_literal', 'string_content', 'quoted_content', 'heredoc_body'):
            for i in range(node.start_byte, node.end_byte):
                if data[i] not in (0x0A, 0x0D):
                    data[i] = 0x20
            continue
        stack.extend(node.children)
    return data.decode('utf-8', errors='replace')


_DECLARATION_ONLY = re.compile(
    r'^[ \t]*(?:'
    r'(?:pub(?:\([^)\n]*\))?[ \t]+)?(?:package|namespace|mod|use|import|using|library|part)\b[^;{}\n]*(?:\{[^{}]*\}[^;{}\n]*)?'
    r'|export[ \t]+(?:type[ \t]+)?(?:\*|\{[^{}]*\})[^;{}\n]*'
    r'|\#[ \t]*(?:include|pragma|ifndef|define|endif|import)\b[^\n]*'
    r'|\[assembly:[^\]\n]*\]'
    r');?[ \t]*$', re.M)


def has_no_code(content: str, ext: str) -> bool:
    """定義も実行文も無いファイルか（空、コメントだけ、パッケージ・名前空間の宣言と import・再公開だけ）。
    Python の空の __init__.py、Go の doc.go、Rust の mod.rs、TypeScript の再公開だけの index.ts など。対応表に載せるものが無い"""
    lang = lang_of(ext)
    if lang is None or ext.lower() in SFC_EXTS:   # コンポーネントは <template> だけでも画面を持つ
        return not content.strip()
    if lang == 'python':
        try:
            body = ast.parse(content).body
        except SyntaxError:
            return False
        for node in body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                continue
            if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id == '__all__' for t in node.targets):
                continue
            return False
        return True
    result = scan(content, ext)
    if result is None or result.defs:
        return False
    rest = _DECLARATION_ONLY.sub('', result.code)
    return not rest.strip(' \t\r\n;{}')


def tree_sitter_registered(ext: str) -> bool:
    """scripts/isdd/tree_sitter.json に登録した拡張子か"""
    return lang_of(ext) is None and ext.lower() in tree_sitter_config()[1]


def scan(content: str, ext: str) -> Optional[Scan]:
    """ファイルの中身から定義を取り出す。読めない言語なら None。tree_sitter.json に登録した言語が読めなければ TreeSitterError"""
    lang = lang_of(ext)
    if lang is None:
        core, langs = tree_sitter_config()
        if ext.lower() in langs:
            return _scan_tree_sitter(content, core, langs[ext.lower()])
        return None
    if lang == 'python':
        return Scan(_scan_python(content), '', content)
    if ext.lower() in SFC_EXTS:
        content = sfc_script(content)
    code = strip_code(content, lang)
    if lang == 'ruby':
        return Scan(_scan_ruby(code), '', code)
    nested: Set[str] = set()
    defs, namespace = _scan_braces(code, lang, nested)
    return Scan(defs, namespace, code, frozenset(nested))


def _public_name(name: str) -> bool:
    return not name.startswith('_')


def _scan_python(content: str) -> List[Def]:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []
    defs: List[Def] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs.append(Def('function', node.name, '', _public_name(node.name)))
        elif isinstance(node, ast.ClassDef):
            defs.append(Def('class', node.name, '', _public_name(node.name)))
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defs.append(Def('method', sub.name, node.name, _public_name(node.name) and _public_name(sub.name)))
    return defs


_RUBY_TYPE = re.compile(r'^(\s*)(?:class|module)\s+([A-Z][\w:]*)')
_RUBY_DEF = re.compile(r'^(\s*)def\s+(self\.)?([A-Za-z_]\w*[?!=]?)')
_RUBY_VIS = re.compile(r'^(\s*)(private|protected|public)\s*$')


def _scan_ruby(code: str) -> List[Def]:
    defs: List[Def] = []
    stack: List[Tuple[int, str]] = []       # (字下げ, 型の名前)
    private_at: Dict[int, bool] = {}        # 字下げ → その型の中で private 以降か
    for line in code.split('\n'):
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        while stack and indent <= stack[-1][0] and not line.strip().startswith('end'):
            private_at.pop(stack[-1][0], None)
            stack.pop()
        m = _RUBY_TYPE.match(line)
        if m:
            name = m.group(2).split('::')[-1]
            defs.append(Def('class', name, '', True))
            stack.append((indent, name))
            continue
        m = _RUBY_VIS.match(line)
        if m and stack:
            private_at[stack[-1][0]] = m.group(2) != 'public'
            continue
        m = _RUBY_DEF.match(line)
        if m:
            name = m.group(3)
            if stack and indent > stack[-1][0]:
                hidden = private_at.get(stack[-1][0], False) and not m.group(2)
                defs.append(Def('method', name, stack[-1][1], _public_name(name) and not hidden))
            elif not stack:
                defs.append(Def('function', name, '', _public_name(name)))
    return defs


def _scan_braces(code: str, lang: str, nested: Optional[Set[str]] = None) -> Tuple[List[Def], str]:
    spec = LANGS[lang]
    defs: List[Def] = []
    seen = set()
    namespace = ''
    # 入れ子の積み重ね。要素は (種類, 名前, 公開か, 宣言の語)。種類は 'type' / 'ns' / 'code'
    stack: List[Tuple[str, str, bool, str]] = []
    # 波かっこが開くのを待っている宣言。種類は 'type' / 'ns' / 'code' / 'cfunc'（C / C++ の型の外の関数）
    pending: Optional[Tuple[str, str, bool, str]] = None
    state = {'paren': 0}

    def add(kind: str, name: str, owner: str, public: bool) -> None:
        key = (kind, name, owner)
        if key not in seen:
            seen.add(key)
            defs.append(Def(kind, name, owner, public))

    def declare(segment: str) -> None:
        """波かっこ・セミコロン・行末で区切った 1 区切りを、いまの入れ子の位置で読む。"""
        nonlocal pending, namespace
        scope = stack[-1][0] if stack else 'top'
        if scope == 'code' or not segment.strip():
            return
        owner = next((e[1] for e in reversed(stack) if e[0] == 'type'), '')
        owner_kw = next((e[3] for e in reversed(stack) if e[0] == 'type'), '')
        owner_public = all(e[2] for e in stack if e[0] == 'type')
        if spec.ns_rx is not None:
            m = spec.ns_rx.search(segment)
            if m:
                if lang == 'scala' and namespace and m.group('name') != 'object':
                    namespace = namespace + '.' + m.group('name')   # package a のあとに package b と重ねて書く形は a.b
                else:
                    namespace = namespace or m.group('name')
                pending = ('ns', m.group('name'), True, 'ns')
                return
        m = spec.type_rx.search(segment)
        if m and m.group('name') not in KEYWORDS:
            kw, name = m.group('kw'), m.group('name')
            hidden = spec.private_rx is not None and spec.private_rx.search(segment[:m.start()])
            public = _public_name(name) and not hidden
            if kw in TRANSPARENT_KW:
                # 型の定義ではない（Swift の extension、Rust の impl）。中の関数は、その名前の型のメソッドとして数える
                if kw == 'impl' and re.search(r'\bfor\b', m.group(0)):
                    kw = 'impl_for'
                pending = ('type', name, True, kw)
            elif lang == 'c':
                pending = ('type', name, public, 'ctype')   # 波かっこが開いた時に数える（前方宣言を数えない）
            else:
                add('class', name, '', public and owner_public)
                if owner and nested is not None:
                    nested.add(name)
                pending = ('type', name, public, kw)
            return
        if lang == 'kotlin' and owner and re.search(r'\bcompanion\s+object\b', segment):
            pending = ('type', owner, True, 'object')   # 名前の無い型は、外側の型の続きとして扱う
            return
        found = _match_function(segment, lang, spec, scope == 'type', owner, owner_kw)
        if found is None:
            return
        name, explicit_owner, public = found
        fn_owner = explicit_owner or (owner if scope == 'type' else '')
        if lang == 'c' and not fn_owner:
            pending = ('cfunc', name, public, '')        # 本体が開いた時に数える（宣言だけの行を数えない）
            return
        add('method' if fn_owner else 'function', name, fn_owner, public and (owner_public or bool(explicit_owner)))
        pending = ('code', name, True, '')

    lines = code.split('\n')
    for idx, line in enumerate(lines):
        if lang == 'c' and line.lstrip().startswith('#'):
            continue
        start = 0
        seg_paren = state['paren']
        for pos, ch in enumerate(line):
            if ch == '(':
                state['paren'] += 1
            elif ch == ')':
                state['paren'] = max(0, state['paren'] - 1)
            elif ch in '{};' and (ch != ';' or state['paren'] == 0):
                if seg_paren == 0:
                    declare(line[start:pos])
                if ch == '{':
                    if pending is not None and pending[0] == 'cfunc':
                        add('function', pending[1], '', pending[2])
                        stack.append(('code', pending[1], True, ''))
                    elif pending is not None and pending[0] in ('type', 'ns'):
                        if pending[3] == 'ctype':
                            add('class', pending[1], '', pending[2])
                        stack.append(pending)
                    else:
                        stack.append(('code', '', True, ''))
                elif ch == '}' and stack:
                    stack.pop()
                pending = None
                start = pos + 1
                seg_paren = state['paren']
        if seg_paren == 0:
            declare(line[start:])
        if lang in NEWLINE_LANGS and state['paren'] == 0 and pending is not None:
            # 文の終わりにセミコロンを書かない言語。次の行が波かっこで始まらなければ、この宣言には本体が無い
            following = next((ln.strip() for ln in lines[idx + 1:] if ln.strip()), '')
            if not line.rstrip().endswith((',', ':', '->', '=', '(')) and not following.startswith(('{', 'where', ':', 'extends', 'implements', 'with')):
                pending = None
    return defs, namespace


def _match_function(line: str, lang: str, spec: _Lang, in_type: bool, owner: str, owner_kw: str = '') -> Optional[Tuple[str, str, bool]]:
    """行が関数の宣言なら (名前, 行に書かれた持ち主の型, 公開か) を返す。"""
    if lang == 'go':
        m = GO_METHOD_RX.match(line)
        if m:
            return m.group('name'), m.group('owner'), _public_name(m.group('name'))
    for rx in (spec.method_rxs if in_type else spec.func_rxs):
        m = rx.search(line)
        if not m:
            continue
        name = m.group('name')
        head = line[:m.start('name')]
        # TypeScript / JavaScript の function・const の宣言の名前は、制御文ではない（go・select・match なども関数の名前に使える）
        declared = lang == 'ts' and re.search(r'\b(?:function\s*\*?|const|let|var)\s*$', head)
        if (name in KEYWORDS and lang in KEYWORD_LANGS and not declared) or name == owner or name.lstrip('~') == owner:
            continue   # 制御文、コンストラクタ、デストラクタ
        if re.search(r'\b(?:return|new|throw|await|else|yield|case|typedef|using|delete|goto)\b', head) or '=' in head.replace('==', '').replace('=>', '') and lang not in ('ts', 'kotlin', 'scala', 'swift', 'rust', 'php'):
            continue   # 式の中の呼び出し、初期化の式
        explicit_owner = ''
        if 'owner' in rx.groupindex and m.group('owner'):
            explicit_owner = m.group('owner')
        public = _public_name(name) and not name.startswith('#')
        if spec.private_rx is not None and spec.private_rx.search(head):
            public = False
        if spec.public_rx is not None and not spec.public_rx.search(head):
            # 公開の修飾子が要る言語。インターフェース・トレイトの中と、トレイトの実装の中は修飾子が無くても公開
            public = public and in_type and owner_kw in ('interface', 'trait', 'impl_for')
        if lang == 'c' and re.search(r'\bstatic\b', head) and not in_type:
            public = False
        return name, explicit_owner, public
    return None

