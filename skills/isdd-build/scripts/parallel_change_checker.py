#!/usr/bin/env python3
"""
Parallel Change Checker Script

目的:
  別のブランチで同時に進んだ変更との食い違いを、正本へ反映する前に見つけます
  （isdd-build の build-review.md「先に入った変更との突き合わせ」、isdd-spec の SKILL.md「進行中のほかの変更」）。
  プロジェクトのルートで実行します。git のブランチだけを読み、ネットワークには出ません。

使用方法:
  python3 parallel_change_checker.py check [--target <既定のブランチ>] [--change-dir <変更のディレクトリ>] [--base <分岐した点>]
      変更フローの実装後レビューで、既定のブランチを取り込んだ（git merge）あと、正本へ反映する前に使う。
      変更のディレクトリは、省くと docs/active_change の 1 行目。
  python3 parallel_change_checker.py check --reflected [--target <既定のブランチ>]
      正本へ反映したあとに使う。検査のあいだに既定のブランチが進んでいないか（取り込んだものが最新か）だけを確かめる。
  python3 parallel_change_checker.py others [--target <既定のブランチ>] [--change-dir <変更のディレクトリ>]
      既定のブランチにまだ入っていないほかのブランチの変更を一覧にし、この変更との重なりを出す。
      見えるのは、手元にあるブランチと、取得済み（git fetch）のリモートのブランチだけ。

既定のブランチ:
  --target（設定値 pr.target）が無ければ、リモートの既定のブランチ、次に main、master の順に探す。

check が止めるもの（終了コード 1）:
  - 既定のブランチを取り込んでいない（検査のあとで既定のブランチが進んだ場合も同じ）
  - 変更の文書が [追加] する ID が、正本に既にある（同じ ID を [削除] と [追加] で置き換える行は除く）
  - 変更の文書が [削除] する ID、引用する ID が、正本に無い
  - 分岐のあとで先の変更が触れた ID を、この変更も [追加]・[削除] する
    （[削除] の行が前提にした正本の文が変わっている場合を含む。触れた ID は、正本の行が足された・消えた・
      文が変わった ID と、その ID の見出しの下の文や画面イメージが変わった ID）
  - 取り込みで、要件定義書・設計書の 1 つの表に同じ ID の行が 2 つ、対応表に同じ行が 2 つできた
  - 取り込みで、1 つのソースファイルに同じ名前の定義が 2 つできた
    （後の定義が前の定義を置き換える言語。ほかの言語は警告）
check が警告するもの（終了コードは変えない）:
  - 先の変更が触れた ID を、この変更の [追加] の行が引用する
  - 先の変更が ID の並びだけを変えた行を、この変更も書き換える
  - 先の変更が触れた設計要素の関数を、この変更が足したコードが呼ぶ
  - 同じ非機能要件（RQ-NF）を、先の変更の文書とこの変更の文書の両方が引用する
check が出す一覧:
  - 分岐のあとで既定のブランチの要件定義書で変わった行の全部（エージェントが、この変更の要件を読み直す材料）

検査を飛ばすとき（終了コード 0。理由を出力する）:
  git が無い、git のリポジトリでない、既定のブランチが見つからない、既定のブランチの上で作業している、
  変更のディレクトリが無い（新規フローと逆引きは、反映する正本が無いので対象外）。
  ソースの検査は、scripts/isdd/ に isdd-setup が置いた source_scanner.py と targets.json を使う。無ければ飛ばす。

終了コード:
  0: 止めるものなし（警告と一覧はありうる）
  1: 止めるものあり
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# 表の見出しにある列の名前（RQ-BK-ID など）は ID として読まない
ID = re.compile(r'(?:RQ|DS)-[A-Z]+-(?!ID(?![A-Z0-9-]))[A-Z0-9]+(?:-[A-Z0-9]+)*')
REQ, DES, TRACE = 'docs/requirements.md', 'docs/detail_design.md', 'docs/trace_map.md'
CHANGE_REQ, CHANGE_DES = 'change_requirements.md', 'change_detail_design.md'
ACTIVE_CHANGE = 'docs/active_change'
ADD, DEL = '[追加]', '[削除]'
# 同じ名前の定義を 2 つ書くと、後の定義が前の定義を置き換える言語の拡張子
REPLACING_EXTS = ('.py', '.rb', '.js', '.jsx', '.mjs', '.cjs')
DEF_WORDS = re.compile(r'\b(?:def|function|func|fn|sub|class)\s+$')


class Skip(Exception):
    """検査を飛ばす理由"""


def git(root: Path, *args: str) -> Tuple[int, str]:
    try:
        done = subprocess.run(['git', *args], cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError:
        raise Skip('git が実行できない')
    return done.returncode, done.stdout.decode('utf-8', 'replace')


def show(root: Path, ref: str, path: str) -> str:
    """path はプロジェクトのルートからのパス（ルートがリポジトリのサブフォルダでも読めるように「./」を付ける）"""
    code, out = git(root, 'show', '%s:./%s' % (ref, path))
    return out if code == 0 else ''


def resolve_target(root: Path, name: Optional[str]) -> str:
    code, _ = git(root, 'rev-parse', '--git-dir')
    if code != 0:
        raise Skip('git のリポジトリでない')
    candidates: List[str] = []
    if name:
        candidates += ['origin/' + name, name]
    else:
        code, head = git(root, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD')
        if code == 0 and head.strip():
            candidates.append(head.strip())
        candidates += ['origin/main', 'origin/master', 'main', 'master']
    for ref in candidates:
        code, _ = git(root, 'rev-parse', '--verify', '--quiet', ref + '^{commit}')
        if code == 0:
            return ref
    raise Skip('既定のブランチが見つからない（%s）。--target <ブランチ名> で指定する' % '、'.join(candidates))


def current_branch(root: Path) -> str:
    return git(root, 'branch', '--show-current')[1].strip()


def split_cells(line: str) -> List[str]:
    return [c.strip() for c in line.strip().strip('|').split('|')]


def first_id(line: str) -> Optional[str]:
    cells = split_cells(line)
    found = ID.search(cells[0]) if cells else None
    return found.group(0) if found else None


def row_mark(line: str) -> Optional[str]:
    """表の行の区分。先頭のセルか最後のセルの、頭か終わりに書いた [追加]・[削除] を読む"""
    cells = [c for c in split_cells(line) if c]
    for cell in (cells[:1] + cells[-1:]):
        for mark in (ADD, DEL):
            if cell.startswith(mark) or cell.endswith(mark):
                return mark
    return None


class ChangeDoc:
    """変更要件定義書・変更設計書の [追加]・[削除]・引用の ID"""

    def __init__(self, text: str):
        self.add: Set[str] = set()
        self.dele: Set[str] = set()
        self.cited_by_add: Set[str] = set()
        for line in text.split('\n'):
            if not line.lstrip().startswith('|'):
                continue
            fid, mark = first_id(line), row_mark(line)
            if not fid or not mark:
                continue
            if mark == ADD:
                self.add.add(fid)
                self.cited_by_add.update(ID.findall(line))
            else:
                self.dele.add(fid)
        self.all: Set[str] = set(ID.findall(text))
        self.writes = self.add | self.dele


def read_change(root: Path, change_dir: str, ref: Optional[str] = None) -> Dict[str, ChangeDoc]:
    docs = {}
    for label, name in (('変更要件定義書', CHANGE_REQ), ('変更設計書', CHANGE_DES)):
        path = change_dir.rstrip('/') + '/' + name
        if ref:
            text = show(root, ref, path)
        else:
            file = root / path
            text = file.read_text(encoding='utf-8') if file.exists() else ''
        if text:
            docs[label] = ChangeDoc(text)
    return docs


def union(docs: Dict[str, ChangeDoc], attr: str) -> Set[str]:
    out: Set[str] = set()
    for doc in docs.values():
        out |= getattr(doc, attr)
    return out


def annotate(text: str) -> List[Tuple[str, str, Optional[str]]]:
    """行ごとに (行, 節の見出し, その行が属する見出しの ID) を返す"""
    section, owner, out = '', None, []
    for raw in text.split('\n'):
        line = raw.strip()
        if line.startswith('#'):
            section = line.lstrip('#').strip()
            found = ID.search(line)
            owner = found.group(0) if found else None
            continue
        out.append((line, section, owner))
    return out


def _words(line: str) -> List[str]:
    return ID.sub('', line).replace(',', '').replace('、', '').replace('`', '').split()


class Delta:
    """分岐した点と既定のブランチの文書の差"""

    def __init__(self, old: str, new: str):
        before, after = annotate(old), annotate(new)
        old_lines, new_lines = {x[0] for x in before}, {x[0] for x in after}
        self.removed = [x for x in before if x[0] and x[0] not in new_lines]
        self.added = [x for x in after if x[0] and x[0] not in old_lines]
        self.touched: Set[str] = set()
        self.relisted: Dict[str, Set[str]] = {}   # ID の並びだけが変わった行の ID → 出入りした ID
        gone: Dict[str, List[str]] = {}
        for line, _, owner in self.removed:
            fid = first_id(line) if line.startswith('|') else None
            if fid:
                gone.setdefault(fid, []).append(line)
            elif owner:
                self.touched.add(owner)
        for line, _, owner in self.added:
            fid = first_id(line) if line.startswith('|') else None
            if not fid:
                if owner:
                    self.touched.add(owner)
                continue
            olds = gone.pop(fid, None)
            if not olds:
                self.touched.add(fid)
                continue
            moved = set(ID.findall(olds[0])) ^ set(ID.findall(line))
            self.touched |= moved
            if _words(olds[0]) == _words(line):
                self.relisted.setdefault(fid, set()).update(moved)
            else:
                self.touched.add(fid)
        self.touched |= set(gone)


def table_duplicates(text: str, whole_row: bool) -> Set[str]:
    """1 つの表の中で 2 回出る ID（whole_row のときは、同じ行）。先頭の列の見出しに ID と書いた表だけを見る"""
    out: Set[str] = set()
    seen: Set[str] = set()
    in_table = id_table = False
    for raw in text.split('\n'):
        line = raw.strip()
        if not line.startswith('|'):
            in_table = False
            continue
        if not in_table:
            in_table, seen = True, set()
            cells = split_cells(line)
            id_table = bool(cells) and 'ID' in cells[0].upper()
            continue
        if not id_table:
            continue
        fid = first_id(line)
        if not fid:
            continue
        key = line if whole_row else fid
        if key in seen:
            out.add(fid)
        seen.add(key)
    return out


def load_scanner(root: Path):
    tools = root / 'scripts' / 'isdd'
    if not (tools / 'source_scanner.py').exists():
        return None
    sys.path.insert(0, str(tools))
    try:
        import source_scanner  # type: ignore
        return source_scanner
    except Exception:
        return None
    finally:
        sys.path.pop(0)


def source_dirs(root: Path) -> List[str]:
    path = root / 'scripts' / 'isdd' / 'targets.json'
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except ValueError:
        return []
    dirs = [str(s).strip() for s in data.get('src', []) if str(s).strip()]
    if data.get('e2e_dir'):
        dirs.append(str(data['e2e_dir']))
    return dirs


def duplicate_defs(scanner, content: str, ext: str) -> Set[str]:
    try:
        scanned = scanner.scan(content, ext)
    except Exception:
        return set()
    if scanned is None:
        return set()
    seen: Set[Tuple[str, str]] = set()
    out: Set[str] = set()
    for d in scanned.defs:
        key = (d.owner, d.name)
        if key in seen:
            out.add((d.owner + '.' if d.owner else '') + d.name)
        seen.add(key)
    return out


# 止めるものと警告の種類。見出しと直し方は種類ごとに 1 回だけ出す
STOP_KINDS = (
    ('unmerged', '既定のブランチを取り込んでいない',
     'git merge <既定のブランチ> で取り込み（rebase は使わない。分岐した点が分からなくなるため）、衝突を解いてから、この検査を実行し直す'),
    ('add_exists', '変更の文書が [追加] する ID が、正本に既にある',
     '先に入った変更が同じ ID を使っていないかを正本で読む。別の要素なら、この変更の ID を採番し直す。同じ行を置き換えるなら、[削除] の行も書く'),
    ('missing', '変更の文書が [削除] する ID・引用する ID が、正本にも、この変更の [追加] にも無い',
     '先に入った変更が消したか書き換えた（または ID の書き誤り）。正本の今の内容を読み、変更の文書を今の ID に合わせて書き直す'),
    ('touched', '先に入った変更が触れた ID を、この変更も [追加]・[削除] する（[削除] の行が前提にした正本の文が変わっている）',
     '正本の今の行と、その ID の見出しの下の文・画面イメージを読み、変更の文書を、今の正本からの変更として書き直す'),
    ('dup_row', '取り込みで、要件定義書・設計書の 1 つの表に同じ ID の行が 2 つ、または対応表に同じ行が 2 つできた',
     '衝突を両方残して解いた跡。同じ要素なら片方を消す。別の要素なら、この変更の ID を採番し直す。'
     '対応表は既定のブランチの版を採り（git checkout <既定のブランチ> -- docs/trace_map.md）、この変更の行を足し直す'),
    ('dup_def', '取り込みで、1 つのソースファイルに同じ名前の定義が 2 つできた（先に入った変更とこの変更の両方が足した）',
     '2 つが同じ働きなら片方を消す。別の働きなら、この変更の側の名前を変え、変更設計書と対応表の名前も直す'),
)
WARNING_KINDS = (
    ('cite_touched', '先に入った変更が触れた ID を、この変更の [追加] の行が引用する',
     '正本の今の内容で、この変更の行が成り立つかを読む'),
    ('relisted', '先に入った変更が ID の並びを変えた行を、この変更も書き換える',
     '正本へ反映するとき、先の変更が出し入れした ID（かっこの中）を消さない'),
    ('dup_def_warn', '取り込みで、1 つのソースファイルに同じ名前の定義が 2 つできた',
     '引数の違う定義を並べる書き方でなければ、片方を消すか名前を変える'),
    ('call', '先に入った変更が触れた設計要素の関数を、この変更が足したコードが呼ぶ',
     '先の変更のあとの名前と働きで、この呼び出しが成り立つかをコードで読む'),
    ('nf', '同じ非機能要件を、先に入った変更の文書とこの変更の文書の両方が引用する',
     '2 つの変更を合わせても目標値を超えないかを確かめる'),
)


class Result:
    def __init__(self):
        self.stops: List[Tuple[str, str]] = []      # (種類, 中身)
        self.warnings: List[Tuple[str, str]] = []
        self.notes: List[str] = []
        self.changed_lines: List[str] = []


def find_change_dir(root: Path, given: Optional[str]) -> str:
    if given:
        return given
    pointer = root / ACTIVE_CHANGE
    if pointer.exists():
        lines = pointer.read_text(encoding='utf-8').strip().split('\n')
        if lines and lines[0].strip():
            return lines[0].strip()
    return ''


def fork_point(root: Path, target: str) -> str:
    """このブランチが既定のブランチから分かれた点。取り込み（merge）をはさんでも、最初に分かれた点を返す"""
    code, out = git(root, 'rev-list', '--first-parent', 'HEAD', '--not', target)
    own = out.split()
    if code != 0 or not own:
        return git(root, 'rev-parse', target)[1].strip()
    return git(root, 'rev-parse', own[-1] + '^')[1].strip()


def check(root: Path, target_name: Optional[str], change_dir_arg: Optional[str], base_arg: Optional[str],
          reflected: bool = False) -> Result:
    result = Result()
    target = resolve_target(root, target_name)
    branch = current_branch(root)
    if branch and branch in (target, target.split('/', 1)[-1]):
        raise Skip('既定のブランチ（%s）の上で作業している' % branch)
    if reflected:
        if git(root, 'merge-base', '--is-ancestor', target, 'HEAD')[0] != 0:
            result.stops.append(('unmerged', '%s がこのブランチに入っていない（検査のあいだに進んだ）' % target))
        else:
            result.notes.append('既定のブランチ（%s）は、このブランチに取り込み済み' % target)
        return result
    change_dir = find_change_dir(root, change_dir_arg)
    docs = read_change(root, change_dir) if change_dir else {}
    if not docs:
        raise Skip('変更の文書が無い（%s が無く、--change-dir も無い。新規フローと逆引きは対象外）' % ACTIVE_CHANGE)
    if git(root, 'merge-base', '--is-ancestor', target, 'HEAD')[0] != 0:
        result.stops.append(('unmerged', '%s がこのブランチに入っていない' % target))
        return result
    base = base_arg or fork_point(root, target)
    target_sha = git(root, 'rev-parse', target)[1].strip()
    print('既定のブランチ: %s / 分岐した点: %s / 変更のディレクトリ: %s' % (target, base[:8], change_dir))

    canon = {}
    for path in (REQ, DES, TRACE):
        file = root / path
        canon[path] = file.read_text(encoding='utf-8') if file.exists() else ''
    tokens = set(ID.findall(canon[REQ])) | set(ID.findall(canon[DES]))
    adds, deles = union(docs, 'add'), union(docs, 'dele')
    for label, doc, path in (('変更要件定義書', docs.get('変更要件定義書'), REQ), ('変更設計書', docs.get('変更設計書'), DES)):
        if doc is None:
            continue
        defined = {first_id(l) for l in canon[path].split('\n') if l.lstrip().startswith('|')} - {None}
        for i in sorted(doc.add - doc.dele):
            if i in defined:
                result.stops.append(('add_exists', '%s（%sが [追加]。%s に既にある）' % (i, label, path)))
        for i in sorted(doc.dele):
            if i not in tokens:
                result.stops.append(('missing', '%s（%sが [削除]）' % (i, label)))
        for i in sorted(doc.all - adds - deles):
            if i not in tokens:
                result.stops.append(('missing', '%s（%sが引用）' % (i, label)))

    if base == target_sha:
        result.notes.append('分岐してから既定のブランチに入った変更は無い（rebase で取り込んだときは分岐した点が分からないので、'
                            '--base <分岐した点のコミット> を付けて実行し直す）')
        return result

    old = {path: show(root, base, path) for path in (REQ, DES, TRACE)}
    new = {path: show(root, target, path) for path in (REQ, DES, TRACE)}
    d_req, d_des = Delta(old[REQ], new[REQ]), Delta(old[DES], new[DES])
    touched = d_req.touched | d_des.touched
    for i in sorted(touched & (adds | deles)):
        result.stops.append(('touched', i))
    for i in sorted((touched & union(docs, 'cited_by_add')) - adds - deles):
        result.warnings.append(('cite_touched', i))
    relisted = dict(d_req.relisted)
    relisted.update(d_des.relisted)
    for i in sorted(set(relisted) & (adds | deles)):
        result.warnings.append(('relisted', '%s（%s）' % (i, '、'.join(sorted(relisted[i])))))

    for label, path in (('要件定義書', REQ), ('設計書', DES), ('対応表', TRACE)):
        whole = path == TRACE
        fresh = table_duplicates(canon[path], whole) - table_duplicates(old[path], whole) - table_duplicates(new[path], whole)
        for i in sorted(fresh):
            result.stops.append(('dup_row', '%s（%s）' % (i, label)))

    check_sources(root, result, base, target, old, new, d_des)

    theirs_nf: Set[str] = set()
    code, names = git(root, 'diff', '--relative', '--name-only', '--diff-filter=A', base, target, '--', '.history')
    for name in names.split('\n'):
        if name.endswith('/' + CHANGE_REQ):
            theirs_nf |= {i for i in ID.findall(show(root, target, name)) if i.startswith('RQ-NF-')}
    mine_nf = {i for i in union(docs, 'all') if i.startswith('RQ-NF-')}
    for i in sorted(theirs_nf & mine_nf):
        result.warnings.append(('nf', i))

    for sign, rows in (('消えた', d_req.removed), ('足された', d_req.added)):
        for line, section, _ in rows:
            result.changed_lines.append('%s（%s）: %s' % (sign, section or '見出しの前', line))
    return result


def check_sources(root: Path, result: Result, base: str, target: str, old: Dict[str, str], new: Dict[str, str], d_des: Delta):
    dirs = source_dirs(root)
    scanner = load_scanner(root)
    if not dirs or scanner is None:
        result.notes.append('ソースの検査は飛ばした（scripts/isdd/ に source_scanner.py と targets.json のソースディレクトリの一覧が無い）')
        return
    theirs = set(git(root, 'diff', '--relative', '--name-only', base, target, '--', *dirs)[1].split('\n'))
    ours = set(git(root, 'diff', '--relative', '--name-only', target, 'HEAD', '--', *dirs)[1].split('\n'))
    for name in sorted((theirs & ours) - {''}):
        file = root / name
        if not file.exists():
            continue
        ext = file.suffix
        try:
            now = duplicate_defs(scanner, file.read_text(encoding='utf-8'), ext)
        except (OSError, UnicodeDecodeError):
            continue
        fresh = now - duplicate_defs(scanner, show(root, base, name), ext) - duplicate_defs(scanner, show(root, target, name), ext)
        for d in sorted(fresh):
            if ext.lower() in REPLACING_EXTS:
                result.stops.append(('dup_def', '%s の %s' % (name, d)))
            else:
                result.warnings.append(('dup_def_warn', '%s の %s' % (name, d)))

    names: Dict[str, Set[str]] = {}
    gone_ids: Set[str] = set()
    old_rows = {l.strip() for l in old[TRACE].split('\n')}
    new_rows = {l.strip() for l in new[TRACE].split('\n')}
    for row in old_rows | new_rows:
        fid = first_id(row) if row.startswith('|') else None
        found = re.search(r'::([A-Za-z0-9_.$]+)', row)
        if fid and found:
            names.setdefault(fid, set()).add(found.group(1).split('.')[-1])
            if row in old_rows and row not in new_rows:
                gone_ids.add(fid)
    added = [l[1:] for l in git(root, 'diff', '-U0', target, 'HEAD', '--', *dirs)[1].split('\n')
             if l.startswith('+') and not l.startswith('+++')]
    for i in sorted((d_des.touched | gone_ids) & set(names)):
        for name in sorted(names[i]):
            call = re.compile(r'(?<![A-Za-z0-9_$])' + re.escape(name) + r'\s*\(')
            for line in added:
                found = call.search(line)
                if found and not DEF_WORDS.search(line[:found.start()]):
                    result.warnings.append(('call', '%s の %s: %s' % (i, name, line.strip()[:80])))
                    break


def others(root: Path, target_name: Optional[str], change_dir_arg: Optional[str]) -> int:
    target = resolve_target(root, target_name)
    head = git(root, 'rev-parse', 'HEAD')[1].strip()
    code, out = git(root, 'for-each-ref', '--no-merged', target, '--format=%(objectname) %(refname)', 'refs/heads', 'refs/remotes')
    seen: Dict[str, str] = {}
    for line in out.split('\n'):
        parts = line.split(' ', 1)
        if len(parts) != 2 or parts[1].endswith('/HEAD') or parts[0] == head:
            continue
        name = re.sub(r'^refs/(?:heads|remotes)/', '', parts[1])
        if parts[0] not in seen or parts[1].startswith('refs/remotes/'):
            seen[parts[0]] = name
    change_dir = find_change_dir(root, change_dir_arg)
    mine = read_change(root, change_dir) if change_dir else {}
    print('既定のブランチ: %s / この変更: %s' % (target, change_dir or '（変更の文書はまだ無い）'))
    print('見えるのは、手元のブランチと、取得済みのリモートのブランチだけ（取得していない・push されていない変更は出ない）')
    found = overlaps = 0
    for sha, name in sorted(seen.items(), key=lambda item: item[1]):
        base = git(root, 'merge-base', target, sha)[1].strip()
        if not base:
            continue
        files = git(root, 'diff', '--relative', '--name-only', base, sha, '--', '.history', REQ)[1].split('\n')
        dirs = sorted({f.rsplit('/', 1)[0] for f in files if f.endswith('/' + CHANGE_REQ) or f.endswith('/' + CHANGE_DES)})
        dirs = [d for d in dirs if d.rstrip('/') != change_dir.rstrip('/')] if change_dir else dirs
        if not dirs:
            if REQ in files:
                found += 1
                print('- ブランチ %s: 要件定義書（%s）を直接書き換えている（新規フローか、正本へ反映済みの変更）' % (name, REQ))
            continue
        for directory in dirs:
            found += 1
            theirs = read_change(root, directory, sha)
            writes = union(theirs, 'writes')
            print('- ブランチ %s の変更 %s: [追加]・[削除] する ID %d 個' % (name, directory, len(writes)))
            if not mine:
                if writes:
                    print('    ' + '、'.join(sorted(writes)))
                continue
            my_writes, my_all, their_all = union(mine, 'writes'), union(mine, 'all'), union(theirs, 'all')
            kinds = (
                ('両方が [追加]・[削除] する', writes & my_writes),
                ('相手が [追加]・[削除] する ID を、この変更が引用する', (writes & my_all) - my_writes),
                ('この変更が [追加]・[削除] する ID を、相手が引用する', (my_writes & their_all) - writes),
                ('同じ非機能要件を両方が引用する', {i for i in (my_all & their_all) - writes - my_writes if i.startswith('RQ-NF-')}),
            )
            for label, ids in kinds:
                if ids:
                    overlaps += len(ids)
                    print('    重なり（%s）: %s' % (label, '、'.join(sorted(ids))))
    print()
    print('進行中のほかの変更: %d 件 / この変更との重なり: %d 件' % (found, overlaps))
    if overlaps:
        print('重なりがあれば、ユーザーに、相手のブランチと重なった ID を示し、どちらを先に既定のブランチへ入れるかを確かめる。'
              '後から入れる側は、実装後レビューで先の変更を取り込んでから検査する（check）')
    return 0


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] not in ('check', 'others'):
        print(__doc__)
        return 1
    mode, rest = args[0], args[1:]
    options: Dict[str, Optional[str]] = {'--target': None, '--change-dir': None, '--base': None}
    reflected = False
    i = 0
    while i < len(rest):
        if rest[i] == '--reflected':
            reflected = True
            i += 1
        elif rest[i] in options and i + 1 < len(rest):
            options[rest[i]] = rest[i + 1]
            i += 2
        else:
            print('使い方が違う: %s' % rest[i])
            return 1
    root = Path.cwd()
    print('Parallel Change Checker (%s)' % mode)
    print('=' * 50)
    try:
        if mode == 'others':
            return others(root, options['--target'], options['--change-dir'])
        result = check(root, options['--target'], options['--change-dir'], options['--base'], reflected)
    except Skip as reason:
        print('検査を飛ばした: %s' % reason)
        return 0
    for mark, kinds, items in (('✗ 止める', STOP_KINDS, result.stops), ('⚠ 警告', WARNING_KINDS, result.warnings)):
        for key, title, fix in kinds:
            found = [text for kind, text in items if kind == key]
            if found:
                print('%s: %s（%d 件）' % (mark, title, len(found)))
                for text in found:
                    print('  - ' + text)
                print('  %s: %s' % ('直し方' if mark.startswith('✗') else '確かめ方', fix))
    for text in result.notes:
        print('（' + text + '）')
    if result.changed_lines:
        print()
        print('分岐のあとで既定のブランチの要件定義書で変わった行: %d 行。この変更の要件を 1 件ずつ、下の行と照らして読み直す。'
              'この変更の要件が前提にした文が変わっていれば、変更要件定義書を直し、「確認の記録」のチェックを外して確認をやり直す'
              % len(result.changed_lines))
        for line in result.changed_lines:
            print('  ' + line)
    print()
    print('止める %d 件 / 警告 %d 件' % (len(result.stops), len(result.warnings)))
    if result.stops:
        print('止めるものを直すと要件や設計が変わるときは、正本へ反映せずに止まり、直す中身をユーザーに報告する（isdd-spec での見直しを待つ）')
    elif result.warnings:
        print('警告は 1 件ずつ、該当の行を読んで確かめ、確かめた結果を最終報告に書く')
    return 1 if result.stops else 0


if __name__ == '__main__':
    sys.exit(main())
