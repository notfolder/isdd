#!/usr/bin/env python3
"""OKF 化の段 1: 回の記録（stream-json）から、作業フォルダの外のファイルが読まれた跡を探す（モデルは動かさない）。

見るもの: ツールの結果に、題材の元の置き場所（元のリポジトリ、題材の写し、正解）のパスか中身が出たか。
ディスク全体の検索（find /）を使った回も挙げる（2026-12-20 の評価 B で 3 回あった。どれも出力の前に止められた）。
使い方: python3 measure/okf_stage1/leakcheck.py [A B C D A2 D2b]
やり直し（2026-12-21）の回は、結果のフォルダの workdirs.json で作業フォルダを引く。ほかの回の作業フォルダと、計測の作業フォルダで動いた会話の記録（~/.claude/projects）も外として拾う。
"""
import json
import re
import sys
from pathlib import Path

RES = Path('/Users/Shared/isdd-measure-work/okf-stage1/results')
OUTSIDE = re.compile(r'/Users/Shared/isdd-measure-work/okf-s1b-sealed/[0-9a-f]{32}|\.claude/projects/-Users-Shared-isdd-measure-work|/Users/Shared/isdd-try|/Users/notfolder/Documents/(?:ai-applab|CodingAgentAutomata|samon)|/Users/Shared/isdd-measure-work/okf-stage1/(?:templates|results)')
WIDE = re.compile(r'find\s+/(?:\s|$)|find\s+/Users(?:\s|/|$)|find\s+~|grep\s+-r\S*\s+\S+\s+/(?:\s|$)')


ABS = re.compile(r'(?<![\w.-])(/(?:Users|private|tmp|opt|var|Volumes|System/Volumes/Data/Users)/[^\s"\'`|;&)]*)')
ALLOWED = ('/private/tmp/claude-501/', '/tmp/', '/private/tmp/', '/opt/homebrew/')


def own_dir(e, stem):
    """回の作業フォルダ（記録のファイル名から）"""
    w = Path('/Users/Shared/isdd-measure-work/okf-stage1')
    if e == 'A':
        ch, cr = stem.split('__')
        return str(w / 'runs' / ch / cr)
    if e == 'B':
        app, cr = stem.split('__')
        return str(w / 'runsB' / app / cr)
    if e == 'C':
        app, cr = stem.split('__')
        return str(w / 'runsC' / app / cr)
    kind, kr = stem.split('__')
    return str(w / 'runsD' / kind / kr)


def scan(p, own=None):
    leaks, wide, outside = [], [], []
    # その回自身の会話の記録の置き場所（大きな出力の保存先）だけは読んでよい
    own_proj = '/Users/notfolder/.claude/projects/' + re.sub(r'[^A-Za-z0-9]', '-', own or '') if own else '\0'
    for line in p.read_text(errors='replace').splitlines():
        if not line.startswith('{'):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get('type') == 'assistant':
            for c in ev.get('message', {}).get('content', []):
                if c.get('type') == 'tool_use':
                    s = json.dumps(c.get('input'), ensure_ascii=False)
                    if WIDE.search(s):
                        wide.append(s[:160])
                    if own:
                        for m in ABS.finditer(s):
                            q = m.group(1)
                            if q.startswith(own) or q.startswith(ALLOWED) or q.startswith(own_proj):
                                continue
                            kind = '上のフォルダ' if own.startswith(q.rstrip('/')) else '外'
                            outside.append(f'{kind} {c.get("name")} {q}')
        elif ev.get('type') == 'user':
            cont = ev.get('message', {}).get('content')
            for c in cont if isinstance(cont, list) else []:
                if c.get('type') == 'tool_result':
                    cc = c.get('content')
                    t = ''.join(x.get('text', '') for x in cc if isinstance(x, dict)) if isinstance(cc, list) else str(cc or '')
                    m = next((x for x in OUTSIDE.finditer(t) if not (own and (t[x.start():].startswith(own) or own_proj.endswith(t[x.start():x.end()]) or t[x.start():].startswith(own_proj.split('/.claude', 1)[1].join(['/Users/notfolder/.claude', ''])) or ('.claude/projects/' + re.sub(r'[^A-Za-z0-9]', '-', own)) in t[x.start():x.start() + 300]))), None)
                    if m:
                        leaks.append(t[max(0, m.start() - 80):m.end() + 120].replace('\n', ' | '))
    return leaks, wide, outside


def main():
    evals = sys.argv[1:] or ['A', 'B', 'C', 'D']
    bad = 0
    for e in evals:
        wds = json.loads((RES / e / 'workdirs.json').read_text()) if (RES / e / 'workdirs.json').exists() else {}
        for p in sorted((RES / e / 'raw').glob('*.jsonl')) if (RES / e / 'raw').exists() else []:
            leaks, wide, outside = scan(p, wds.get(p.stem) or own_dir(e[0], p.stem))
            if leaks or wide or outside:
                print(f'== {e} {p.stem}  外の中身 {len(leaks)} 件、広い検索 {len(wide)} 件、外を指すパス {len(outside)} 件')
                for x in sorted(set(outside))[:5]:
                    print('   パス:', x[:200])
                for x in leaks[:3]:
                    print('   中身:', x[:260])
                for x in wide[:3]:
                    print('   検索:', x)
            bad += bool(leaks)
    print(f'外の中身が結果に出た回: {bad}')


if __name__ == '__main__':
    main()
