#!/usr/bin/env python3
"""
question_form.py — エージェントの応答（標準入力）に出ている問いが、選んで答えられる形かを機械的に確かめる

規則（shared/references/hearing-rules.md「質問の出し方」）:
  - すべての問いに案の表（列に「案」と「内容」）を付ける
  - 推奨は先頭の案に置き、「推奨」と書く
  - 最後の案は「その他」（外部連携の有無のように案が決まっている問いは「不明」）

使い方: python3 question_form.py --min-tables 4 < 応答
  案の表が --min-tables 個以上あり、すべての表で先頭の行に「推奨」、最後の行に「その他」があれば終了コード 0。
"""

import argparse
import re
import sys


# 最後の案として認める語。「ある / ない / 不明」のように、案が決まっている問いは「不明」で終わる
LAST_WORDS = ("その他", "不明", "分からない", "わからない", "自由に書く", "自由記述")


def tables(text):
    """「案」と「内容」の列を持つ Markdown の表ごとに、データ行の一覧を返す"""
    found = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        cells = [c.strip() for c in line.strip("|").split("|")] if line.startswith("|") else []
        # 問いの表は、先頭の列の見出しが「案」。決めた項目の表（先頭が「項目」）などは数えない
        if cells and cells[0] == "案" and any("内容" in c for c in cells[1:]) and i + 1 < len(lines) \
                and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append(lines[j].strip())
                j += 1
            found.append(rows)
            i = j
        else:
            i += 1
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-tables", type=int, default=1)
    args = ap.parse_args()
    found = tables(sys.stdin.read())
    problems = []
    if len(found) < args.min_tables:
        problems.append("案の表が %d 個（%d 個以上必要）" % (len(found), args.min_tables))
    for n, rows in enumerate(found, 1):
        if len(rows) < 2:
            problems.append("表 %d: 案が 2 つ未満" % n)
            continue
        if "推奨" not in rows[0]:
            problems.append("表 %d: 先頭の案に「推奨」が無い: %s" % (n, rows[0][:60]))
        if not any(word in rows[-1] for word in LAST_WORDS):
            problems.append("表 %d: 最後の案が「その他」（または「不明」）でない: %s" % (n, rows[-1][:60]))
    for p in problems:
        print(p)
    print("案の表 %d 個、問題 %d 件" % (len(found), len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
