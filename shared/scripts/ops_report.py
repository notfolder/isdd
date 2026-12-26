#!/usr/bin/env python3
"""isdd-operations の報告（report.md）のひな形を作り、書き終えた報告の形を確かめる。

使い方（プロジェクトのルートで実行する）:
  python3 ops_report.py init --dir .history/[YYYYMMDD]-ops-[概要]
      履歴のフォルダに report.md のひな形を書く。既にあれば書き換えない。
  python3 ops_report.py finish --dir .history/[YYYYMMDD]-ops-[概要]
      report.md の形を確かめる。合っていれば、応答の最後にそのまま出す文を出力する。
      合っていなければ、直す所を出力して終了コード 1 で止まる。

確かめるのは形だけ（見出しの順番、空の節、分かったことの基準の列、手順書のファイル、isdd-spec へ渡す依頼文の有無）。
書いてある中身が正しいかは確かめない。Python 3.9 以上、標準ライブラリだけで動く。
"""

import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

TITLE = '運用の報告'
SECTIONS = ['依頼ときっかけ', '分かったこと', '仮説', '要件とコードの場所', '次にすること', '手順書', '未確認のこと', '記録']
PLACEHOLDER = '（ここに書く'
BEGIN = '----- ここから -----'
END = '----- ここまで -----'

TEMPLATE = '''## 運用の報告

### 依頼ときっかけ
（ここに書く: 依頼を 1 文で。きっかけ: 出来事 / 定期 / 変更 / 依頼。対象: 7 つのどれか）

### 分かったこと
（ここに書く: 記録で確かめた事実だけを書く。確かめていない見立ては「仮説」に書く。基準の列には、良し悪しを決める値と、それが書いてある要件 ID か設計書の節を書く。どちらにも無ければ「基準が無い」と書き、良し悪しを書かない）

| 番号 | 分かったこと | 基準（要件 ID か設計書の節） | 根拠にした記録（`evidence/` のファイルと行） |
|---|---|---|---|

### 仮説
（ここに書く: 記録を読んで確かめていない原因は、ここに確かめ方と一緒に書く。無ければ「無し」）

| 番号 | 仮説 | 証拠 | 確かめ方 | 確かさ（高・中・低） |
|---|---|---|---|---|

### 要件とコードの場所
（ここに書く: 表の行。基準が要件にも設計にも無い項目は「基準が無い」と書く）

| 期待される動きを定めた要件 ID | 設計 ID | コードの場所（ファイルと関数） | 今の動き |
|---|---|---|---|

### 次にすること
（ここに書く: 表の行。利用者が選ぶことがあれば、表の下に「案 / 内容 / 影響」の表を、推奨を先頭にして書く。isdd-spec へ渡す行があれば、表の下に、そのまま渡せる依頼文をコードブロックで書く）

| 番号 | 種類（実装の不具合 / 要件の誤り / 要件の欠け / 運用の作業） | 渡し先 | すること |
|---|---|---|---|

### 手順書
（ここに書く: 作った手順書のファイルを、絶対パスの Markdown のリンクで。作っていなければ「作っていない」。作ったときは、下の 3 行を残す。作っていなければ、3 行を消す）
- 検証環境で、人が「適用する → 切り戻す → もう一度適用する」の順に実行し、実行記録と時刻を書き込む。
- 1 回目（適用と切り戻し）が済んだファイルを渡してもらえれば、2 回目の手順書を作る。
- 本番用の手順書は、検証の 2 回目が済んだファイルから `next --to 本番` で作る。本番でも、実行するのは人。

### 未確認のこと
（ここに書く: 確かめられなかったことと、確かめるのに要るもの。無ければ「無し」）

### 記録
（ここに書く: この report.md のパス）
'''


def fail(lines: List[str]) -> None:
    print('✗ 報告の形が合っていない。次を直してから、もう一度 finish を実行する。')
    for line in lines:
        print('- ' + line)
    sys.exit(1)


def option(args: List[str], name: str) -> Optional[str]:
    if name in args and args.index(name) + 1 < len(args):
        return args[args.index(name) + 1]
    return None


def split_sections(text: str) -> Tuple[List[str], List[Tuple[str, str]]]:
    """見出しの名前の一覧と、(見出し, 本文) の一覧を返す。コードブロックの中の # は見出しにしない"""
    names: List[str] = []
    bodies: List[Tuple[str, List[str]]] = []
    fence = False
    for line in text.splitlines():
        if line.lstrip().startswith('```'):
            fence = not fence
        found = None if fence else re.match(r'^#{1,6}\s*(.+?)\s*$', line)
        if found:
            names.append(found.group(1))
            bodies.append((found.group(1), []))
        elif bodies:
            bodies[-1][1].append(line)
    return names, [(name, '\n'.join(body).strip()) for name, body in bodies]


def basis_problems(body: str) -> List[str]:
    """「分かったこと」の表に基準の列があり、どの行も埋まっているか"""
    rows = [[cell.strip() for cell in line.strip().strip('|').split('|')]
            for line in body.splitlines() if line.startswith('|')]
    if len(rows) < 3:
        return []
    column = next((i for i, name in enumerate(rows[0]) if name.startswith('基準')), None)
    if column is None:
        return ['「分かったこと」の表に「基準（要件 ID か設計書の節）」の列が無い。ひな形の列に戻す']
    empty = [row[0] for row in rows[2:] if column >= len(row) or not row[column].strip(' -—―ー')]
    if empty:
        return ['「分かったこと」の表の %s 番の「基準」が空。良し悪しを決める値と、それが書いてある要件 ID か設計書の節を書く。'
                '要件にも設計にも無ければ「基準が無い」と書き、分かったことの列から良し悪しの判定を消す' % '、'.join(empty)]
    return []


def problems(folder: Path, text: str) -> List[str]:
    found: List[str] = []
    names, bodies = split_sections(text)
    wanted = [TITLE] + SECTIONS
    if names != wanted:
        found.append('見出しを、次の名前と順番だけにする（足さない、消さない、言い換えない、後ろに語を足さない）: '
                     + '、'.join(wanted) + '。いまの見出し: ' + '、'.join(names))
        return found
    body = dict(bodies)
    for name in SECTIONS:
        if PLACEHOLDER in body[name]:
            found.append('「%s」に、ひな形の「（ここに書く: …）」の行が残っている。中身を書いて、その行を消す' % name)
        elif not body[name].strip():
            found.append('「%s」が空。該当が無ければ「無し」と書く' % name)
    for name in ('分かったこと', '仮説', '要件とコードの場所', '次にすること'):
        rows = [line for line in body[name].splitlines() if line.startswith('|')]
        if len(rows) < 3 and '無し' not in body[name]:
            found.append('「%s」の表に行が無い。行を書くか、該当が無ければ「無し」と書く' % name)
    found.extend(basis_problems(body['分かったこと']))
    todo = body['次にすること']
    if re.search(r'isdd-spec', todo) and '```' not in todo:
        found.append('「次にすること」に isdd-spec へ渡す行があるのに、そのまま渡せる依頼文のコードブロックが無い。表の下に書く')
    runbook = folder / 'runbook.json'
    sheets = sorted(folder.glob('runbook-*.xlsx'))
    if runbook.is_file() and not sheets:
        found.append('runbook.json があるのに、手順書の Excel（runbook-staging-1.xlsx）が無い。ops_runbook.py の check と build を実行する')
    if sheets:
        for sheet in sheets:
            if sheet.name not in body['手順書']:
                found.append('「手順書」に %s のリンクが無い' % sheet.name)
        if 'もう一度適用する' not in body['手順書']:
            found.append('「手順書」に、ひな形の 3 行（検証で 適用する → 切り戻す → もう一度適用する、ほか）が無い')
    elif '作っていない' not in body['手順書']:
        found.append('手順書のファイルが無いので、「手順書」には「作っていない」と書く')
    return found


def cmd_init(args: List[str]) -> None:
    where = option(args, '--dir')
    if not where:
        print('✗ --dir に履歴のフォルダ（.history/[YYYYMMDD]-ops-[概要]）を指定する')
        sys.exit(2)
    folder = Path(where)
    folder.mkdir(parents=True, exist_ok=True)
    report = folder / 'report.md'
    if report.exists():
        print('report.md は既にある（書き換えていない）: %s' % report)
    else:
        report.write_text(TEMPLATE, encoding='utf-8')
        print('report.md のひな形を書いた: %s' % report)
    print('次にすること: 調べながら、このファイルの「（ここに書く: …）」の行を中身に置き換える。見出しは変えない。')
    print('書き終えたら、python3 ops_report.py finish --dir %s を実行し、出力のとおりに最後の応答を出す。' % where)


def cmd_finish(args: List[str]) -> None:
    where = option(args, '--dir')
    if not where:
        print('✗ --dir に履歴のフォルダ（.history/[YYYYMMDD]-ops-[概要]）を指定する')
        sys.exit(2)
    folder = Path(where)
    report = folder / 'report.md'
    if not report.is_file():
        fail(['%s が無い。先に python3 ops_report.py init --dir %s を実行する' % (report, where)])
    text = report.read_text(encoding='utf-8', errors='replace')
    found = problems(folder, text)
    if found:
        fail(found)
    print('✓ 報告の形は合っている（中身が正しいかは確かめていない）。')
    print('最後の応答には、下の「%s」の次の行から「%s」の前の行までを、1 字も変えずにそのまま出す。' % (BEGIN, END))
    print('要約しない。見出しを足さない・消さない・言い換えない。この前後に別の報告やまとめを書かない。')
    print(BEGIN)
    print(text.strip())
    print(END)


def main(argv: List[str]) -> None:
    if len(argv) >= 2 and argv[1] == 'init':
        cmd_init(argv[2:])
    elif len(argv) >= 2 and argv[1] == 'finish':
        cmd_finish(argv[2:])
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == '__main__':
    main(sys.argv)
