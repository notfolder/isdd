#!/usr/bin/env python3
"""要件定義書・詳細設計書・対応表の、行の範囲の索引を出す。大きい文書から、要る行だけを読むために使う。

使い方（プロジェクトのルートで実行する）:
  python3 doc_index.py                 見出しごとの行の範囲と字数
  python3 doc_index.py --ids ID,ID     その ID を定義する行と、同じ行に書かれた関係する ID の行の範囲

読むのは docs/requirements.md・docs/detail_design.md・docs/trace_map.md と、docs/active_change が指す変更の
フォルダの change_requirements.md・change_detail_design.md。索引はファイルに保存しない（文書を直すと行の番号が
変わるので、使う直前に実行する）。Python 3.9 以上、標準ライブラリだけで動く。
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path.cwd()
FILES = ['docs/requirements.md', 'docs/detail_design.md', 'docs/trace_map.md']
CHANGE_FILES = ['change_requirements.md', 'change_detail_design.md']
ID = re.compile(r'\b(?:DS|RQ)-[A-Z]+-[A-Z0-9_]+(?:-[A-Z0-9_]+)*')
FIRST = re.compile(r'^\|\s*(?:\\?\[[^\]]*\]\s*\|?\s*)?`?(' + ID.pattern + r')`?\s*(?:\[[^\]]*\]\s*)?\|')
HEAD = re.compile(r'^(#{1,4})\s+(.*)$')
MAX_IDS_IN_ROW = 15   # これより多くの ID が並ぶ行は、関係を表す行とみなさない
MAX_RELATED = 40


def files():
    """読む文書のパス（ルートから）。進行中の変更の文書を先に並べる"""
    out = []
    active = ROOT / 'docs' / 'active_change'
    if active.is_file():
        folder = active.read_text(encoding='utf-8').strip().splitlines()
        if folder:
            out = [folder[0].strip().rstrip('/') + '/' + name for name in CHANGE_FILES]
    return [name for name in out + FILES if (ROOT / name).is_file()]


class Doc:
    def __init__(self, name):
        self.name = name
        self.lines = (ROOT / name).read_text(encoding='utf-8').splitlines()
        self.heads = []        # (行, 深さ, 見出し)
        self.section = []      # 行ごとの見出しの番号
        fence = False
        for n, line in enumerate(self.lines, 1):
            if line.lstrip().startswith('```'):
                fence = not fence
            m = None if fence else HEAD.match(line)
            if m:
                self.heads.append((n, len(m.group(1)), m.group(2).strip()))
            self.section.append(len(self.heads) - 1)

    def head_of(self, n):
        i = self.section[n - 1]
        return self.heads[i][2] if i >= 0 else '(先頭)'

    def chars(self, a, b):
        return sum(len(x) + 1 for x in self.lines[a - 1:b])


def outline(docs):
    for d in docs:
        print(f'## {d.name}（{len(d.lines)} 行、{d.chars(1, len(d.lines)):,} 字）')
        for i, (n, depth, title) in enumerate(d.heads):
            end = d.heads[i + 1][0] - 1 if i + 1 < len(d.heads) else len(d.lines)
            print(f'{n}-{end}\t{"  " * (depth - 1)}{title}\t{d.chars(n, end):,} 字')


def merge(nums):
    out = []
    for n in sorted(set(nums)):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def lookup(docs, ids):
    define, mention, related, names = defaultdict(list), defaultdict(list), defaultdict(dict), {}
    for d in docs:
        for n, line in enumerate(d.lines, 1):
            found = list(dict.fromkeys(ID.findall(line)))
            if not found:
                continue
            m = FIRST.match(line)
            own = m.group(1) if m else None
            if own:
                define[own].append((d, n))
                cell = [c.strip() for c in line.strip().strip('|').split('|')]
                if own not in names and len(cell) > 1 and not ID.search(cell[1]):
                    names[own] = cell[1][:40]
            for i in found:
                if i != own:
                    mention[i].append((d, n))
            if len(found) <= MAX_IDS_IN_ROW:
                for a in found:
                    for b in found:
                        if a != b:
                            related[a][b] = True
    for i in ids:
        print(f'## {i} {names.get(i, "")}')
        if i not in define and i not in mention:
            print('見つからない。ID の一部か機能の名前で、文書の全文を検索する。')
            continue
        for label, src in (('定義する行', define[i]), ('ほかに書かれた行', mention[i])):
            by = defaultdict(list)
            for d, n in src:
                by[(d, d.head_of(n))].append(n)
            for (d, title), nums in by.items():
                rng = merge(nums)
                print(f'{label}\t{d.name}:{",".join(f"{x}-{y}" for x, y in rng)}\t{title}\t{sum(d.chars(x, y) for x, y in rng):,} 字')
        rel = [r for r in related[i] if r not in ids]
        if rel:
            print(f'関係する ID（同じ行に書かれているもの {len(rel)} 個{"。先頭の " + str(MAX_RELATED) + " 個" if len(rel) > MAX_RELATED else ""}）')
            for r in rel[:MAX_RELATED]:
                where = ' '.join(f'{d.name}:{n}' for d, n in define[r][:3])
                print(f'  {r}\t{names.get(r, "")}\t{where}')


def main():
    docs = [Doc(f) for f in files()]
    if not docs:
        print('docs/ に要件定義書と設計書が無い。プロジェクトのルートで実行する', file=sys.stderr)
        return 1
    args = sys.argv[1:]
    if not args:
        outline(docs)
        return 0
    if args[0] != '--ids' or len(args) < 2:
        print(__doc__, file=sys.stderr)
        return 1
    lookup(docs, [x for x in re.split(r'[,\s]+', ' '.join(args[1:])) if x])
    return 0


if __name__ == '__main__':
    sys.exit(main())
