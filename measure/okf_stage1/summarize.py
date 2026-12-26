#!/usr/bin/env python3
"""OKF 化の段 1 の結果を条件ごとにまとめる（モデルは動かさない）。

使い方: python3 measure/okf_stage1/summarize.py a|b|c|d
結果は /Users/Shared/isdd-measure-work/okf-stage1/results/<評価>/ の jsonl から読む。エラーの付いた回は母数から外し、数を出す。
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

RES = Path('/Users/Shared/isdd-measure-work/okf-stage1/results')
QDIR = Path('/Users/Shared/isdd-try/okf-20261219/evalC')
ORDER = ['single', 'split-index', 'split-list', 'split-list-ex', 'single-list', 'nodocs']
NAME = {'single': '1 ファイルのまま', 'split-index': '分けて目次だけ', 'split-list': '分けて読む一覧', 'split-list-ex': '分けて読む一覧＋例',
        'single-list': '1 ファイルのまま読む一覧', 'nodocs': '文書なし'}


def load(p):
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs)) if xs else None


def tokens(r):
    u = r.get('usage') or {}
    return sum(u.get(k, 0) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens'))


def a():
    rows = load(RES / 'A' / 'runs.jsonl')
    # 同じ回を回し直した場合は最後の記録を使う
    last = {}
    for r in rows:
        last[(r['change'], r['cond'], r['rep'])] = r
    rows = list(last.values())
    bad = [r for r in rows if r.get('error')]
    ok = [r for r in rows if not r.get('error')]
    by = defaultdict(list)
    for r in ok:
        by[r['cond']].append(r)
    print(f'回: {len(rows)}（エラーで外した {len(bad)}）')
    print('| 条件 | 回 | 再現率の平均 | 適合率の平均 | 関係の列を除く再現率 | 要件の再現率 | 設計の再現率 | 読んだ字数の中央値 | 費用の平均（ドル） | 時間の中央値（秒） | 読む一覧を使った回 |')
    print('|---|---|---|---|---|---|---|---|---|---|---|')
    for c in ORDER:
        v = by.get(c)
        if not v:
            continue
        print(f'| {NAME[c]} | {len(v)} | {mean([r["recall"] for r in v])} | {mean([r["precision"] for r in v])} | {mean([r.get("recall_text") for r in v])} | '
              f'{mean([r["hit_req"] / r["truth_req"] if r["truth_req"] else None for r in v])} | {mean([r["hit_ds"] / r["truth_ds"] if r["truth_ds"] else None for r in v])} | '
              f'{med([r["read_chars"] for r in v]):,} | {mean([r.get("cost_usd") for r in v])} | {med([r["wall_sec"] for r in v])} | {sum(1 for r in v if r.get("readlist_runs"))} |')
    print()
    print('変更ごとの再現率の平均（条件の順は上と同じ）')
    ch = sorted({r['change'] for r in ok})
    print('| 変更 | 正解の数 | ' + ' | '.join(NAME[c] for c in ORDER if c in by) + ' |')
    print('|---|---|' + '---|' * len([c for c in ORDER if c in by]))
    for x in ch:
        n = next(r['truth'] for r in ok if r['change'] == x)
        cells = [mean([r['recall'] for r in by[c] if r['change'] == x]) for c in ORDER if c in by]
        print(f'| {x} | {n} | ' + ' | '.join(str(v) for v in cells) + ' |')


def b():
    rows = load(RES / 'B' / 'runs.jsonl')
    last = {}
    for r in rows:
        last[(r['app'], r['cond'], r['rep'])] = r
    rows = list(last.values())
    bad = [r for r in rows if r.get('error')]
    ok = [r for r in rows if not r.get('error')]
    print(f'回: {len(rows)}（エラーで外した {len(bad)}: {[(r["app"], r["cond"], r["rep"], r["error"]) for r in bad]}）')
    print('| アプリ | 条件 | 回 | 隠したテストの合格（合計） | 合格の割合 | 全部通った回 | ほかのテストの合格 | 読むべき ID を見た割合 | 費用の平均（ドル） | 時間の中央値（秒） |')
    print('|---|---|---|---|---|---|---|---|---|---|')
    for app in ('ai-applab', 'CodingAgentAutomata'):
        for c in ORDER:
            v = [r for r in ok if r['app'] == app and r['cond'] == c]
            if not v:
                continue
            hp, ht = sum(r['hidden_pass'] for r in v), sum(r['hidden_total'] for r in v)
            op, ot = sum(r['others_pass'] for r in v), sum(r['others_total'] for r in v)
            print(f'| {app} | {NAME[c]} | {len(v)} | {hp}/{ht} | {round(hp / ht, 3) if ht else None} | {sum(1 for r in v if r["hidden_pass"] == r["hidden_total"])} | '
                  f'{op}/{ot} | {mean([r["must_read_seen"] / r["must_read"] for r in v])} | {mean([r.get("cost_usd") for r in v])} | {med([r["wall_sec"] for r in v])} |')
    print()
    print('関数ごとの合格（条件ごとの合計）')
    funcs = sorted({k for r in ok for k in r.get('per_function', {})})
    conds = [c for c in ORDER if any(r['cond'] == c for r in ok)]
    print('| 関数 | ' + ' | '.join(NAME[c] for c in conds) + ' |')
    print('|---|' + '---|' * len(conds))
    for f in funcs:
        cells = []
        for c in conds:
            v = [r['per_function'][f] for r in ok if r['cond'] == c and f in r.get('per_function', {})]
            cells.append(f'{sum(x["pass"] for x in v)}/{sum(x["total"] for x in v)}' if v else '')
        print(f'| {f} | ' + ' | '.join(cells) + ' |')


def c():
    ans = load(RES / 'C' / 'answers.jsonl')
    last = {}
    for r in ans:
        last[(r['app'], r['cond'], r['rep'])] = r
    ans = {k: v for k, v in last.items() if not v.get('error')}
    grades = defaultdict(dict)
    for g in load(RES / 'C' / 'grades.jsonl'):
        if g['verdict'] and not g.get('error'):
            grades[(g['app'], g['cond'], g['rep'])][g['judge']] = g['verdict']
    qs = {}
    for app in ('ai-applab', 'CodingAgentAutomata', 'samon'):
        p = QDIR / f'questions-{app}.json'
        if p.exists():
            for q in json.loads(p.read_text()):
                qs[q['id']] = q
    tot = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    incomplete = []
    for k, r in ans.items():
        js = grades.get(k, {})
        if len(js) < 3:
            incomplete.append((k, len(js)))
            continue
        app_q = [q for q in qs.values() if q['id'].split('-')[0] == {'ai-applab': 'applab', 'CodingAgentAutomata': 'caa', 'samon': 'samon'}[k[0]]]
        for q in app_q:
            votes = sum(1 for j in js.values() if j.get(q['id']))
            correct = votes >= 2
            for key in (q['kind'], 'all'):
                tot[(k[1])][key][0] += correct
                tot[(k[1])][key][1] += 1
            tot[(k[1], k[0])]['all'][0] += correct
            tot[(k[1], k[0])]['all'][1] += 1
            if q['kind'] == 'reason':
                tot[(k[1], k[0])]['reason'][0] += correct
                tot[(k[1], k[0])]['reason'][1] += 1
    print(f'回答: {len(ans)}、3 人の採点が揃っていない回: {incomplete}')
    print('| 条件 | 理由 | 数値 | 作らないと決めたこと | 全体 |')
    print('|---|---|---|---|---|')
    for cnd in ORDER:
        if cnd not in tot:
            continue
        t = tot[cnd]
        print(f'| {NAME[cnd]} | ' + ' | '.join(f'{t[x][0]}/{t[x][1]}' for x in ('reason', 'number', 'excluded', 'all')) + ' |')
    print()
    print('| 条件 | アプリ | 理由 | 全体 |')
    print('|---|---|---|---|')
    for cnd in ORDER:
        for app in ('ai-applab', 'CodingAgentAutomata', 'samon'):
            t = tot.get((cnd, app))
            if t:
                print(f'| {NAME[cnd]} | {app} | {t["reason"][0]}/{t["reason"][1]} | {t["all"][0]}/{t["all"][1]} |')
    read = defaultdict(list)
    for k, r in ans.items():
        read[k[1]].append(r['read_chars'])
    print()
    print('読んだ字数の中央値: ' + '、'.join(f'{NAME[c]} {med(read[c]):,}' for c in ORDER if read.get(c)))


def d():
    rows = load(RES / 'D' / 'runs.jsonl')
    for r in rows:
        keys = {'d1': ['found_strict', 'found_all', 'rel_recall', 'rel_precision'], 'd2': ['dep_recall', 'dep_precision', 'dep_hit', 'dep_need', 'contract_ok', 'contract_elements', 'ds_cf'],
                'd3': ['rules', 'rules_with_uses', 'elements_with_uses', 'pairs']}[r['kind']]
        print(r['kind'], r['key'], r['rep'], r.get('error'), {k: r.get(k) for k in keys}, r.get('score_error', ''))


if __name__ == '__main__':
    {'a': a, 'b': b, 'c': c, 'd': d}[sys.argv[1]]()
