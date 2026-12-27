#!/usr/bin/env python3
"""git のフックが呼ぶ検査。作業フォルダではなく、git に入る中身を調べる

isdd-setup が scripts/isdd/ に複製し、pre-commit・pre-merge-commit・pre-push が呼ぶ。プロジェクトのルートで実行する。

使い方:
  python3 scripts/isdd/git_check.py commit
      コミットに入る中身（ステージした版）で check.sh を動かす。作業フォルダと同じなら、そのまま check.sh を動かす。
      違えば、一時フォルダに取り出して動かす（ステージしていない違反で止めず、作業フォルダだけで直した違反を通さない）。
  python3 scripts/isdd/git_check.py push --design docs/detail_design.md --active-change docs/active_change [<リモート>]
      pre-push の標準入力（<手元の ref> <手元のコミット> <リモートの ref> <リモートのコミット>）を読み、ブランチごとに次を確かめる。
        1. 既定のブランチから分かれたあとに依存の規則が変わっていれば、push するコミットの中に、変更の登録か
           変更設計書（change_detail_design.md）の変更があるか
        2. ブランチの先頭の中身が check.sh に合格するか（どのリモートのブランチにもまだ無いコミットがあるときだけ）
      rebase の衝突の直し・git am・--no-verify では pre-commit が動かないので、ここで見つける。

一時フォルダには、検査が中身を読むファイル（ソース・文書・設定）だけを取り出し、ほか（画像など）は空のファイルを置いて、
受け入れ判定が比べる中身の指紋だけを渡す。
サブモジュールの中は取り出さない。ネットワークには出ない。
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dependency_checker  # noqa: E402
import e2e_state  # noqa: E402
import isdd_targets  # noqa: E402

RULES = 'scripts/isdd/dependencies.json'
CHECK = 'scripts/isdd/check.sh'
TRACE_MAP = 'docs/trace_map.md'
CHANGE_DESIGN = 'change_detail_design.md'
# ソースのほかに、検査が中身を読むファイルの拡張子（文書、依存の解決に使うプロジェクトの設定）
READ_EXTS = {'.md', '.json', '.toml', '.mod', '.csproj', '.vbproj', '.fsproj', '.props', '.targets', '.sln', '.xml', '.gradle',
             '.yaml', '.yml', '.cfg', '.ini', '.txt', '.sh', ''}


def git(*args: str, env: Optional[Dict[str, str]] = None, data: Optional[bytes] = None) -> Optional[str]:
    """git の出力。失敗したときは None"""
    try:
        proc = subprocess.run(['git', *args], capture_output=True, input=data, env=env)
    except OSError:
        return None
    return proc.stdout.decode('utf-8', errors='surrogateescape') if proc.returncode == 0 else None


def names(out: Optional[str]) -> List[str]:
    return [n for n in (out or '').split('\0') if n]


def is_read(path: str, dirs: List[str]) -> bool:
    """検査が中身を読むファイルか"""
    suffix = Path(path).suffix.lower()
    if suffix in READ_EXTS or suffix in isdd_targets.SOURCE_EXTS or e2e_state.is_build_file(path):
        return True
    return any(d == '.' or e2e_state.glob_match(path, d) for d in dirs)


def read_dirs(root: Path) -> List[str]:
    try:
        targets = isdd_targets.load(root)
    except (ValueError, OSError):
        return ['scripts/isdd']
    found = [str(d) for d in targets['src'] + targets['files'] + [targets['e2e_dir'], 'scripts/isdd']]
    return [os.path.normpath(d).replace(os.sep, '/') for d in found]


def lower_dirs(root: Path, dirs: List[str]) -> List[str]:
    """対応表の DS-TS の行が指す、ソースと E2E のディレクトリの外のテスト（単体・結合）の、一番上のフォルダ。中の画像や
    データも、受け入れ判定が中身を比べる"""
    try:
        text = (root / TRACE_MAP).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return []
    files = re.findall(r'^\s*\|\s*`?DS-TS-[^|]*\|\s*`?([^`|:]+)', text, re.M)
    return sorted({f.strip().split('/', 1)[0] for f in files if not any(d == '.' or f.startswith(d + '/') for d in dirs)})


def index_entries(env: Optional[Dict[str, str]] = None) -> Dict[str, Tuple[str, str]]:
    """索引のファイルごとの (種類, 中身の番号)"""
    out = {}
    for line in names(git('ls-files', '-s', '-z', env=env)):
        head, _, name = line.partition('\t')
        mode, oid, _stage = head.split(' ')
        out[name] = (mode, oid)
    return out


class IndexPrints:
    """索引の中身の指紋（e2e_state.fingerprint と同じ値）。作業フォルダと同じファイルは、作業フォルダから読む"""

    def __init__(self, here: Path, env: Optional[Dict[str, str]]):
        self.here, self.env = here, env
        self.entries, self.current = index_entries(env), index_entries()
        self.dirty = set(names(git('diff', '--name-only', '--relative', '-z')))

    def mode(self, name: str) -> str:
        return self.entries.get(name, ('', ''))[0]

    def same(self, name: str) -> bool:
        """索引の中身が、作業フォルダと同じか"""
        return self.entries.get(name) == self.current.get(name) and name not in self.dirty and os.path.lexists(str(self.here / name))

    def file(self, name: str) -> str:
        """ファイルの中身の指紋（リンクなら行き先の中身）。索引から読むときは、書き出すときと同じ変換（改行、LFS）を通す"""
        if self.mode(name) == '120000':
            target = self.target(name)
            return self.file(target) if self.mode(target) not in ('', '120000') else e2e_state.file_hash(self.here / name)
        if self.same(name) or name not in self.entries:
            return e2e_state.file_hash(self.here / name)
        digest = hashlib.sha1()
        proc = subprocess.Popen(['git', 'cat-file', '--filters', ':./' + name], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.env)
        for block in iter(lambda: proc.stdout.read(1 << 20), b''):
            digest.update(block)
        proc.stdout.close()
        return digest.hexdigest()[:16] if proc.wait() == 0 else 'unreadable'

    def text(self, name: str) -> str:
        """リンクに書いてある行き先"""
        return git('cat-file', 'blob', ':./' + name, env=self.env) or ''

    def target(self, name: str) -> str:
        return e2e_state.norm(os.path.join(os.path.dirname(name), self.text(name)))

    def link(self, name: str) -> str:
        """リンクの指紋。行き先のファイルか、フォルダの中のファイルのうち、索引にあるものは索引の中身で決める"""
        text, target = self.text(name), self.target(name)
        there = self.here / target
        inside = {target + '/' + n for n in e2e_state.walk_files(there)} if there.is_dir() else set()
        tracked = {n for n in self.entries if n.startswith(target + '/')}
        changed = {n for n in tracked | (inside & set(self.current)) if not self.same(n)}
        if self.same(name) and not changed and (target not in self.entries or self.same(target)):
            return e2e_state.fingerprint(self.here, [name]).get(name, '')
        digest = hashlib.sha1(b'link:' + os.fsencode(text))
        if target in self.entries:
            if self.same(target):
                digest.update(there.read_bytes())
            else:
                digest.update(subprocess.run(['git', 'cat-file', '--filters', ':./' + target], capture_output=True, env=self.env).stdout)
        # 作業フォルダにだけ無いファイルは足し、索引にだけ無いファイル（git に入っていないものは除く）は外す
        files = {n for n in inside if n in tracked or n not in self.current} | {n for n in tracked if not (self.here / n).exists()}
        for sub in sorted(n[len(target) + 1:] for n in files):
            digest.update(os.fsencode(sub) + self.file(target + '/' + sub).encode('ascii'))
        return digest.hexdigest()[:16]


def run_check(root: Path, listed: Optional[Path] = None, prints: Optional[Path] = None) -> int:
    # フックの環境変数（GIT_DIR、GIT_INDEX_FILE など）は、検査に渡さない
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    if listed:
        env[e2e_state.FILE_LIST_ENV] = str(listed)
        env[e2e_state.FILE_PRINTS_ENV] = str(prints)
    sys.stdout.flush()
    return subprocess.run(['bash', CHECK], cwd=str(root), env=env).returncode


def check_index(env: Optional[Dict[str, str]] = None) -> Optional[int]:
    """索引（env で別の索引も渡せる）の中身を一時フォルダに取り出し、check.sh を動かす。索引に check.sh が無ければ None"""
    here = Path.cwd()
    with tempfile.TemporaryDirectory(prefix='isdd-check-') as tmp:
        prefix = (git('rev-parse', '--show-prefix') or '').rstrip('\n')
        root = Path(tmp).resolve() / prefix
        root.mkdir(parents=True, exist_ok=True)
        listed = names(git('ls-files', '-z', env=env))
        if CHECK not in listed:
            return None
        first = [n for n in listed if n.startswith('scripts/isdd/') or n == TRACE_MAP]
        entries = '\0'.join(first).encode('utf-8', 'surrogateescape') + b'\0'
        done = git('checkout-index', '-z', '--stdin', '--prefix=' + tmp + '/', env=env, data=entries)
        dirs = read_dirs(root)
        lower = lower_dirs(root, dirs)
        index = IndexPrints(here, env)
        modules = {n for n in listed if index.mode(n) == '160000' and not any(e2e_state.glob_match(n, d) or d == '.' for d in dirs + lower)}
        read = [n for n in listed if is_read(n, dirs + lower) and n not in modules and n not in set(first)]
        if read and done is not None:
            entries = '\0'.join(read).encode('utf-8', 'surrogateescape') + b'\0'
            done = git('checkout-index', '-z', '--stdin', '--prefix=' + tmp + '/', env=env, data=entries)
        if done is None:
            print('isdd: git に入る中身を取り出せないので、検査できません。ディスクの空きと、git のエラー（git checkout-index）を確かめてください。',
                  file=sys.stderr)
            return 1
        taken = set(read) | set(first)
        for name in listed:
            path = root / name
            if name not in taken and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                if index.same(name) and (here / name).exists():
                    shutil.copystat(str(here / name), str(path))
            # 受け入れ判定はコードと結果の新しさを比べるので、作業フォルダと同じ中身のファイルは時刻も合わせる
            source = here / name
            if name in taken and path.is_file() and source.is_file() and not path.is_symlink() \
                    and path.read_bytes() == source.read_bytes():
                shutil.copystat(str(source), str(path))
        # E2E の結果は git に入らないので、作業フォルダから写す
        results = Path(dirs[-2] if len(dirs) > 1 else 'e2e') / 'results'
        if (here / results).is_dir() and not (root / results).exists():
            shutil.copytree(str(here / results), str(root / results))
        # 一時フォルダは git のリポジトリではないので、受け入れ判定が中身を比べるファイルの一覧を渡す
        file_list = Path(tmp).resolve() / '.isdd-file-list'
        # 受け入れ判定が中身を比べるのに取り出していないファイル（画像など）は、中身の代わりに指紋を渡す
        prints: Dict[str, str] = {}
        if (here / results / e2e_state.RECORD_NAME).is_file():
            for name in list(listed):
                if name in modules:   # サブモジュール。中のファイルに置き換える
                    if index.same(name):
                        inner = [name + '/' + n for n in e2e_state.git_files(here / name) or []]
                        listed = [n for n in listed if n != name] + inner
                        prints.update(e2e_state.fingerprint(here, inner))
                elif index.mode(name) == '120000':   # 行き先のファイルを取り出していないことがある
                    prints[name] = index.link(name)
                elif name not in taken and not e2e_state.is_unwatched(name):
                    prints[name] = index.file(name)
        file_prints = Path(tmp).resolve() / '.isdd-file-prints'
        file_prints.write_text(json.dumps(prints), encoding='utf-8')
        file_list.write_bytes('\0'.join(listed).encode('utf-8', 'surrogateescape'))
        return run_check(root, file_list, file_prints)


def commit() -> int:
    dirs = read_dirs(Path.cwd())
    dirs += lower_dirs(Path.cwd(), dirs)
    edited = names(git('diff', '--name-only', '--relative', '-z'))
    changed = edited + names(git('ls-files', '-o', '--exclude-standard', '-z'))
    if any(is_read(n, dirs) for n in changed) or any(not e2e_state.is_unwatched(n) for n in edited):
        print('isdd: 作業フォルダに、コミットに入らない変更があるので、コミットに入る中身を取り出して検査します。')
        status = check_index()
        if status is not None:
            return status
        print('isdd: scripts/isdd/ がまだ git に入っていないので、作業フォルダを検査します。')
    return run_check(Path.cwd())


def default_branch(remote: str) -> Optional[str]:
    """リモートの既定のブランチの、取得済みの版（origin/main など）"""
    head = (git('symbolic-ref', '--short', 'refs/remotes/%s/HEAD' % remote) or '').strip()
    for ref in [head, remote + '/main', remote + '/master']:
        if ref and git('rev-parse', '--verify', '--quiet', 'refs/remotes/%s^{commit}' % ref):
            return 'refs/remotes/' + ref
    return None


def rules_at(rev: str, design: str) -> Tuple[set, set]:
    return (dependency_checker.rule_set(rev, RULES, False), dependency_checker.rule_set(rev, design, True))


def rules_registered(base: str, tip: str, default: Optional[str], design: str, active_change: str) -> bool:
    """分かれた点からの依存の規則の変更に、登録があるか（変わっていなければ真）"""
    before, after = rules_at(base, design), rules_at(tip, design)
    # 設計書の「無し」に合わせて "allow": [] を足しただけなら、変わっていないとみなす
    compared = (dependency_checker.without_design_none(after[0], before[0], after[1]), after[1])
    if all(not b or b == a for b, a in zip(before, compared)):
        return True
    if default and rules_at(default, design) == after:
        return True
    # -c は、マージのコミットでは、どの親とも違うファイルだけを出す（取り込んだ相手の変更を、このブランチの登録と数えない）
    touched = names(git('log', '-c', '--no-renames', '--relative', '--name-only', '--format=', '-z', base + '..' + tip))
    touched = [n.strip('\n') for n in touched]
    return any(n == active_change or (n.startswith('.history/') and n.endswith('/' + CHANGE_DESIGN)) for n in touched)


def push(remote: str, design: str, active_change: str) -> int:
    default = default_branch(remote)
    status = 0
    checked = set()
    for line in sys.stdin.read().splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        _, tip, target, old = parts
        if not tip.strip('0') or not target.startswith('refs/heads/'):
            continue  # ブランチの削除と、タグ
        branch = target[len('refs/heads/'):]
        since = default or (old if old.strip('0') else None)
        base = (git('merge-base', tip, since) or '').split('\n')[0] if since else ''
        if base and not rules_registered(base, tip, default, design, active_change):
            print('✗ push するブランチ %s で、依存の規則（%s か、%s の第 7 章の表）が、変更の登録なしに書き換えられています。' % (branch, RULES, design))
            print('  直し方: 規則を %s の版に戻し、コードを規則に沿って直してコミットする。' % base[:12])
            print('  設計の見直し（isdd-spec）で決めた変更なら、その変更の変更設計書（.history/ の下の %s）を git に入れてコミットする。' % CHANGE_DESIGN)
            status = 1
        if tip in checked or not (git('rev-list', '-1', tip, '--not', '--remotes') or '').strip():
            continue
        checked.add(tip)
        with tempfile.TemporaryDirectory(prefix='isdd-index-') as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, 'index'))
            if git('read-tree', tip, env=env) is None:
                print('✗ push するブランチ %s の中身を読めません' % branch)
                status = 1
            elif check_index(env):  # None は、isdd を入れる前の中身
                print('✗ push するブランチ %s の先頭（%s）が、上の検査に合格していません。直してコミットしてから push してください。' % (branch, tip[:12]))
                status = 1
    return status


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ['commit']:
        return commit()
    if args[:1] == ['push']:
        rest = args[1:]
        opts = {'--design': 'docs/detail_design.md', '--active-change': 'docs/active_change'}
        remote = 'origin'
        while rest:
            item = rest.pop(0)
            if item in opts and rest:
                opts[item] = rest.pop(0)
            else:
                remote = item
                break
        return push(remote, opts['--design'], opts['--active-change'])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
