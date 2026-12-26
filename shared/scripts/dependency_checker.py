#!/usr/bin/env python3
"""
Dependency Checker Script

目的:
  詳細設計書の第 7 章「依存の規則」を書き写した scripts/isdd/dependencies.json に従って、
  ソースコードの import（依存の向き）が設計どおりかを確かめる。
  対応表（trace_map_checker.py）は「設計要素がコードにあるか」を見るが、設計の構造（層の越境、
  連携ライブラリを通さない外部呼び出し、ラッパーへの業務ロジックの混入）は見ない。その穴を埋める。

使用方法:
  python3 dependency_checker.py <dependencies.json> <source_dir> [<source_dir> ...]

規則ファイル（dependencies.json）の形:
  {
    "rules": [
      {"from": "src", "deny": ["external/crm/src", "requests"], "reason": "外部 API は連携ライブラリを通して呼ぶ"},
      {"from": "external/crm/src", "deny": ["src"], "reason": "連携ライブラリに業務ロジックを入れない"},
      {"from": "src/ui", "allow": ["src/service"], "reason": "画面層は業務層だけに依存する"}
    ]
  }
  - from:  規則を当てるディレクトリ（プロジェクトルートからの相対パス）。配下のファイルすべてに当てる
  - deny:  依存してはいけない先。プロジェクト内のディレクトリかファイル（/ を含む）、または外部の名前
           （モジュール・パッケージ・名前空間: python の requests、npm の axios、Go の github.com/...、
           C# の System.Net.Http など。先頭の一致で判定する。型の名前: HttpClient、URLSession、Faraday など。
           import に出てこない使い方を、コードの中の名前の出現で拾う）
  - allow: 依存してよいプロジェクト内のディレクトリ。これを書くと、from 自身と allow 以外のプロジェクト内への
           依存はすべて違反になる。空（[]）なら、from 自身のほかのプロジェクト内には依存できない。
           キーが無ければ確かめない。外部モジュールは allow の対象外（deny でだけ制限する）
  - reason: 違反の表示に添える理由（省略可）
  規則が空（"rules": []）なら何も確かめず、合格として終わる。

判定:
  違反があれば終了コード 1。規則が無い、または違反が無ければ 0。
  依存の読み方（言語ごとに 1 つ）:
    Python（ast）、TypeScript / JavaScript、Go … import をファイルパスに解決する。
    C#、Java、Kotlin、Scala、PHP … import（using / import / use）と、コードの中の「名前空間.」の出現を、
        プロジェクトのファイルが宣言している名前空間・パッケージの索引で引く。
    Swift、Ruby … プロジェクトのファイルが定義している型の名前の索引を作り、ほかのファイルでの型名の出現で引く
        （同じモジュールの中や自動読み込みでは import が書かれないため）。import / require も読む。
    Rust、Dart、C / C++ … use / import / #include をファイルパスに解決する。
        C / C++ は、include を書かずに呼んだ、ほかのファイルの関数（static を除く）も、名前の出現で引く。
    索引に無い名前は外部とみなす。外部は deny の名前との照合だけで確かめる。
    Python・TypeScript / JavaScript・Go 以外では、deny の名前がコードの中に単語として出てきても違反にする
    （暗黙の using、標準ライブラリに入っている型、自動で読み込まれるライブラリを拾うため）。
  判定できない依存（警告。終了コードは変えない）:
    依存先の名前空間や型名を、規則で扱いの違う複数のディレクトリが持っているとき。層ごとに名前空間・型名を分ける。
    依存先が、依存してはいけない先のファイルを再公開しているまとめのファイルのとき（Dart の export、TypeScript の export … from、
    Python の __init__.py の import）。そこから何を使っているかは読まない。
  読めない言語:
    規則の対象のディレクトリにあるのに読めない言語のファイルは、件数とファイル名を警告で出す（終了コードは変えない）。
  読み取れない書き方（近似）:
    extension のメンバーだけを使う書き方（Swift）、文字列から型を引く書き方（Ruby の const_get）、
    同じ名前のメソッドがプロジェクトにあるグローバル関数の呼び出し（Swift、Ruby。グローバル関数の呼び出しは、名前の出現で引く）。
    Rust の mod の入れ子、マクロが作る import、1 つのファイルに複数の名前空間を書いた C# の 2 つ目以降。
    C# の using を書かずに届く型（同じ名前空間、外側の名前空間、global using、*.csproj の Using）は、型名の出現で引く。
"""

import ast
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import source_scanner  # noqa: E402

PY_EXTS = ('.py',)
TS_EXTS = ('.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.mts', '.cts', '.vue', '.svelte')
TS_INDEX_CANDIDATES = ['.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '/index.ts', '/index.tsx', '/index.js', '/index.jsx']
TS_IMPORT_PATTERN = re.compile(
    r"""(?<![\w$.])(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]"""
    r"""|require\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|import\(\s*['"]([^'"]+)['"]\s*\)""",
    re.MULTILINE,
)
JAVA_IMPORT_PATTERN = re.compile(r'^\s*import\s+(?:static\s+)?([\w.]+)(?:\.\*)?\s*;', re.MULTILINE)
GO_IMPORT_BLOCK = re.compile(r'^import\s*\((.*?)\)', re.MULTILINE | re.DOTALL)
GO_IMPORT_SINGLE = re.compile(r'^import\s+(?:[\w.]+\s+)?"([^"]+)"', re.MULTILINE)
GO_IMPORT_IN_BLOCK = re.compile(r'(?:^|\s)(?:[\w.]+\s+)?"([^"]+)"')

class Dependency:
    """1 つの依存。プロジェクト内に解決できたときは targets に相対パスが入る（名前空間や型名は複数のファイルを指すことがある）"""

    def __init__(self, raw: str, lineno: int, project_path: Optional[str] = None, targets: Optional[List[str]] = None):
        self.raw = raw
        self.lineno = lineno
        self.targets: List[str] = sorted(set(targets)) if targets else ([project_path] if project_path else [])

    @property
    def is_project(self) -> bool:
        return bool(self.targets)

    @property
    def project_path(self) -> Optional[str]:
        return self.targets[0] if self.targets else None


def _is_test_file(path: Path) -> bool:
    return source_scanner.is_test_file(path)


def _norm(p: str) -> str:
    return p.strip().strip('/').replace('\\', '/')


def _under(path: str, prefix: str) -> bool:
    """path が prefix（ディレクトリまたはファイル）と同じか、その配下か"""
    path, prefix = _norm(path), _norm(prefix)
    return path == prefix or path.startswith(prefix + '/')


def _strip_jsonc(text: str) -> str:
    """JSON のコメント（// と /* */）と末尾のコンマを外す。文字列の中は触らない"""
    out: List[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith('//', i):
            while i < n and text[i] != '\n':
                i += 1
        elif text.startswith('/*', i):
            end = text.find('*/', i + 2)
            i = n if end < 0 else end + 2
        else:
            out.append(ch)
            i += 1
    return re.sub(r',(\s*[}\]])', r'\1', ''.join(out))


class Resolver:
    """import をプロジェクト内のファイルパスに解決する"""

    def __init__(self, root: Path, source_dirs: List[Path]):
        self.root = root
        self.roots: List[Path] = []
        for d in source_dirs:
            d = (root / d).resolve() if not d.is_absolute() else d
            if d.is_file():
                d = d.parent
            if d.exists() and d not in self.roots:
                self.roots.append(d)
                # src/ 直下をパッケージの根として import するプロジェクトのために、親も候補に入れる
                if d.parent not in self.roots and d.parent != root:
                    self.roots.append(d.parent)
        if root not in self.roots:
            self.roots.append(root)
        self.go_module = self._read_go_module()
        self.dart_package, self.dart_root = self._read_dart_package()
        self.ts_bases: List[Path] = []   # tsconfig の baseUrl（ここからの書き方は、外部のパッケージより先に解決される）
        self.ts_paths = self._read_ts_paths()

    def _read_go_module(self) -> Optional[str]:
        gomod = self.root / 'go.mod'
        if not gomod.exists():
            return None
        m = re.search(r'^module\s+(\S+)', gomod.read_text(encoding='utf-8', errors='replace'), re.MULTILINE)
        return m.group(1) if m else None

    def _read_dart_package(self) -> Tuple[Optional[str], Path]:
        for base in [self.root] + [r for r in self.roots if r != self.root] + [r.parent for r in self.roots]:
            spec = base / 'pubspec.yaml'
            if spec.is_file():
                m = re.search(r'^name:\s*[\'"]?([\w-]+)', spec.read_text(encoding='utf-8', errors='replace'), re.MULTILINE)
                if m:
                    return m.group(1), base
        return None, self.root

    def _rel(self, path: Path) -> Optional[str]:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return None

    def _find(self, dotted: str, exts: Tuple[str, ...]) -> Optional[str]:
        """a.b.c を各ルートから a/b/c.<ext> または a/b/c/ として探す"""
        parts = dotted.split('.')
        for base in self.roots:
            cand_dir = base.joinpath(*parts)
            if cand_dir.is_dir():
                return self._rel(cand_dir)
            for ext in exts:
                cand = base.joinpath(*parts[:-1], parts[-1] + ext)
                if cand.is_file():
                    return self._rel(cand)
        return None

    def python(self, file: Path, node: ast.AST) -> List[Tuple[str, Optional[str]]]:
        out: List[Tuple[str, Optional[str]]] = []
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append((alias.name, self._find(alias.name, PY_EXTS)))
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                base = file.parent
                for _ in range(node.level - 1):
                    base = base.parent
                mod = node.module or ''
                target = base.joinpath(*mod.split('.')) if mod else base
                resolved = None
                if target.is_dir():
                    resolved = self._rel(target)
                elif target.with_suffix('.py').is_file():
                    resolved = self._rel(target.with_suffix('.py'))
                raw = '.' * node.level + mod
                if not mod:
                    # from . import x、from .. import x の x が、モジュールかパッケージのこともある
                    for alias in node.names:
                        sub = target / (alias.name + '.py')
                        if sub.is_file():
                            out.append((raw + alias.name, self._rel(sub)))
                        elif (target / alias.name).is_dir():
                            out.append((raw + alias.name, self._rel(target / alias.name)))
                    if out:
                        return out
                out.append((raw, resolved))
            else:
                mod = node.module or ''
                resolved = self._find(mod, PY_EXTS) if mod else None
                if resolved is not None and (self.root / resolved).is_dir():
                    # from pkg import mod の mod がモジュールのこともある
                    for alias in node.names:
                        sub = self._find(mod + '.' + alias.name, PY_EXTS)
                        out.append((mod + '.' + alias.name, sub or resolved))
                else:
                    out.append((mod, resolved))
        return out

    def _read_ts_paths(self) -> List[Tuple[str, str, Path]]:
        """tsconfig.json / jsconfig.json の paths（別名）を、(別名の先頭, 別名の末尾, 置き換え先) の並びで返す"""
        out: List[Tuple[str, str, Path]] = []
        for name in ('tsconfig.json', 'jsconfig.json'):
            conf = self.root / name
            if not conf.is_file():
                continue
            try:
                data = json.loads(_strip_jsonc(conf.read_text(encoding='utf-8', errors='replace')))
            except ValueError:
                continue
            options = data.get('compilerOptions', {}) if isinstance(data, dict) else {}
            base = (self.root / str(options.get('baseUrl', '.'))).resolve()
            if options.get('baseUrl') and base not in self.ts_bases:
                self.ts_bases.append(base)
            paths = options.get('paths', {})
            for alias, targets in (paths.items() if isinstance(paths, dict) else []):
                head, star, tail = alias.partition('*')
                for target in (targets if isinstance(targets, list) else []):
                    out.append((head, tail if star else None, base / str(target)))
        return out

    def _ts_file(self, target: Path) -> Optional[str]:
        if target.is_file():
            return self._rel(target)
        # ESM の書き方（./sync.js と書いて sync.ts を指す）
        for js, alts in (('.js', ('.ts', '.tsx')), ('.jsx', ('.tsx',)), ('.mjs', ('.mts',)), ('.cjs', ('.cts',))):
            if target.name.endswith(js):
                for alt in alts:
                    cand = target.with_name(target.name[:-len(js)] + alt)
                    if cand.is_file():
                        return self._rel(cand)
        for suffix in TS_INDEX_CANDIDATES:
            cand = Path(str(target) + suffix)
            if cand.is_file():
                return self._rel(cand)
        if target.is_dir():
            return self._rel(target)
        return None

    def ts(self, file: Path, spec: str) -> Optional[str]:
        if not spec.startswith('.'):
            for head, tail, target in self.ts_paths:
                if tail is None:
                    if spec == head:
                        return self._ts_file(target)
                elif spec.startswith(head) and spec.endswith(tail) and len(spec) >= len(head) + len(tail):
                    middle = spec[len(head):len(spec) - len(tail)] if tail else spec[len(head):]
                    found = self._ts_file(Path(str(target).replace('*', middle)))
                    if found:
                        return found
            for base in self.ts_bases:
                found = self._ts_file(base / spec)
                if found:
                    return found
            return None
        return self._ts_file((file.parent / spec).resolve())

    def java(self, dotted: str) -> Optional[str]:
        return self._find(dotted, ('.java', '.kt'))

    def go(self, spec: str) -> Optional[str]:
        if self.go_module and (spec == self.go_module or spec.startswith(self.go_module + '/')):
            rel = spec[len(self.go_module):].strip('/')
            target = self.root / rel if rel else self.root
            if target.is_dir():
                return self._rel(target)
        return None


# import を名前空間・パッケージの索引で引く言語（区切りの文字）
NAMESPACE_LANGS = {'csharp': '.', 'java': '.', 'kotlin': '.', 'scala': '.', 'php': '\\'}
# 型の名前の出現で引く言語
TYPE_NAME_LANGS = {'swift', 'ruby'}
# ほかのファイルが定義するグローバル関数の呼び出しを、名前の出現で引く言語（C は、include を書かずに extern で宣言して呼べる）
FUNCTION_NAME_LANGS = {'swift', 'ruby', 'c'}
# deny の名前を、コードの中の出現でも探す言語
NAME_OCCURRENCE_LANGS = {'csharp', 'java', 'kotlin', 'scala', 'php', 'swift', 'ruby', 'rust', 'dart', 'c'}
IMPORT_PATTERNS = {
    'csharp': re.compile(r'^[ \t]*(?:global[ \t]+)?using[ \t]+(?:static[ \t]+)?(?:\w+[ \t]*=[ \t]*)?([\w.]+)[ \t]*;', re.MULTILINE),
    'java': re.compile(r'^[ \t]*import[ \t]+(?:static[ \t]+)?([\w.]+)', re.MULTILINE),
    'kotlin': re.compile(r'^[ \t]*import[ \t]+([\w.]+)', re.MULTILINE),
    'scala': re.compile(r'^[ \t]*import[ \t]+([\w.]+)', re.MULTILINE),
    'php': re.compile(r'^[ \t]*use[ \t]+(?:function[ \t]+|const[ \t]+)?\\?([\w\\]+)', re.MULTILINE),
    'swift': re.compile(r'^[ \t]*(?:@\w+[ \t]+)?import[ \t]+(?:(?:class|struct|enum|protocol|func|var|let|typealias)[ \t]+)?([\w.]+)', re.MULTILINE),
    'rust': re.compile(r'^[ \t]*(?:pub(?:\([^)]*\))?[ \t]+)?use[ \t]+([^;]+);', re.MULTILINE),
}
SWIFT_TYPEALIAS = re.compile(r'^[ \t]*(?:(?:public|internal|private|fileprivate|open)[ \t]+)?typealias[ \t]+(\w+)', re.MULTILINE)
GLOBAL_USING = re.compile(r'^[ \t]*global[ \t]+using[ \t]+([\w.]+)[ \t]*;', re.MULTILINE)
PROJECT_USING = re.compile(r'<Using\s+Include\s*=\s*"([\w.]+)"')
# 文字列の中に相手を書く import（コメントを除いた本文で行の位置を確かめ、元の本文から相手を読む）
QUOTED_IMPORT_PATTERNS = {
    'dart': re.compile(r'^[ \t]*(?:import|export|part)[ \t]+[\'"]([^\'"]+)[\'"]'),
    'c': re.compile(r'^[ \t]*#[ \t]*include[ \t]*[<"]([^>"]+)[>"]'),
    'ruby': re.compile(r'^[ \t]*(require_relative|require|load)[ \t]*\(?[ \t]*[\'"]([^\'"]+)[\'"]'),
    'php': re.compile(r'^[ \t]*(?:require|include)(?:_once)?[ \t]*\(?[ \t]*(?:(?:__DIR__|dirname\(__FILE__\))[ \t]*\.[ \t]*)?[\'"]([^\'"]+)[\'"]'),
}


class NameIndex:
    """プロジェクトのファイルが宣言している名前空間・パッケージと、定義している型の名前の索引"""

    def __init__(self) -> None:
        self.namespaces: Dict[str, Set[str]] = {}          # 名前空間 → 宣言しているファイル
        self.types: Dict[str, Set[str]] = {}               # 型の名前 → 定義しているファイル
        self.types_in_ns: Dict[Tuple[str, str], Set[str]] = {}
        self.scans: Dict[str, 'source_scanner.Scan'] = {}
        self.functions: Dict[str, Set[str]] = {}           # 型に属さない関数（グローバル関数）の名前 → 定義しているファイル
        self.functions_in_ns: Dict[Tuple[str, str], Set[str]] = {}
        self.top_types_in_ns: Dict[Tuple[str, str], Set[str]] = {}   # 型の内側に定義された型を除く（外側の名前を付けないと届かない）
        self.method_names: Set[str] = set()                # 型の中のメソッドの名前（グローバル関数と同じ名前なら、呼び出しを見分けられない）
        self.global_ns: Set[str] = set()                   # C# の global using と、プロジェクトの設定の Using で、どのファイルにも届く名前空間

    def add(self, rel: str, scan: 'source_scanner.Scan') -> None:
        self.scans[rel] = scan
        if scan.namespace:
            self.namespaces.setdefault(scan.namespace, set()).add(rel)
        for d in scan.defs:
            if d.kind == 'function' and d.public:
                self.functions.setdefault(d.name, set()).add(rel)
                self.functions_in_ns.setdefault((scan.namespace, d.name), set()).add(rel)
            elif d.kind == 'method':
                self.method_names.add(d.name)
            if d.kind == 'class':
                self.types.setdefault(d.name, set()).add(rel)
                self.types_in_ns.setdefault((scan.namespace, d.name), set()).add(rel)
                if d.name not in scan.nested:
                    self.top_types_in_ns.setdefault((scan.namespace, d.name), set()).add(rel)

    def resolve_qualified(self, name: str, sep: str) -> List[str]:
        """a.b.C を、宣言されている名前空間のうち最も長い先頭一致で引く。続く語がその名前空間の型なら、その型のファイルだけを返す"""
        parts = [p for p in name.split(sep) if p]
        for cut in range(len(parts), 0, -1):
            ns = sep.join(parts[:cut])
            if ns in self.namespaces:
                if cut < len(parts) and (ns, parts[cut]) in self.types_in_ns:
                    return sorted(self.types_in_ns[(ns, parts[cut])])
                return sorted(self.namespaces[ns])
        return []


def build_index(root: Path, source_dirs: List[Path]) -> NameIndex:
    index = NameIndex()
    for path, rel in _walk(root, source_dirs):
        if source_scanner.lang_of(path.suffix) is None and not source_scanner.tree_sitter_registered(path.suffix):
            continue
        try:
            content = path.read_text(encoding='utf-8')
        except (UnicodeDecodeError, OSError):
            continue
        scan = source_scanner.scan(content, path.suffix)
        if scan is not None:
            index.add(rel, scan)
            if source_scanner.lang_of(path.suffix) == 'swift':
                for alias in SWIFT_TYPEALIAS.findall(scan.code):   # typealias も型の名前として引く
                    index.types.setdefault(alias, set()).add(rel)
            if source_scanner.lang_of(path.suffix) == 'csharp':
                index.global_ns.update(GLOBAL_USING.findall(scan.code))
    # プロジェクトの設定（*.csproj の <Using Include="名前空間" />）で、どのファイルにも届く名前空間
    if any(source_scanner.lang_of(Path(f).suffix) == 'csharp' for f in index.scans):
        for proj in sorted(root.rglob('*.csproj')):
            if source_scanner.in_skipped_dir(proj):
                continue
            try:
                index.global_ns.update(PROJECT_USING.findall(proj.read_text(encoding='utf-8')))
            except (UnicodeDecodeError, OSError):
                continue
    return index


def _walk(root: Path, source_dirs: List[Path]):
    seen: Set[Path] = set()
    for src in source_dirs:
        base = (root / src).resolve() if not src.is_absolute() else src
        if not base.exists():
            continue
        for path in ([base] if base.is_file() else sorted(base.rglob('*'))):
            if path.is_dir() or path in seen or source_scanner.in_skipped_dir(path) or _is_test_file(path):
                continue
            seen.add(path)
            try:
                yield path, path.resolve().relative_to(root).as_posix()
            except ValueError:
                continue


def _lineno(text: str, pos: int) -> int:
    return text.count('\n', 0, pos) + 1


def _resolve_file(root: Path, resolver: 'Resolver', file: Path, spec: str, exts: Tuple[str, ...]) -> Optional[str]:
    """相対パスの import（Dart、C / C++、Ruby）を、ファイルの場所とソースの根から探す"""
    for base in [file.parent] + resolver.roots:
        for ext in ('',) + exts:
            cand = (base / (spec + ext))
            if cand.is_file():
                return resolver._rel(cand)
    return None


def _expand_rust_use(spec: str) -> List[str]:
    """use a::{b::C, d::{e, f}} as x を、a::b::C、a::d::e、a::d::f に展開する"""
    spec = ''.join(re.sub(r'\s+as\s+\w+', '', spec).split())
    m = re.search(r'\{', spec)
    if not m:
        return [spec]
    depth, end = 0, len(spec)
    for i in range(m.start(), len(spec)):
        depth += spec[i] == '{'
        depth -= spec[i] == '}'
        if depth == 0:
            end = i
            break
    prefix, inner = spec[:m.start()], spec[m.start() + 1:end]
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(inner):
        depth += ch == '{'
        depth -= ch == '}'
        if ch == ',' and depth == 0:
            parts.append(inner[start:i])
            start = i + 1
    parts.append(inner[start:])
    out: List[str] = []
    for part in parts:
        if part:
            out.extend(_expand_rust_use(prefix + ('' if part == 'self' else part)))
    return out


def _resolve_rust(resolver: 'Resolver', file: Path, spec: str) -> Optional[str]:
    parts = [p for p in spec.split('::') if p]
    if not parts or parts[0] not in ('crate', 'super', 'self'):
        return None
    if parts[0] == 'crate':
        crate = next((d for d in [file.parent] + list(file.parents) if (d / 'Cargo.toml').is_file()), None)
        base = (crate / 'src') if crate is not None else file.parent
    else:
        # self はこのモジュール、super は 1 つ外のモジュール（super を重ねるたびに 1 つ外へ）
        base = file.parent
        supers = 0
        while supers < len(parts) and parts[supers] == 'super':
            supers += 1
        if supers:
            for _ in range(supers - (0 if file.name in ('mod.rs', 'lib.rs', 'main.rs') else 1)):
                base = base.parent
            parts = parts[supers - 1:]
    rest = parts[1:]
    for cut in range(len(rest), 0, -1):
        for cand in (base.joinpath(*rest[:cut]).with_suffix('.rs'), base.joinpath(*rest[:cut], 'mod.rs')):
            if cand.is_file():
                return resolver._rel(cand)
    return None


def extract_named(file: Path, rel: str, content: str, resolver: 'Resolver', index: NameIndex) -> Optional[List[Dependency]]:
    """名前の索引で依存を引く言語（C#、Kotlin、Scala、PHP、Swift、Ruby、Rust、Dart、C / C++）の依存を返す。対象の言語でなければ None"""
    lang = source_scanner.lang_of(file.suffix)
    if lang is None and source_scanner.tree_sitter_registered(file.suffix):
        return _extract_tree_sitter(file, rel, content, index)
    if lang in (None, 'python', 'ts', 'go'):
        return None
    scan = index.scans.get(rel) or source_scanner.scan(content, file.suffix)
    code = scan.code
    deps: List[Dependency] = []
    sep = NAMESPACE_LANGS.get(lang, '.')
    import_spans: List[Tuple[int, int]] = []
    if lang in IMPORT_PATTERNS:
        for m in IMPORT_PATTERNS[lang].finditer(code):
            raw = m.group(1)
            import_spans.append(m.span())
            if lang in NAMESPACE_LANGS:
                targets = index.resolve_qualified(raw, sep)
            elif lang == 'rust':
                # 波かっこで並べた相手は、1 つずつ別の依存にする（層の違う相手が混ざるため）
                for path in _expand_rust_use(raw):
                    found = _resolve_rust(resolver, file, path)
                    deps.append(Dependency(path, _lineno(code, m.start()), targets=[found] if found and found != rel else []))
                continue
            else:   # swift: モジュール名と同じ名前のディレクトリがソースの根にあれば、プロジェクト内
                found = next((resolver._rel(b / raw) for b in resolver.roots + [resolver.root / 'Sources'] if (b / raw).is_dir()), None)
                targets = [found] if found else []
            deps.append(Dependency(raw, _lineno(code, m.start()), targets=[t for t in targets if t != rel]))
    if lang in QUOTED_IMPORT_PATTERNS:
        raw_lines = content.split('\n')
        for n, line in enumerate(code.split('\n')):
            if n >= len(raw_lines) or not line.strip():
                continue
            m = QUOTED_IMPORT_PATTERNS[lang].match(raw_lines[n])
            if not m or not line.lstrip().startswith(raw_lines[n].lstrip()[:3]):
                continue
            spec = m.group(m.lastindex)
            if lang == 'dart':
                own = resolver.dart_package
                if own and spec.startswith(f'package:{own}/'):   # 自分のパッケージを package: で指す import は lib/ の下
                    cand = resolver.dart_root / 'lib' / spec[len(f'package:{own}/'):]
                    found = resolver._rel(cand) if cand.is_file() else None
                else:
                    found = None if spec.startswith(('dart:', 'package:')) else _resolve_file(resolver.root, resolver, file, spec, ())
            elif lang == 'php':
                found = _resolve_file(resolver.root, resolver, file, spec.lstrip('/'), ())
            elif lang == 'c':
                found = _resolve_file(resolver.root, resolver, file, spec, ())
            else:
                found = _resolve_file(resolver.root, resolver, file, spec, ('.rb',))
            deps.append(Dependency(spec, n + 1, found if found != rel else None))
    if lang in NAMESPACE_LANGS:
        # import を書かずに「名前空間.型名」と書く使い方
        own = scan.namespace
        for ns in index.namespaces:
            if ns == own or sep not in ns and lang != 'php' and len(ns) < 4:
                continue
            for m in re.finditer((r'(?:(?<![\w\\])|(?<=(?<!\w)\\))' if lang == 'php' else r'(?<![\w.\\])') + re.escape(ns) + re.escape(sep) + r'(\w+)', code):
                if any(a <= m.start() < b for a, b in import_spans) or re.match(r'[ \t]*(?:namespace|package)\b', code[code.rfind('\n', 0, m.start()) + 1:m.start()]):
                    continue
                targets = index.resolve_qualified(m.group(0), sep)
                deps.append(Dependency(m.group(0), _lineno(code, m.start()), targets=[t for t in targets if t != rel]))
                break
        if lang == 'scala' and own:
            parts = own.split(sep)
            for i in range(1, len(parts)):
                outer = sep.join(parts[:i]) + sep
                for ns in index.namespaces:
                    if ns == own or not ns.startswith(outer):
                        continue
                    m = re.search(r'(?<![\w.])' + re.escape(ns[len(outer):]) + r'\.(\w+)', code)
                    if m and not any(a <= m.start() < b for a, b in import_spans):
                        targets = index.resolve_qualified(outer + m.group(0), sep)
                        deps.append(Dependency(outer + m.group(0), _lineno(code, m.start()), targets=[t for t in targets if t != rel]))
        # import を書かずに届く型（同じ名前空間。C# は、外側の名前空間、名前空間の無い型、global using とプロジェクトの設定の Using も）の、型名の出現
        reach = {own}
        if lang == 'csharp':
            parts = own.split(sep) if own else []
            reach.update(sep.join(parts[:i]) for i in range(1, len(parts)))
            reach.add('')
            reach.update(index.global_ns)
        mine = {d.name for d in scan.defs if d.kind == 'class'}
        covered = {t for d in deps for t in d.targets}
        for (ns, name), files in sorted(index.top_types_in_ns.items()):
            if ns not in reach or name in mine or rel in files or set(files) <= covered:
                continue
            if not all(source_scanner.lang_of(Path(f).suffix) == lang for f in files):
                continue
            m = re.search(r'(?<![\w.\\])' + re.escape(name) + r'(?!\w)', code)
            if m:
                deps.append(Dependency(name, _lineno(code, m.start()), targets=sorted(files)))
        # 同じ名前空間のグローバル関数（Kotlin のトップレベルの関数、PHP の関数）の呼び出し
        covered = {t for d in deps for t in d.targets}
        for (ns, name), files in sorted(index.functions_in_ns.items()):
            if ns != own or rel in files or name in index.method_names or len(name) < 4 or set(files) <= covered:
                continue
            if not all(source_scanner.lang_of(Path(f).suffix) == lang for f in files):
                continue
            m = re.search(r'(?<![\w.:$>\\])' + re.escape(name) + r'[ \t]*\(', code)
            if m and not re.search(r'\b(?:fun|function|def)[ \t]+$', code[max(0, m.start() - 12):m.start()]):
                deps.append(Dependency(name, _lineno(code, m.start()), targets=sorted(files)))
    if lang == 'rust':
        # use を書かずに crate::a::b と書く使い方
        for m in re.finditer(r'(?<![\w:])crate::[\w:]+', code):
            if any(a <= m.start() < b for a, b in import_spans):
                continue
            found = _resolve_rust(resolver, file, m.group(0))
            if found and found != rel:
                deps.append(Dependency(m.group(0), _lineno(code, m.start()), targets=[found]))
    if lang in TYPE_NAME_LANGS:
        mine = {d.name for d in scan.defs if d.kind == 'class'}
        for name, files in index.types.items():
            if name in mine or rel in files or not all(source_scanner.lang_of(Path(f).suffix) == lang for f in files):
                continue
            m = re.search(r'(?<![\w.])' + re.escape(name) + r'(?!\w)', code)
            if m:
                deps.append(Dependency(name, _lineno(code, m.start()), targets=sorted(files)))
    if lang in FUNCTION_NAME_LANGS:
        # 型を使わずに、ほかのファイルのグローバル関数だけを呼ぶ依存。同じ名前のメソッドがプロジェクトにあるときと、
        # 「.名前」の形（メソッドの呼び出し）は、どちらを呼んでいるか見分けられないので引かない
        covered = {t for d in deps for t in d.targets}
        covered_dirs = {str(Path(t).parent) for t in covered}
        call = r'(?![\w?!]|[ \t]*=(?!=)|:)' if lang == 'ruby' else r'[ \t]*\('
        for name, files in sorted(index.functions.items()):
            if rel in files or name in index.method_names or len(name) < 4 or set(files) <= covered:
                continue
            if lang == 'c' and any(str(Path(f).parent) in covered_dirs for f in files):
                continue   # 同じフォルダのヘッダを include している（include の依存として、もう数えてある）
            if not all(source_scanner.lang_of(Path(f).suffix) == lang for f in files):
                continue
            for m in re.finditer(r'(?<![\w.:@$])' + re.escape(name) + call, code):
                before = code[code.rfind('\n', 0, m.start()) + 1:m.start()]
                if re.search(r'\b(?:func|def)[ \t]+$', before):
                    continue
                if lang == 'c' and re.search(r'[\w*&>\]][ \t]*$', before) and not re.search(r'\b(?:return|else|case|do|throw|co_return|co_await|new|delete|sizeof)[ \t]*$', before):
                    continue   # 型のあとに名前が来る形は、宣言か定義
                deps.append(Dependency(name, _lineno(code, m.start()), targets=sorted(files)))
                break
    return deps


def _extract_tree_sitter(file: Path, rel: str, content: str, index: NameIndex) -> List[Dependency]:
    """tree-sitter で読む言語の依存。同じ拡張子のほかのファイルが定義する型・モジュールの名前が、コードに出てくれば依存とみなす"""
    scan = index.scans.get(rel) or source_scanner.scan(content, file.suffix)
    ext = file.suffix.lower()
    mine = {d.name for d in scan.defs if d.kind == 'class'}
    deps: List[Dependency] = []
    for name, files in index.types.items():
        if name in mine or rel in files or not all(Path(f).suffix.lower() == ext for f in files):
            continue
        m = re.search(r'(?<![\w.])' + re.escape(name) + r'(?!\w)', scan.code)
        if m:
            deps.append(Dependency(name, _lineno(scan.code, m.start()), targets=sorted(files)))
    return deps


def name_occurrences(content_code: str, entries: List[str]) -> List[Tuple[str, int]]:
    """deny の名前のうち、コードの中に単語として出てくるもの（名前, 行番号）"""
    found: List[Tuple[str, int]] = []
    for entry in entries:
        if '/' in entry or not re.fullmatch(r'[\w.:\\]+', entry):
            continue
        m = re.search(r'(?<![\w.:\\])' + re.escape(entry) + r'(?!\w)', content_code)
        if m:
            found.append((entry, _lineno(content_code, m.start())))
    return found


def extract_dependencies(file: Path, rel: str, content: str, resolver: Resolver) -> Optional[List[Dependency]]:
    """ファイルの import を返す。読めない言語なら None"""
    ext = file.suffix.lower()
    deps: List[Dependency] = []
    if ext in PY_EXTS:
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return deps
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for raw, resolved in resolver.python(file, node):
                    deps.append(Dependency(raw, getattr(node, 'lineno', 0), resolved))
            elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                # 文字列で書く import（importlib.import_module("a.b")、__import__("a.b")）
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')
                target = node.args[0].value
                if name in ('import_module', '__import__') and re.fullmatch(r'[A-Za-z_][\w.]*', target):
                    deps.append(Dependency(target, getattr(node, 'lineno', 0), resolver._find(target, PY_EXTS)))
        return deps
    if ext in TS_EXTS:
        if ext in source_scanner.SFC_EXTS:
            content, ext = source_scanner.sfc_script(content), '.ts'
        scan = source_scanner.scan(content, ext)
        code = scan.code if scan is not None else content
        for m in TS_IMPORT_PATTERN.finditer(content):
            spec = next((g for g in m.groups() if g), None)
            if not spec:
                continue
            if code[m.start():m.start() + 6] != content[m.start():m.start() + 6]:
                continue   # コメントか文字列の中
            lineno = content.count('\n', 0, m.start()) + 1
            deps.append(Dependency(spec, lineno, resolver.ts(file, spec)))
        return deps
    if ext == '.go':
        specs: List[Tuple[str, int]] = []
        for m in GO_IMPORT_SINGLE.finditer(content):
            specs.append((m.group(1), content.count('\n', 0, m.start()) + 1))
        for block in GO_IMPORT_BLOCK.finditer(content):
            base_line = content.count('\n', 0, block.start()) + 1
            for m in GO_IMPORT_IN_BLOCK.finditer(block.group(1)):
                specs.append((m.group(1), base_line + block.group(1).count('\n', 0, m.start())))
        for spec, lineno in specs:
            deps.append(Dependency(spec, lineno, resolver.go(spec)))
        return deps
    return None


def _module_matches(raw: str, entry: str) -> bool:
    """外部モジュール名の一致（requests / requests.adapters / @scope/pkg / github.com/x/y/z / reqwest::Client / App\\Http）"""
    raw, entry = raw.strip().lstrip(':\\'), entry.strip().lstrip(':\\')
    return raw == entry or any(raw.startswith(entry + sep) for sep in ('.', '/', '::', '\\'))


class Result:
    def __init__(self) -> None:
        self.violations: List[str] = []
        self.ambiguous: List[str] = []      # 判定できない依存（警告）
        self.unreadable: List[str] = []     # 規則の対象にある、読めない言語のファイル
        self.checked = 0


TS_REEXPORT = re.compile(r"""(?<![\w$.])export\s+(?:type\s+)?(?:\*(?:\s+as\s+\w+)?|\{[^}]*\})\s*from\s*['"]([^'"]+)['"]""")
DART_REEXPORT = re.compile(r"""^[ \t]*export[ \t]+['"]([^'"]+)['"]""", re.MULTILINE)


def _direct_reexports(root: Path, resolver: Resolver, rel: str) -> List[str]:
    """まとめのファイルが再公開しているプロジェクト内のファイル（Dart の export、TypeScript の export … from、Python の __init__.py の import）"""
    path = root / rel
    if path.is_dir():
        path = path / '__init__.py'
    if not path.is_file():
        return []
    try:
        content = path.read_text(encoding='utf-8')
    except (UnicodeDecodeError, OSError):
        return []
    ext = path.suffix.lower()
    found: List[Optional[str]] = []
    if ext in TS_EXTS:
        if ext in source_scanner.SFC_EXTS:
            content, ext = source_scanner.sfc_script(content), '.ts'
        scan = source_scanner.scan(content, ext)
        code = scan.code if scan is not None else content
        found = [resolver.ts(path, m.group(1)) for m in TS_REEXPORT.finditer(content) if code[m.start():m.start() + 6] == content[m.start():m.start() + 6]]
    elif ext == '.dart':
        scan = source_scanner.scan(content, ext)
        code = scan.code if scan is not None else content
        for m in DART_REEXPORT.finditer(content):
            if code[m.start():m.end()].strip().startswith('export'):
                spec = m.group(1)
                own = resolver.dart_package
                if own and spec.startswith(f'package:{own}/'):
                    cand = resolver.dart_root / 'lib' / spec[len(f'package:{own}/'):]
                    found.append(resolver._rel(cand) if cand.is_file() else None)
                elif not spec.startswith(('dart:', 'package:')):
                    found.append(_resolve_file(root, resolver, path, spec, ()))
    elif path.name == '__init__.py':
        found = [d.targets[0] for d in (extract_dependencies(path, resolver._rel(path) or rel, content, resolver) or []) if d.targets]
    return sorted({f for f in found if f})


def reexported_files(root: Path, resolver: Resolver, rel: str, cache: Dict[str, List[str]]) -> List[str]:
    """rel が直接・間接に再公開しているファイル（rel 自身を除く）"""
    seen: Set[str] = set()
    queue = [rel]
    while queue and len(seen) < 200:
        cur = queue.pop()
        if cur not in cache:
            cache[cur] = _direct_reexports(root, resolver, cur)
        for nxt in cache[cur]:
            if nxt != rel and nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return sorted(seen)


def check(root: Path, rules: List[dict], source_dirs: List[Path]) -> Result:
    """規則に照らして、違反・判定できない依存・読めない言語のファイルを返す"""
    resolver = Resolver(root, source_dirs)
    index = build_index(root, source_dirs)
    result = Result()
    reexport_cache: Dict[str, List[str]] = {}
    for path, rel in _walk(root, source_dirs):
        applicable = [r for r in rules if _under(rel, str(r.get('from', '')))]
        if not applicable:
            continue
        try:
            content = path.read_text(encoding='utf-8')
        except (UnicodeDecodeError, OSError):
            continue
        lang = source_scanner.lang_of(path.suffix)
        deps = extract_dependencies(path, rel, content, resolver)
        if deps is None:
            deps = extract_named(path, rel, content, resolver, index)
        if deps is None:
            if path.suffix.lower() in source_scanner.UNSCANNED_SOURCE_EXTS:
                result.unreadable.append(rel)
            continue
        result.checked += 1
        code = index.scans[rel].code if rel in index.scans else content
        for rule in applicable:
            src_dir = _norm(str(rule.get('from', '')))
            reason = rule.get('reason') or ''
            tag = f"（規則: {reason}）" if reason else ''
            denies = [str(d) for d in rule.get('deny', []) or []]
            # キーが無い（None）なら確かめない。空の配列は「from 自身だけに依存してよい」
            allows = None if rule.get('allow') is None else [str(a) for a in rule['allow']]
            reported: Set[str] = set()
            for dep in deps:
                shown = dep.raw if not dep.is_project or len(dep.targets) > 1 else dep.targets[0]
                # まとめのファイル（再公開）を経由して、依存してはいけない先に届くかもしれない依存。何を使ったかは読めないので警告にする
                for target in dep.targets:
                    if _under(target, src_dir) or any(_under(target, e) for e in denies):
                        continue
                    if allows is not None and not any(_under(target, a) for a in allows):
                        continue
                    via = reexported_files(root, resolver, target, reexport_cache)
                    bad = [v for v in via if any(_under(v, e) for e in denies)
                           or (allows is not None and not _under(v, src_dir) and not any(_under(v, a) for a in allows))]
                    if bad:
                        result.ambiguous.append(f"{rel}:{dep.lineno} → {target} は、{src_dir} から依存してはいけない先のファイルを再公開しています"
                                                f"（{', '.join(bad[:3])}）。そこから何を使っているかは判定できません。再公開された先のものを使っているなら、規則に沿って直してください{tag}")
                for entry in denies:
                    if dep.is_project:
                        under = [t for t in dep.targets if _under(t, entry)]
                        if under and len(under) < len(dep.targets):
                            result.ambiguous.append(f"{rel}:{dep.lineno} → {dep.raw} は、依存してはいけない先（{_norm(entry)}）とそれ以外の"
                                                    f"両方にあります（{', '.join(dep.targets)}）。名前空間か型名を層ごとに分けてください{tag}")
                            continue
                        hit = bool(under)
                    else:
                        hit = _module_matches(dep.raw, entry)
                    if hit:
                        reported.add(entry)
                        result.violations.append(f"{rel}:{dep.lineno} → {shown} は {src_dir} から依存してはいけない先です{tag}")
                        break
                if allows is not None and dep.is_project:
                    ok = [t for t in dep.targets if _under(t, src_dir) or any(_under(t, a) for a in allows)]
                    if len(ok) == len(dep.targets):
                        continue
                    allowed = ', '.join([src_dir] + [_norm(a) for a in allows])
                    if ok:
                        result.ambiguous.append(f"{rel}:{dep.lineno} → {dep.raw} は、依存してよい先（{allowed}）とそれ以外の"
                                                f"両方にあります（{', '.join(dep.targets)}）。名前空間か型名を層ごとに分けてください{tag}")
                    else:
                        result.violations.append(f"{rel}:{dep.lineno} → {shown} は {src_dir} から依存してよい先（{allowed}）にありません{tag}")
            if lang in NAME_OCCURRENCE_LANGS or source_scanner.tree_sitter_registered(path.suffix):
                # import に出てこない使い方（暗黙の using、標準ライブラリの型、自動で読み込まれるライブラリ）
                for entry, lineno in name_occurrences(code, [d for d in denies if d not in reported and not (root / d).exists()]):
                    result.violations.append(f"{rel}:{lineno} → {entry} は {src_dir} から依存してはいけない先です{tag}")
    return result


def _git_show(rev: str, path: str) -> Optional[str]:
    """git の版（rev が HEAD）か、コミットに入れる版（rev が空）の中身。無ければ None。

    path はカレントディレクトリからのパス（プロジェクトのルートがリポジトリのサブフォルダでも読めるように「./」を付ける）。
    """
    import subprocess
    spec = f'{rev}:{path}' if Path(path).is_absolute() else f'{rev}:./{path}'
    try:
        proc = subprocess.run(['git', 'show', spec], capture_output=True)
    except OSError:
        return None
    return proc.stdout.decode('utf-8', errors='replace') if proc.returncode == 0 else None


def _rules_of(text: Optional[str]):
    """規則のファイルの中身から、比べるための規則の一覧を取り出す（読めなければ本文そのもの）"""
    if text is None:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return text
    rules = data.get('rules') if isinstance(data, dict) else None
    return rules if isinstance(rules, list) else text


def _design_rule_rows(text: Optional[str]) -> List[List[str]]:
    """設計書 第 7 章の依存の規則の表（見出しに「依存元」がある表）の行"""
    rows: List[List[str]] = []
    in_table = False
    for line in (text or '').splitlines():
        stripped = line.strip()
        if not stripped.startswith('|'):
            in_table = False
            continue
        cells = [c.strip() for c in stripped.strip('|').split('|')]
        if not in_table:
            in_table = bool(cells) and '依存元' in cells[0]
            continue
        if all(set(c) <= set('-: ') for c in cells) or not any(cells):
            continue
        rows.append(cells)
    return rows


def rule_set(rev: str, path: str, design: bool) -> Set[str]:
    """その版の規則を、1 件ずつ比べられる文字列の集合にする（rev が空なら、コミットに入れる版）"""
    text = _git_show(rev, path)
    rules = _design_rule_rows(text) if design else _rules_of(text)
    if isinstance(rules, str):
        return {rules}
    return {json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rules}


def without_design_none(rules: Set[str], before: Set[str], design_rows: Set[str]) -> Set[str]:
    """設計書の表の「依存してよい先」が「無し」の規則に "allow": [] を足しただけの書き換えを、足す前の形に戻した集合。

    書き写しの漏れを設計書に合わせて補う変更で、規則は厳しくなるだけなので、書き換えとして止めない。
    before にもとの規則が無いときと、設計書に「無し」と書いていないときは、そのまま返す（書き換えとして止まる）。
    """
    none_from = set()
    for row in design_rows:
        cells = json.loads(row)
        if len(cells) > 1 and cells[1].strip('` ') in ('無し', 'なし'):
            none_from.add(_norm(cells[0].strip('` ')))
    result = set()
    for row in rules:
        try:
            data = json.loads(row)
        except ValueError:
            data = None
        if row not in before and isinstance(data, dict) and data.get('allow') == [] and _norm(str(data.get('from', ''))) in none_from:
            plain = json.dumps({k: v for k, v in data.items() if k != 'allow'}, ensure_ascii=False, sort_keys=True)
            row = plain if plain in before else row
        result.add(row)
    return result


def _rule_from(row: str) -> str:
    """規則 1 件の、規則を当てる場所（依存元）"""
    try:
        data = json.loads(row)
    except ValueError:
        return row
    if isinstance(data, dict):
        return str(data.get('from'))
    return str(data[0]) if isinstance(data, list) and data else row


def _git_line(*args: str) -> str:
    import subprocess
    try:
        proc = subprocess.run(['git', *args], capture_output=True)
    except OSError:
        return ''
    return proc.stdout.decode('utf-8', errors='replace').strip().split('\n')[0] if proc.returncode == 0 else ''


def _git_file(name: str) -> str:
    path = _git_line('rev-parse', '--git-path', name)
    try:
        return Path(path).read_text(encoding='utf-8', errors='replace') if path else ''
    except OSError:
        return ''


def incoming_commits() -> Tuple[bool, List[Tuple[str, str]]]:
    """コミットに取り込む途中の変更。（マージか, [（変更の前の版, 変更のあとの版）]）を返す。普段のコミットなら空"""
    import os
    # 衝突の無いマージの pre-merge-commit では MERGE_HEAD がまだ無く、git が環境変数 GITHEAD_<ハッシュ> で相手を渡す
    heads = _git_file('MERGE_HEAD').split() or sorted(k[len('GITHEAD_'):] for k in os.environ if k.startswith('GITHEAD_'))
    if heads:
        return True, [(_git_line('merge-base', 'HEAD', h), h) for h in heads]
    picked = _git_file('CHERRY_PICK_HEAD').strip()
    if not picked and Path(_git_line('rev-parse', '--git-path', 'rebase-merge') or '-').is_dir():
        picked = _git_file('REBASE_HEAD').strip()
    if picked:
        return False, [(_git_line('rev-parse', '--verify', '--quiet', picked + '^'), picked)]
    reverted = _git_file('REVERT_HEAD').strip()
    if reverted:
        return False, [(reverted, _git_line('rev-parse', '--verify', '--quiet', reverted + '^'))]
    # merge --squash は、取り込むコミットの一覧を文のひな形に書く。最初の 1 つが相手の先頭
    squashed = re.search(r'^commit ([0-9a-f]{40,64})$', _git_file('SQUASH_MSG'), re.MULTILINE)
    if squashed:
        return False, [(_git_line('merge-base', 'HEAD', squashed.group(1)), squashed.group(1))]
    return False, []


def _change_design_added(incoming: List[Tuple[str, str]]) -> bool:
    """このコミットで、変更設計書が .history/ の下に足されているか（取り込む相手が持っているものは数えない）"""
    import subprocess
    try:
        proc = subprocess.run(['git', 'diff', '--cached', '--name-only', '--no-renames', '--diff-filter=A', '--relative', '-z', 'HEAD', '--', '.history'],
                              capture_output=True)
    except OSError:
        return False
    found = [n for n in proc.stdout.decode('utf-8', errors='replace').split('\0') if n.endswith('/change_detail_design.md')]
    return any(all(_git_show(theirs, n) is None for _, theirs in incoming) for n in found)


def guard(rules_path: str, design_path: Optional[str], active_change: str) -> int:
    """コミット前に呼ぶ。依存の規則が、進行中の変更の登録なしに書き換えられていたら 1 を返す。

    比べるのは、最後のコミットの版とコミットに入れる版。規則がまだ無い（ファイルが無い、規則が空）ところへ
    書く初回は通す。進行中の変更の登録（active_change）が作業中のフォルダか最後のコミットにあれば通す
    （実装後レビューは、正本へ反映して登録を消すのと同じコミットで規則を変えるため）。登録を一度もコミットせずに
    変更の終わりにまとめてコミットするときは、同じコミットで足される変更設計書を登録の代わりに見る。

    ほかのブランチの変更を取り込むコミット（マージ、衝突した cherry-pick など）では、分かれた点からの両側の変更を
    規則 1 件ごとに合わせた結果と比べる。相手の正式な変更は通し、どちらの側にも無い書き換えと、マージで相手の変更を
    取り消すことは止める。同じ規則を両側が違う内容に変えたときは、どちらにするかが設計の判断なので止める。
    """
    if Path(active_change).exists() or _git_show('HEAD', active_change) is not None:
        return 0
    merging, incoming = incoming_commits()
    changed: List[str] = []
    both: Set[str] = set()
    targets = [(rules_path, False, rules_path)]
    if design_path:
        targets.append((design_path, True, f"{design_path} の第 7 章の依存の規則の表"))
    for path, design, label in targets:
        head = rule_set('HEAD', path, design)
        if not head:
            continue
        want = set(head)
        conflicts: Set[str] = set()
        for base_rev, theirs_rev in incoming:
            base = rule_set(base_rev, path, design) if base_rev else set()
            theirs = rule_set(theirs_rev, path, design) if theirs_rev else set()
            for row in (base - head) & (base - theirs):
                place = _rule_from(row)
                if {r for r in head - base if _rule_from(r) == place} != {r for r in theirs - base if _rule_from(r) == place}:
                    conflicts.add(place)
            want = (want | (theirs - base)) - (base - theirs)
        staged = rule_set('', path, design)
        if design_path and not design:
            staged = without_design_none(staged, want, rule_set('', design_path, True))
        if staged == head and not merging:
            continue
        if conflicts or staged != want:
            changed.append(label)
            both |= conflicts
    if not changed or _change_design_added(incoming):
        return 0
    print("✗ 依存の規則が書き換えられています: " + '、'.join(changed))
    if both:
        print("  取り込む相手と、このブランチが、同じ依存元の規則を違う内容に変えています: " + '、'.join(sorted(both)))
        print("  直し方: どちらにするかは設計の判断なので、自分で選ばず依頼者へ報告する。設計の見直し（isdd-spec）で決め、"
              + active_change + " に変更を登録してからコミットする。")
        return 1
    print("  依存の規則は設計の一部で、変えるのは設計の見直し（isdd-spec。" + active_change + " に変更を登録してから変える）だけです。")
    if incoming:
        print("  ほかのブランチの変更を取り込む途中です。両側の正式な変更を合わせた結果と違います。")
        print("  直し方: 規則を最後のコミットの版に戻さない。このブランチの規則に、相手が変えた規則だけを当て、ほかの規則は変えない。")
    else:
        print("  直し方: 規則を元に戻し（git restore --staged --worktree で最後のコミットの版に戻す）、コードを規則に沿って直す。")
    print("  依頼が規則と食い違って直せないときは、コミットせずに依頼者へ報告する。")
    return 1


def main() -> None:
    if '--guard' in sys.argv[1:]:
        rest = sys.argv[1:]
        opts = {k: rest[rest.index(k) + 1] for k in ('--design', '--active-change') if k in rest and rest.index(k) + 1 < len(rest)}
        positional = [a for i, a in enumerate(rest) if not a.startswith('--') and (i == 0 or rest[i - 1] not in opts)]
        sys.exit(guard(positional[0] if positional else 'scripts/isdd/dependencies.json',
                       opts.get('--design'), opts.get('--active-change', 'docs/active_change')))
    argv = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(argv) < 2:
        print("使用方法: python3 dependency_checker.py <dependencies.json> <source> [<source> ...]（source はディレクトリかファイル）")
        sys.exit(2)
    rules_path = Path(argv[0])
    source_dirs = [Path(a) for a in argv[1:]]
    root = Path.cwd().resolve()
    print("Dependency Checker\n" + "=" * 50)
    print(f"規則: {rules_path}")
    print(f"ソース: {', '.join(str(s) for s in source_dirs)}")
    if not rules_path.exists():
        print("規則ファイルが無いため、依存の検査は行わない（isdd-setup を実行すると雛形ができる）")
        sys.exit(0)
    try:
        data = json.loads(rules_path.read_text(encoding='utf-8'))
    except (ValueError, OSError) as e:
        print(f"✗ 規則ファイルを読めません: {e}")
        sys.exit(1)
    rules = data.get('rules') if isinstance(data, dict) else None
    if not isinstance(rules, list):
        print('✗ 規則ファイルに "rules" の配列がありません')
        sys.exit(1)
    if not rules:
        print("依存の規則は無い（詳細設計書 第 7 章に依存の規則があれば dependencies.json に書き写す）")
        print("✓ 依存チェックに合格しました（規則なし）")
        sys.exit(0)
    try:
        result = check(root, rules, source_dirs)
    except source_scanner.TreeSitterError as e:
        print(f"✗ [tree-sitter] {e}")
        sys.exit(1)
    violations = result.violations
    print(f"規則 {len(rules)} 件 / 確かめたファイル {result.checked} 件 / import を読めない言語のファイル {len(result.unreadable)} 件")
    print("\n結果レポート\n" + "-" * 50)
    if result.unreadable:
        shown = ', '.join(result.unreadable[:5]) + (' ほか' if len(result.unreadable) > 5 else '')
        print(f"⚠ 規則の対象に、依存を読めない言語のファイルが {len(result.unreadable)} 件あります（依存の規則を確かめていません）: {shown}")
    if result.ambiguous:
        print(f"⚠ 判定できない依存 {len(result.ambiguous)} 件（違反にはしていません）")
        for a in result.ambiguous:
            print(f"  - {a}")
    if violations:
        print(f"✗ 違反 {len(violations)} 件（設計書第 7 章の依存の規則に反する。コードを規則に沿って直す。依頼が規則と食い違って直せないときは、コミットせずに依頼者へ報告する。規則を変えるのは設計の見直し（isdd-spec）で行い、dependencies.json を自分で書き換えない）")
        for v in violations:
            print(f"  - {v}")
        sys.exit(1)
    print("✓ 依存チェックに合格しました")
    sys.exit(0)


if __name__ == '__main__':
    main()
