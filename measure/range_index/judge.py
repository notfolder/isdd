#!/usr/bin/env python3
"""採点と分類（Opus 5.5、3 人の多数決）。使い方: judge.py ask --limit 10 | judge.py miss --limit 10（1 回の起動は 10 回以下、並行 4）

ask: 文書を引く質問の回答を、段 1 の評価 C と同じ依頼文で採点する。
miss: 索引なしの 3 回のうち 2 回以上で落ちた設計 ID を、変更要件定義書から必ず変わると言えるかで分ける。
"""
import argparse
import concurrent.futures as cf
import json
import re
import sys
from collections import Counter
from pathlib import Path

import run
from run import mat, run_c, RES

P_MISS = """あなたは設計のレビューをする人です。下に、確認の済んだ変更要件定義書と、変更の前の設計書にある設計要素の行を示します。
設計要素ごとに、変更要件定義書のとおりにするには、その行に書かれた内容を必ず変えるか消すことになるかを判定してください。
- "required": 変更要件定義書のとおりにすると、どんな作り方でも、その行の内容が正しくなくなる（変えるか消す必要がある）。
- "choice": 作り方によっては、その行を変えずに済む。または、変える必要があるかを変更要件定義書から判断できない。
ファイルやツールは使わず、下の内容だけで判定してください。出力は JSON の配列だけにしてください。形: [{{"id": "<設計 ID>", "verdict": "required", "reason": "<40 字以内>"}}, ...]

# 変更要件定義書

{req}

# 変更の前の設計要素の行

{rows}"""


def load(task):
    return [r for r in map(json.loads, (RES / task / 'runs.jsonl').read_text().splitlines()) if not r.get('error')]


def missed():
    out = {}
    for c in mat.CHANGES:
        n = Counter(i for r in load('design') if r['item'] == c and r['cond'] == 'none' for i in r['missed'])
        out[c] = sorted(i for i, k in n.items() if k >= 2)
    return out


def miss_one(c, j, ids):
    if run.stop.is_set():
        return
    d = mat.T / 'design' / c / 'docs'
    lines = (d / 'detail_design.md').read_text().splitlines()
    rows = []
    for i in ids:
        own = [x for x in lines if re.match(r'^\|\s*`?' + re.escape(i) + r'`?\s*\|', x)]
        rows.append(f'## {i}\n' + '\n'.join(own or [x for x in lines if i in x][:3]))
    jd = run.WORK / 'judge'
    jd.mkdir(exist_ok=True)
    out, err = run_c.claude(jd, P_MISS.format(req=(d / 'change_requirements.md').read_text(), rows='\n\n'.join(rows)), run_c.JUDGE_MODEL, '', 15)
    r = run_c.parse_stream(out)
    m = re.search(r'\[.*\]', r.get('result', ''), re.S)
    try:
        v = {x['id']: [x['verdict'], x.get('reason', '')] for x in json.loads(m.group(0))} if m else {}
    except (json.JSONDecodeError, KeyError, TypeError):
        v = {}
    e = err or r.get('error') or (None if set(ids) <= set(v) else '判定が足りない')
    if e == 'rate_limit':
        run.stop.set()
    with run.lock, open(RES / 'miss.jsonl', 'a') as f:
        f.write(json.dumps({'change': c, 'judge': j, 'verdict': v, 'error': e, 'cost_usd': r.get('cost_usd')}, ensure_ascii=False) + '\n')
    run.log(f'分類 {c} {j} {Counter(x[0] for x in v.values())} / {len(ids)} エラー={e}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['ask', 'miss'])
    ap.add_argument('--limit', type=int, default=10)
    a = ap.parse_args()
    assert a.limit <= 10
    if a.cmd == 'miss':
        p = RES / 'miss.jsonl'
        done = {(r['change'], r['judge']) for r in map(json.loads, p.read_text().splitlines()) if not r['error']} if p.exists() else set()
        ms = missed()
        jobs = [(miss_one, c, j, ms[c]) for j in (1, 2, 3) for c in mat.CHANGES if ms[c] and (c, j) not in done][:a.limit]
    else:
        run_c.RES, run_c.WORK = RES / 'ask', run.WORK
        p = RES / 'ask' / 'grades.jsonl'
        done = {(g['app'], g['rep'], g['judge']) for g in map(json.loads, p.read_text().splitlines()) if g['verdict'] and not g['error']} if p.exists() else set()
        jobs = [(run_c.grade_one, {'app': r['item'], 'cond': r['cond'], 'rep': r['rep'], 'answers': r['answers']}, j, 15)
                for r in load('ask') for j in (1, 2, 3) if (r['item'], r['rep'], j) not in done][:a.limit]
    with cf.ThreadPoolExecutor(4) as ex:
        for f in cf.as_completed([ex.submit(*j) for j in jobs]):
            f.result()
    print('呼び出し', len(jobs))
    return 2 if run.stop.is_set() or run_c.stop.is_set() else 0


if __name__ == '__main__':
    sys.exit(main())
