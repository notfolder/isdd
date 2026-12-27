#!/usr/bin/env python3
"""E2E の結果が、今のコードに対するものかを決める（acceptance_checker.py・e2e_run.py・e2e_isolated.py・unittest_junit.py の共通の部品）

ファイルの中身の指紋（ハッシュ）を、テストを流したときに結果と一緒に残し、今の指紋と比べる。変わったファイルごとに、
流し直すテストファイルを決める。

  - テストファイル: そのファイル。ほかのテストが名前で参照していれば、そのテストも
  - scripts/isdd/e2e_inputs.json に宣言したファイル: 宣言したテストと、名前で参照しているテスト
  - ほか（製品のコード、宣言の無いファイル、依存とビルドの設定ファイル、ソースの外の設定やデータ）: 全部のテスト

ソースとテストの外のファイルは、git に入っているものを、文書と道具の設定（UNWATCHED_*）を除いて全部見る。製品が読まないものは、
宣言の tests を空にして外す。git に入っていないもの（テストが書き出したものなど）は、変わっても数えない。

置き場所:
  scripts/isdd/e2e_run.json      流し方の設定（書き方は e2e_run.py）
  scripts/isdd/e2e_inputs.json   宣言 {"inputs": [{"path": "...", "tests": ["..."], "reason": "..."}]}（path と tests はグロブ）
  <E2E>/results/e2e_run.json     記録（git に入れない）

設計書 8-2 で「確かめる段階」を「単体」「結合」にしたテストは、短い時間で終わるので、ファイルごとに選ばない。ソースと、
そのテストのあるフォルダと、依存とビルドの設定ファイルのどれかが変わったら、全部を流し直す。
"""

import fnmatch
import glob
import hashlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import time
import tokenize
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import source_scanner  # noqa: E402

CONFIG = Path('scripts') / 'isdd' / 'e2e_run.json'
INPUTS = Path('scripts') / 'isdd' / 'e2e_inputs.json'
TARGETS = Path('scripts') / 'isdd' / 'targets.json'
RECORD_NAME = 'e2e_run.json'
RECORD_VERSION = 1
# git_check.py が一時フォルダで検査するときに、git に入るファイルの一覧（NUL 区切り）を渡す
FILE_LIST_ENV = 'ISDD_FILE_LIST'
# 同じく、一時フォルダに取り出していないファイルの指紋（JSON。名前 → 指紋）を渡す
FILE_PRINTS_ENV = 'ISDD_FILE_PRINTS'
# git に入っていないファイルの指紋の先頭に付ける印。中身は残すが、変わったファイルに数えない
UNTRACKED = '?'

# ソースとテストの外にあるとき、見ないファイル（製品の動きを変えないもの）
UNWATCHED_DIRS = ('docs', '.history', '.agents', '.claude', '.codex', '.cursor', '.gemini', '.windsurf',
                  '.github', '.gitlab', '.circleci', '.vscode', '.idea', '.vs', '.githooks')
UNWATCHED_SUFFIXES = ('.md', '.markdown', '.rst', '.adoc', '.pdf', '.doc', '.docx', '.ppt', '.pptx', '.odt', '.odp', '.rtf', '.code-workspace')
UNWATCHED_NAMES = {'.gitignore', '.gitattributes', '.gitmodules', '.gitkeep', '.keep', '.mailmap', '.git-blame-ignore-revs', '.ds_store',
                   '.editorconfig', '.gitlab-ci.yml', '.travis.yml', 'azure-pipelines.yml', 'bitbucket-pipelines.yml', 'jenkinsfile',
                   '.mcp.json', '.cursorrules', '.windsurfrules'}
_LICENSE_RX = re.compile(r'(licen[sc]e|copying|notice)([-_.](md|txt|mit|apache|bsd|gpl|lgpl|2\.0)|-.*)?', re.I)

# 依存パッケージとビルドの設定。ソースのディレクトリの外にあっても、変わったら全部のテストを流し直す
BUILD_FILES = (
    'package.json', 'package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml', 'pnpm-workspace.yaml',
    'bun.lock', 'bun.lockb', 'deno.json', 'deno.lock', 'tsconfig*.json',
    'requirements*.txt', 'requirements*.in', 'constraints*.txt', 'pyproject.toml', 'poetry.lock', 'uv.lock', 'pdm.lock', 'Pipfile',
    'Pipfile.lock', 'setup.py', 'setup.cfg',
    'go.mod', 'go.sum', 'go.work', 'Cargo.toml', 'Cargo.lock', 'Gemfile', 'Gemfile.lock', '*.gemspec', 'composer.json', 'composer.lock',
    'pom.xml', 'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts', 'gradle.properties',
    'gradle.lockfile', 'libs.versions.toml',
    '*.csproj', '*.fsproj', '*.vbproj', '*.sln', '*.slnx', 'Directory.Build.props', 'Directory.Build.targets',
    'Directory.Packages.props', 'packages.lock.json', 'packages-lock.json', 'global.json', 'nuget.config',
    'Package.swift', 'Package.resolved', 'Podfile', 'Podfile.lock', 'pubspec.yaml', 'pubspec.lock', 'mix.exs', 'mix.lock',
    '*.rockspec', 'CMakeLists.txt', 'Makefile',
    'Dockerfile', 'Dockerfile.*', '*.Dockerfile', '*.dockerfile', 'docker-compose*.yml', 'docker-compose*.yaml',
    'compose.yml', 'compose.yaml', 'compose.*.yml', 'compose.*.yaml',
)
_BUILD_RX = re.compile('|'.join(fnmatch.translate(p) for p in BUILD_FILES))


def is_build_file(rel: str) -> bool:
    return bool(_BUILD_RX.match(rel.rsplit('/', 1)[-1])) or rel == 'Packages/manifest.json' or rel.endswith('/Packages/manifest.json')


def is_unwatched(rel: str) -> bool:
    """ソースとテストの外にあるとき、変わっても流し直しを求めないファイルか"""
    top, name = rel.split('/', 1)[0], rel.rsplit('/', 1)[-1].lower()
    return ('/' in rel and top in UNWATCHED_DIRS) or name.endswith(UNWATCHED_SUFFIXES) or name in UNWATCHED_NAMES \
        or _LICENSE_RX.fullmatch(name) is not None


def is_program(rel: str) -> bool:
    """プログラム言語のファイルか。SQL は、製品が読むデータの定義のことが多いので数えない"""
    suffix = Path(rel).suffix.lower()
    return suffix != '.sql' and (suffix in source_scanner.LANG_BY_EXT or suffix in source_scanner.UNSCANNED_SOURCE_EXTS)


def test_folder(rel: str) -> str:
    """テストのファイルが入っている、テスト用のフォルダ（tests、Core.Tests など）。無ければ、そのファイルだけ"""
    parts = rel.split('/')
    for i, part in enumerate(parts[:-1]):
        if re.search(r'(tests?|specs?)_*$', part, re.I) and part.lower() not in ('latest', 'contest', 'contests'):
            return '/'.join(parts[:i + 1])
    return rel


def norm(path: str) -> str:
    return os.path.normpath(str(path)).replace(os.sep, '/')


def glob_match(rel: str, pattern: str) -> bool:
    """グロブに当たるか。** はフォルダをまたぎ、* はまたがない。フォルダの名前だけなら、その下の全部"""
    pattern = norm(pattern)
    if rel == pattern or rel.startswith(pattern + '/'):
        return True
    out, i = '', 0
    while i < len(pattern):
        if pattern.startswith('**/', i):
            out, i = out + '(?:.*/)?', i + 3
        elif pattern.startswith('**', i):
            out, i = out + '.*', i + 2
        elif pattern[i] == '*':
            out, i = out + '[^/]*', i + 1
        elif pattern[i] == '?':
            out, i = out + '[^/]', i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.fullmatch(out, rel) is not None


# ---- ファイルの一覧と指紋 ----

def git_files(root: Path, options: Tuple[str, ...] = ('-co', '--exclude-standard')) -> Optional[List[str]]:
    try:
        proc = subprocess.run(['git', 'ls-files', *options, '-z'], cwd=str(root), capture_output=True)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return [n for n in proc.stdout.decode('utf-8', errors='surrogateescape').split('\0') if n]


def walk_files(root: Path) -> List[str]:
    found = []
    for base, dirs, files in os.walk(str(root)):
        dirs[:] = [d for d in dirs if not source_scanner.is_skipped_dir(Path(base) / d)]
        rel = os.path.relpath(base, str(root))
        found.extend(norm(os.path.join(rel, f)) for f in files)
    return found


def file_targets(root: Path) -> List[str]:
    """ファイル単位で対応表に載せる範囲（targets.json の files。設計書第 7 章に書いたグロブ）"""
    try:
        data = json.loads((root / TARGETS).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    files = data.get('files') if isinstance(data, dict) else None
    return [str(f).strip() for f in files if str(f).strip()] if isinstance(files, list) else []


class Scope:
    """指紋を取る範囲。ソースのディレクトリ、ファイル単位で載せる範囲、E2E のディレクトリ（results/ を除く）、依存とビルドの設定ファイルと、
    その外のファイル（is_unwatched を除く）。lower_tests（対応表が指すテストのファイル）のうち E2E の外のものは、フォルダごと外す"""

    def __init__(self, src_dirs: Iterable[str], test_dirs: Iterable[str], files: Iterable[str] = (), lower_tests: Iterable[str] = ()):
        self.src = [norm(d) for d in src_dirs]
        self.tests = [norm(d) for d in test_dirs]
        self.file_globs = list(files)
        self.lower_folders = sorted({test_folder(norm(t)) for t in lower_tests if not self.in_tests(norm(t))})
        self.untracked: Set[str] = set()   # files() で見つけた、ソースとテストの外の、git に入っていないファイル
        self._seen: Dict[str, Tuple[Tuple[int, int, int], str]] = {}

    @staticmethod
    def _under(rel: str, dirs: List[str]) -> bool:
        return any(d == '.' or rel == d or rel.startswith(d + '/') for d in dirs)

    def in_tests(self, rel: str) -> bool:
        return self._under(rel, self.tests)

    def in_files(self, rel: str) -> bool:
        return any(glob_match(rel, g) for g in self.file_globs)

    def in_src(self, rel: str) -> bool:
        return self._under(rel, self.src) or self.in_files(rel)

    def has(self, rel: str) -> bool:
        if rel.startswith('scripts/isdd/') or any(rel.startswith(d + '/results/') for d in self.tests):
            return False
        return not self.outside(rel) or not (is_unwatched(rel) or self._under(rel, self.lower_folders))

    def outside(self, rel: str) -> bool:
        """ソース、テスト、依存とビルドの設定ファイルのどれでもないか"""
        return not (self.in_src(rel) or self.in_tests(rel) or is_build_file(rel))

    def files(self, root: Path) -> List[str]:
        """git が管理するファイルと、無視されていない未コミットのファイル。git が無ければ、フォルダをたどって探す"""
        listed = os.environ.get(FILE_LIST_ENV)
        tracked: Optional[Set[str]] = None
        if listed and Path(listed).is_file():
            names = Path(listed).read_bytes().decode('utf-8', errors='surrogateescape').split('\0')
            tracked = set(names)
        else:
            names = git_files(root)
            tracked = set(git_files(root, ('-c',)) or ()) if names is not None else set()
            if names is None:
                names = walk_files(root)
        out = []
        for name in sorted(set(names)):
            if not name or not self.has(name):
                continue
            path = root / name
            if path.is_dir() and not path.is_symlink():   # サブモジュール
                out.extend(n for n in (name + '/' + n for n in (git_files(path) or walk_files(path))) if self.has(n))
            else:
                out.append(name)
                if name not in tracked and self.outside(name):
                    self.untracked.add(name)
        return out

    def prints(self, root: Path) -> Dict[str, str]:
        """範囲のファイルの指紋。外のファイルは大きいことがあるので、時刻と大きさが同じなら読み直さない"""
        self.untracked = set()
        names = self.files(root)
        prints: Dict[str, str] = {}
        given = _given_prints()
        for name in names:
            if not self.outside(name):
                continue
            if name in given:
                prints[name] = given[name]
                continue
            try:
                stat = (root / name).lstat()
            except OSError:
                continue
            key = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
            if (root / name).is_symlink() or self._seen.get(name, (None, ''))[0] != key:
                self._seen[name] = (key, fingerprint(root, [name]).get(name, ''))
            if self._seen[name][1]:
                prints[name] = (UNTRACKED if name in self.untracked else '') + self._seen[name][1]
        prints.update(fingerprint(root, [n for n in names if not self.outside(n)]))
        return prints


class LowerScope(Scope):
    """単体テスト・結合テストの指紋を取る範囲。ソースのディレクトリ、対応表に載せたテストのあるフォルダ（ソースの外なら、一番上の
    フォルダの全部）、依存とビルドの設定ファイル。E2E のディレクトリは見ない"""

    def __init__(self, src_dirs: Iterable[str], e2e_dirs: Iterable[str], test_files: Iterable[str], files: Iterable[str] = ()):
        super().__init__(src_dirs, (), files)
        self.e2e = [norm(d) for d in e2e_dirs]
        self.tests = sorted({norm(t).split('/', 1)[0] for t in test_files if not self.in_src(norm(t))})

    def has(self, rel: str) -> bool:
        return not self._under(rel, self.e2e) and super().has(rel)


STAGE_COLUMN = '確かめる段階'
LOWER_STAGES = ('単体', '結合')
STAGE_E2E = 'E2E'


def read_stages(lines: Iterable[str]) -> Dict[str, str]:
    """設計書の表の「確かめる段階」の列（DS-TS → 単体 / 結合 / E2E）。列の無い表の DS-TS は入れない。どれでもない値はそのまま返す"""
    stages: Dict[str, str] = {}
    col: Optional[int] = None
    for line in lines:
        text = line.strip()
        if not text.startswith('|'):
            col = None
            continue
        cells = [c.strip(' `*') for c in text.strip('|').split('|')]
        if col is None:
            col = next((i for i, c in enumerate(cells) if c == STAGE_COLUMN), None)
            continue
        ds = re.search(r'\bDS-TS(?:-[A-Z0-9][A-Z0-9_]*)+', ' '.join(cells[:2]))   # 変更設計書では、先頭に区分の列があることがある
        if ds:
            value = cells[col] if col < len(cells) else ''
            stages[ds.group(0)] = next((s for s in LOWER_STAGES + (STAGE_E2E,) if value.startswith(s)), value or STAGE_E2E)
    return stages


_given: Dict[str, Dict[str, str]] = {}


def _given_prints() -> Dict[str, str]:
    path = os.environ.get(FILE_PRINTS_ENV)
    if not path:
        return {}
    if path not in _given:
        _given[path] = json.loads(Path(path).read_text(encoding='utf-8'))
    return _given[path]


def fingerprint(root: Path, names: Iterable[str]) -> Dict[str, str]:
    """ファイルごとの中身の指紋。無いファイルは入れない"""
    prints: Dict[str, str] = {}
    given = _given_prints()
    for name in names:
        if name in given:
            prints[name] = given[name]
            continue
        path = root / name
        try:
            if path.is_symlink():
                # 行き先と、行き先の中身（フォルダなら、中のファイル全部）
                data = b'link:' + os.fsencode(os.readlink(str(path)))
                if path.is_file():
                    data += path.read_bytes()
                elif path.is_dir():
                    for sub in sorted(walk_files(path)):
                        data += os.fsencode(sub) + file_hash(path / sub).encode('ascii')
            elif path.is_file():
                data = path.read_bytes()
            else:
                continue
        except OSError:
            data = b'unreadable'
        prints[name] = hashlib.sha1(data).hexdigest()[:16]
    return prints


def changed_paths(old: Dict[str, str], new: Dict[str, str]) -> List[str]:
    """中身が変わった・足された・消されたファイル。改名は、消えたファイルと足されたファイルの 2 つになる。git に入っていないファイルは
    数えず、あとから git に入ったときは、残してあった指紋と比べる"""
    def differs(a: Optional[str], b: Optional[str]) -> bool:
        if (b if b is not None else a or '').startswith(UNTRACKED):
            return False
        return (a.lstrip(UNTRACKED) if a is not None else None) != b
    return sorted(p for p in set(old) | set(new) if differs(old.get(p), new.get(p)))


def file_hash(path: Path) -> str:
    try:
        return hashlib.sha1(path.read_bytes()).hexdigest()[:16]
    except OSError:
        return ''


# ---- 設定と記録 ----

def load_json(path: Path) -> Tuple[dict, str]:
    """(中身, エラー)。ファイルが無ければ空"""
    if not path.is_file():
        return {}, ''
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, OSError) as e:
        return {}, f"{path} を読めません: {e}"
    return (data, '') if isinstance(data, dict) else ({}, f"{path} の一番外側は {{ }} にする")


def load_config(root: Path) -> Tuple[dict, str]:
    """(流し方の設定, エラー)。値の型が違えば、設定を使わずにエラーを返す"""
    config, error = load_json(root / CONFIG)
    if error:
        return {}, error

    def is_list(value) -> bool:
        return value is None or (isinstance(value, list) and all(isinstance(v, str) for v in value))
    if config.get('isolated') is False:
        config['isolated'] = None
    isolated = config.get('isolated')
    bad = [k for k in ('command', 'release_command') if not isinstance(config.get(k) or '', str)]
    bad += [k for k in ('release_tests', 'tests', 'lower_commands') if not is_list(config.get(k))]
    if isolated is not None and not (isinstance(isolated, dict) and is_list(isolated.get('carry')) and is_list(isolated.get('env'))):
        bad.append('isolated')
    if bad:
        return {}, f"{CONFIG.as_posix()} の {'・'.join(bad)} の書き方が違う（command は文字列、release_tests・tests・lower_commands は文字列の一覧、" \
                   'isolated は null か {"carry": [...], "env": [...]}）'
    return config, ''


def load_record(results: Path) -> dict:
    data, _ = load_json(results / RECORD_NAME)
    if data.get('version') != RECORD_VERSION:
        data = {}
    return {'version': RECORD_VERSION, 'snapshots': data.get('snapshots') or {}, 'files': data.get('files') or {},
            'full': data.get('full') or None, 'lower': data.get('lower') or None}


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text, encoding='utf-8')
    os.replace(str(tmp), str(path))


def save_record(results: Path, record: dict) -> None:
    used = {f['snapshot'] for f in list(record['files'].values()) + [record.get('lower') or {}] if 'snapshot' in f}
    record['snapshots'] = {k: v for k, v in record['snapshots'].items() if k in used}
    write_atomic(results / RECORD_NAME, json.dumps(record, ensure_ascii=False) + '\n')


def add_snapshot(record: dict, prints: Dict[str, str]) -> str:
    key = hashlib.sha1(json.dumps(prints, sort_keys=True).encode('utf-8')).hexdigest()[:16]
    record['snapshots'][key] = prints
    return key


def result_name(test_file: str, test_dir: str) -> str:
    """テストファイルごとの結果の XML の名前"""
    rel = norm(test_file)
    short = rel[len(norm(test_dir)) + 1:] if rel.startswith(norm(test_dir) + '/') else rel
    slug = re.sub(r'[^0-9A-Za-z]+', '-', short).strip('-') or 'test'
    return f"run-{slug[:80]}-{hashlib.sha1(rel.encode('utf-8')).hexdigest()[:6]}.xml"


def is_own_result(name: str) -> bool:
    """e2e_run.py が書いた XML の名前か（記録と合わなくなったものを、記録の無い結果として読まないため）"""
    return re.fullmatch(r'run-(.+-[0-9a-f]{6}|batch-\d+|lower-\d+-\d+)\.xml', name) is not None


# ---- コメントを除く（名前の検索で、説明に出てくるだけの名前を数えないため） ----

_C_LIKE = {'.cs', '.java', '.kt', '.kts', '.swift', '.go', '.rs', '.c', '.h', '.cc', '.cpp', '.hpp', '.m', '.mm', '.scala', '.dart',
           '.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts', '.shader', '.hlsl', '.cginc', '.compute', '.css', '.scss'}
_HASH = {'.sh', '.bash', '.rb', '.yaml', '.yml', '.toml', '.ps1'}
# 文字列は先に当てて残す（文字列の中の // や # をコメントと読まない）
_C_RX = re.compile(r'(@"(?:""|[^"])*"|"""(?:.|\n)*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`)|//[^\n]*|/\*(?:.|\n)*?\*/')
# JavaScript の正規表現（/\/*$/ など）の中の /* と // を、コメントと読まない
_JS = {'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts'}
_JS_RX = re.compile(r'((?:(?<=[(,=:\[!&|?{};>\n])|\breturn)[ \t]*/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/|'
                    + _C_RX.pattern[1:], re.M)
_HASH_RX = re.compile(r'("(?:\\.|`.|[^"\\`])*"|\'[^\']*\')|(?<!\S)#[^\n]*')
_HTML_RX = re.compile(r'(\0)|<!--(?:.|\n)*?-->')


def without_comments(text: str, suffix: str) -> str:
    """コメントを空白にする。読めない言語と、読み間違えたときは、元のまま（名前を多めに見つける側）"""
    suffix = suffix.lower()
    if suffix == '.py':
        lines = [line + '\n' for line in text.split('\n')]   # splitlines は改ページ文字でも分けるので、行番号がずれる
        cut = []
        try:
            first = True   # 行の先頭にある文字列だけの文は、説明（docstring）
            tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
            for i, tok in enumerate(tokens):
                if tok.type == tokenize.COMMENT or (tok.type == tokenize.STRING and first and tokens[i + 1].type == tokenize.NEWLINE):
                    cut.append((tok.start, tok.end))
                if tok.type not in (tokenize.COMMENT, tokenize.NL):
                    first = tok.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING)
        except (tokenize.TokenError, SyntaxError, IndexError):
            return text
        for (r1, c1), (r2, c2) in reversed(cut):
            if r1 == r2:
                lines[r1 - 1] = lines[r1 - 1][:c1] + ' ' + lines[r1 - 1][c2:]
            else:
                lines[r1 - 1:r2] = [lines[r1 - 1][:c1] + '\n'] + ['\n'] * (r2 - r1 - 1) + [lines[r2 - 1][c2:]]
        return ''.join(lines)[:-1]
    rx = _JS_RX if suffix in _JS else _C_RX if suffix in _C_LIKE else _HASH_RX if suffix in _HASH else _HTML_RX if suffix in ('.html', '.htm', '.xml', '.svg') else None
    return rx.sub(lambda m: m.group(1) or ' ', text) if rx else text


# 拡張子を書かずに、ファイルの名前だけで互いを参照しうる言語の組
_FAMILIES = ({'.py', '.pyi'}, {'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts', '.vue', '.svelte'}, {'.cs', '.fs', '.vb'},
             {'.java', '.kt', '.kts', '.scala', '.groovy'}, {'.c', '.h', '.cc', '.cpp', '.hpp', '.m', '.mm', '.swift'}, {'.go'}, {'.rs'},
             {'.rb'}, {'.php'}, {'.dart'}, {'.lua'}, {'.ex', '.exs'}, {'.sh', '.bash', '.bats', '.ps1'})


def _family(rel: str) -> int:
    """言語の組の番号。データのファイルや知らない言語は -1"""
    suffix = Path(rel).suffix.lower()
    return next((i for i, f in enumerate(_FAMILIES) if suffix in f), -1)


# ---- 変わったファイルから、流し直すテストを決める ----

class Impact:
    """今のファイルと宣言から、変わったファイルごとに、流し直すテストファイルを決める"""

    def __init__(self, root: Path, scope: Scope, prints: Dict[str, str], extra_tests: Iterable[str] = (), config: Optional[dict] = None):
        self.root = root
        self.scope = scope
        self.prints = prints
        self.errors: List[str] = []
        self._texts: Dict[str, str] = {}
        if config is None:
            config, error = load_config(root)
            if error:
                self.errors.append(error)
        self.config = config
        self._extra = {norm(t) for t in extra_tests}
        self.test_files = [p for p in prints if self.is_test_file(p)]
        self.notes: List[str] = []        # 宣言の漏れ、使わなかった宣言
        self._cache: Dict[str, Optional[Set[str]]] = {}
        self.inputs = self._read_inputs()

    def is_test_file(self, rel: str) -> bool:
        name = rel.rsplit('/', 1)[-1]
        if not self.scope.in_tests(rel) or name in ('conftest.py', '__init__.py'):
            return False
        if rel in self._extra or any(glob_match(rel, g) for g in self.config.get('tests') or []):
            return True
        if not source_scanner.is_test_file(Path(name)):
            return False
        # 名前が test_ で始まるだけの Python の共通コード（クラスもテスト関数も無い）は、テストファイルに数えない
        return not (rel.endswith('.py') and rel in self.prints
                    and not re.search(r'^\s*(class\s|(async\s+)?def\s+test|def\s+load_tests)|^\s*raise\s', self._text(rel), re.M))

    def _read_inputs(self) -> List[dict]:
        data, error = load_json(self.root / INPUTS)
        if error:
            self.errors.append(error + "（宣言を使わずに判定した）")
            return []
        good = []
        if not isinstance(data.get('inputs') or [], list):
            self.errors.append(f"{INPUTS.as_posix()} の inputs は一覧にする（宣言を使わずに判定した）")
            return []
        for i, item in enumerate(data.get('inputs') or [], 1):
            where = f"{INPUTS.as_posix()} の {i} 件目"
            if not isinstance(item, dict) or not isinstance(item.get('path'), str) or not isinstance(item.get('tests'), list) \
                    or not str(item.get('reason') or '').strip():
                self.errors.append(f"{where}: path（文字列）、tests（一覧）、reason（理由）を書く（この宣言は使わない）")
                continue
            if not any(glob_match(p, item['path']) for p in self.prints):
                self.errors.append(f"{where}: path の {item['path']} に当たるファイルが無い（この宣言は使わない）")
                continue
            lost = [t for t in item['tests'] if not any(glob_match(f, t) for f in self.test_files)]
            if lost:
                self.errors.append(f"{where}: tests の {', '.join(lost)} に当たるテストファイルが無い（この宣言は使わない）")
                continue
            good.append(item)
        return good

    def declared(self, rel: str) -> Optional[Set[str]]:
        """宣言されたテストファイル。宣言が無ければ None"""
        hits = [i for i in self.inputs if glob_match(rel, i['path'])]
        if not hits:
            return None
        if self.scope.outside(rel) and not is_program(rel) and any(i['tests'] for i in hits):
            self.notes.append(f"{rel} は製品の設定やデータなので、関係するテストを絞る宣言を使わずに、全部のテストを流し直す扱いにした"
                              "（製品が読まないファイルなら、tests を空にして理由を書く）")
            return None
        return {f for i in hits for t in i['tests'] for f in self.test_files if glob_match(f, t)}

    def reason(self, rel: str) -> str:
        return '、'.join(dict.fromkeys(str(i['reason']).strip() for i in self.inputs if glob_match(rel, i['path'])))

    def _text(self, rel: str) -> str:
        if rel not in self._texts:
            try:
                raw = (self.root / rel).read_bytes()
                self._texts[rel] = '' if b'\0' in raw[:4096] else without_comments(raw.decode('utf-8', errors='replace'), Path(rel).suffix)
            except OSError:
                self._texts[rel] = ''
        return self._texts[rel]

    def _referrers(self, rel: str) -> List[str]:
        """ファイルの名前（拡張子を除く）が、単語として書いてあるほかのファイル。小文字の 1 語だけの名前（mail など）は、
        別の言語のファイルではふつうの語と区別できないので、拡張子まで（mail.py）か、フォルダから（support.mail、support/mail）
        書いてあるものだけを数える"""
        parent, _, name = ('/' + rel).rpartition('/')
        folder = parent.rsplit('/', 1)[-1]
        stem = name.split('.', 1)[0] if not name.startswith('.') else name
        if stem in ('', '__init__', 'index', 'main') and folder:   # 名前では使う側を探せない
            stem = folder
        word = r'(?<![0-9A-Za-z_])%s(?![0-9A-Za-z_])'
        same = re.compile(word % re.escape(stem))
        other = re.compile('|'.join([word % re.escape(name)] + ([word % (re.escape(folder) + r'[./\\\\]+' + re.escape(stem))] if folder else [])))
        mine = _family(rel)
        plain = re.fullmatch(r'[a-z]+', stem) is not None
        # ソースの外のデータの名前がふつうの 1 語（memo など）なら、拡張子かフォルダまで書いてあるか、文字列として書いてあるものだけを数える
        data = plain and mine < 0 and self.scope.outside(rel)
        if data:
            other = re.compile(other.pattern + r'|["\'`]%s["\'`]' % re.escape(stem))
        return [p for p in self.prints if p != rel and (is_program(p) or not self.scope.outside(p)) and stem in self._text(p)
                and (other if data or plain and mine >= 0 and _family(p) not in (-1, mine) else same).search(self._text(p))]

    def tests_for(self, rel: str) -> Optional[Set[str]]:
        """このファイルが変わったときに流し直すテストファイル。全部なら None"""
        if rel not in self._cache:
            self._cache[rel] = self._tests_for(rel)
        return self._cache[rel]

    def _tests_for(self, rel: str) -> Optional[Set[str]]:
        if not self.is_test_file(rel) and self.declared(rel) is None:
            return None
        found: Set[str] = set()
        named: Set[str] = set()   # 名前の検索で見つけたテスト
        seen, queue = {rel}, [rel]
        while queue:
            node = queue.pop()
            is_test = self.is_test_file(node)
            if is_test:
                found |= {node} & set(self.prints)
            else:
                found |= self.declared(node) or set()
                if node.rsplit('/', 1)[-1] in ('conftest.py', '__init__.py'):   # 名前で参照されずに、同じフォルダの全部に効く
                    folder = node.rsplit('/', 1)[0] + '/' if '/' in node else ''
                    found |= {f for f in self.test_files if f.startswith(folder)}
            for user in self._referrers(node):
                if user in seen:
                    continue
                if not self.is_test_file(user) and self.declared(user) is None:
                    if is_test and not self.scope.in_tests(user):
                        continue      # 製品のコードに、テストの名前がたまたま出てくるだけ
                    kind = 'E2E の共通コード' if self.scope.in_tests(user) else '製品のコード'
                    self.notes.append(f"{node} の名前が、宣言の無い{kind} {user} に出てくるので、全部のテストを流し直す扱いにした")
                    return None
                if self.is_test_file(user):
                    named.add(user)
                seen.add(user)
                queue.append(user)
        if not self.is_test_file(rel):
            missing = sorted(named - (self.declared(rel) or set()))
            if missing:
                self.notes.append(f"{rel} を使うテストの宣言が足りない: {', '.join(missing)}"
                                  f"（流し直しに加えた。{INPUTS.as_posix()} の tests に足す）")
        return found

    def causes(self, test_file: str, changed: List[str]) -> List[str]:
        """changed のうち、このテストファイルの流し直しの原因になるもの"""
        out = []
        for p in changed:
            tests = self.tests_for(p)
            if tests is None or test_file in tests:
                out.append(p)
        return out


# ---- 子のプロセス ----

GROUP_WAIT = 60   # 止めたあと、子のプロセスの組が終わるのを待つ秒数の上限


def run_child(command, cwd: str, env: Optional[Dict[str, str]] = None, shell: bool = False,
              tick: Optional[Callable[[], None]] = None) -> Tuple[int, Optional[int]]:
    """(終了コード, 止められたときの信号)。INT・TERM・HUP を受けたら子のプロセスの組に伝え、後片付けが済むのを待つ。
    2 回目を受けたら強制的に止める。OSError はそのまま投げる"""
    got: List[int] = []
    posix = os.name == 'posix'
    holder: List[subprocess.Popen] = []

    def send(sig: int) -> None:
        if not holder:
            return
        try:
            if posix:
                os.killpg(holder[0].pid, sig)
            elif sig != signal.SIGINT:   # Windows の Ctrl-C は子にも届く
                holder[0].terminate()
        except (ProcessLookupError, PermissionError, OSError):
            pass

    def on_signal(sig, _frame) -> None:
        got.append(sig)
        if len(got) == 1:
            print("\n止める指示を受けたので、テストの後片付けを待っています（もう一度送ると強制的に止めます）", flush=True)
            send(sig)
        else:
            send(signal.SIGKILL if posix else signal.SIGTERM)

    signals = [signal.SIGINT, signal.SIGTERM]
    if posix and signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:   # 端末が閉じたとき（nohup で動かしているときは受けない）
        signals.append(signal.SIGHUP)
    old = {s: signal.signal(s, on_signal) for s in signals}
    try:
        sys.stdout.flush()
        holder.append(subprocess.Popen(command, cwd=cwd, env=env, shell=shell, start_new_session=posix))
        if len(got) == 1:   # 起動の途中で受けた分
            send(got[0])
        while True:
            try:
                code = holder[0].wait(timeout=0.3)
                break
            except subprocess.TimeoutExpired:
                if tick:
                    tick()
        # シェルだけが先に終わることがあるので、組の全部が終わるのを待つ
        limit = time.time() + GROUP_WAIT
        while got and posix and time.time() < limit:
            try:
                os.killpg(holder[0].pid, 0)
            except OSError:
                break
            time.sleep(0.1)
        return code, (got[0] if got else None)
    finally:
        for s, h in old.items():
            signal.signal(s, h)


def clock(seconds_from_now: float) -> str:
    t = time.localtime(time.time() + seconds_from_now)
    return ('' if t.tm_yday == time.localtime().tm_yday else f'{t.tm_mon}/{t.tm_mday} ') + time.strftime('%H:%M', t)


def duration(seconds: float) -> str:
    m = int(seconds // 60)
    if m >= 60:
        return f"{m // 60} 時間 {m % 60} 分"
    return f"{m} 分 {int(seconds % 60)} 秒" if m else f"{seconds:.0f} 秒"


def result_files(results: Path) -> List[Path]:
    return [Path(p) for p in sorted(glob.glob(str(results / '*.xml')))]
