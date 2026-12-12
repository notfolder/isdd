#!/usr/bin/env python3
"""
Design Carryover Checker Script

目的:
  設計へ回す事項（design_carryover.md）を確かめます。要件の聞き取りでユーザーが答えた作り方を、
  設計の段階が設計書に入れたかを、表の「設計の場所」の列で確かめます
  （isdd-spec の spec-requirements.md「設計へ回す事項」、spec-design.md）。

表の形:
  | 番号 | 事項 | 出どころ（問いと回答） | 設計の場所 |
  「設計の場所」には設計 ID（DS-*）を書く。設計 ID が無い事項（手順、検査を置く所）は設計書の節の名前を書く。

使用方法:
  python3 design_carryover_checker.py <design_carryover.md>
      件数とファイルのリンクを出す（要件定義書の確認を求める応答に、出力の「設計へ回す事項:」の行を写す）。
  python3 design_carryover_checker.py <design_carryover.md> --design <設計書> [<設計書> ...]
      設計の完了の前に使う。「設計の場所」が空の行と、どの設計書にも無い設計 ID を問題にする。
      変更フローでは、変更設計書と正本の設計書の両方を渡す。
      設計 ID を書かず節の名前だけを書いた行は、一覧にして出す（実装後レビューが 1 行ずつコードで確かめる）。

ファイルが無いとき:
  設計へ回す事項が 1 件も無かった作業なので、「設計へ回す事項: 無し」と出して終わる（問題にしない）。

終了コード:
  0: 問題なし
  1: 1 件以上の問題あり
"""

import os
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

DS_ID = re.compile(r'DS-[A-Z]+-[A-Z0-9][A-Z0-9-]*')
PLACE_HEADER = '設計の場所'
ITEM_HEADER = '事項'


def file_link(path: Path) -> str:
    """ユーザーが押して開ける Markdown のリンク（[プロジェクトからのパス](絶対パス)）を返す"""
    absolute = os.path.abspath(str(path))
    cwd = os.getcwd()
    label = os.path.relpath(absolute, cwd) if absolute.startswith(cwd + os.sep) else str(path)
    target = absolute
    for ch, code in ((' ', '%20'), ('(', '%28'), (')', '%29'), ('<', '%3C'), ('>', '%3E')):
        target = target.replace(ch, code)
    return f"[{label}]({target})"


def split_cells(line: str) -> List[str]:
    """表の 1 行をセルに分ける（` で囲んだ中の | と \\| は区切りにしない）"""
    body = line.strip()
    if body.startswith('|'):
        body = body[1:]
    if body.endswith('|') and not body.endswith('\\|'):
        body = body[:-1]
    cells: List[str] = []
    current = ''
    in_code = False
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == '\\' and i + 1 < len(body) and body[i + 1] == '|':
            current += '|'
            i += 2
            continue
        if ch == '`':
            in_code = not in_code
        if ch == '|' and not in_code:
            cells.append(current.strip())
            current = ''
        else:
            current += ch
        i += 1
    cells.append(current.strip())
    return cells


def read_rows(path: Path) -> Tuple[Optional[List[str]], List[List[str]]]:
    """表の見出しの行と、中身の行を返す。「設計の場所」の列を持つ最初の表だけを読む"""
    header: Optional[List[str]] = None
    rows: List[List[str]] = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.lstrip().startswith('|'):
            if header is not None and rows:
                break
            continue
        cells = split_cells(line)
        if header is None:
            if any(PLACE_HEADER in c for c in cells):
                header = cells
            continue
        if all(re.fullmatch(r':?-{3,}:?', c) for c in cells if c):
            continue
        rows.append(cells)
    return header, rows


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0].startswith('--'):
        print("使用方法: python3 design_carryover_checker.py <design_carryover.md> [--design <設計書> ...]")
        return 1
    carryover = Path(args[0])
    designs: List[Path] = []
    if '--design' in args:
        designs = [Path(a) for a in args[args.index('--design') + 1:] if not a.startswith('--')]
        if not designs:
            print("✗ --design のあとに設計書のパスがありません")
            return 1

    print("Design Carryover Checker\n" + "=" * 50)
    if not carryover.exists():
        print("設計へ回す事項: 無し")
        print(f"（{carryover} がありません。要件の聞き取りで作り方の回答が無かったときは、このままでよい）")
        return 0

    header, rows = read_rows(carryover)
    if header is None:
        print(f"✗ 表の見出しに「{PLACE_HEADER}」の列がありません: {carryover}"
              "（列は「番号・事項・出どころ（問いと回答）・設計の場所」）")
        return 1
    place_col = next(i for i, c in enumerate(header) if PLACE_HEADER in c)
    item_col = next((i for i, c in enumerate(header) if c.startswith(ITEM_HEADER)), 1 if len(header) > 1 else 0)

    print(f"設計へ回す事項: {len(rows)} 件 {file_link(carryover)}")
    if not designs:
        return 0

    design_text = ''
    issues: List[str] = []
    for d in designs:
        if not d.exists():
            issues.append(f"✗ 設計書が読めません: {d}")
            continue
        design_text += d.read_text(encoding='utf-8') + '\n'
    known_ids = set(DS_ID.findall(design_text))

    section_only: List[str] = []
    for n, cells in enumerate(rows, 1):
        number = cells[0] if cells and cells[0] else str(n)
        item = cells[item_col] if item_col < len(cells) else ''
        place = cells[place_col] if place_col < len(cells) else ''
        label = f"{number}（{item[:30]}）"
        if not place:
            issues.append(
                f"✗ 設計の場所が空: {label}。設計書にこの事項を書き、「設計の場所」に設計 ID を書く"
                "（設計 ID が無い事項は、設計書の節の名前を書く）"
            )
            continue
        ids = DS_ID.findall(place)
        if not ids:
            section_only.append(f"{label}: {place}")
            continue
        for ds in ids:
            if ds not in known_ids:
                issues.append(
                    f"✗ 設計書に無い設計 ID: {label} の {ds}。設計書に書いた設計 ID に直すか、設計書に設計要素を足す"
                )

    if section_only:
        print(f"節の名前だけの行: {len(section_only)} 件（対応表で追えないので、実装後レビューで 1 行ずつコードにあるかを確かめる）")
        for s in section_only:
            print(f"  - {s}")
    print()
    print("結果レポート")
    print("-" * 50)
    if issues:
        print(f"✗ {len(issues)} 件の問題が検出されました:\n")
        for i, issue in enumerate(issues, 1):
            print(f"{i}. {issue}")
        return 1
    print(f"✓ 設計へ回す事項 {len(rows)} 件は、すべて設計の場所が書いてあります")
    return 0


if __name__ == "__main__":
    sys.exit(main())
