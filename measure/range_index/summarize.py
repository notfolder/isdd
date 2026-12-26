#!/usr/bin/env python3
"""結果のまとめ（モデルは動かさない）。索引なしのうち、req・impl・ask は段 1 の有効な回を使う。"""
import json
import statistics as st
from collections import Counter, defaultdict

import run
from run import RES, mat, run_a

OLD = mat.OLD / 'results'


def load(p):
    return [r for r in map(json.loads, p.read_text().splitlines()) if not r.get('error')] if p.exists() else []


def cost(name, none, index, item=lambda r: r['item']):
    f = lambda v, k: st.mean(r.get(k) or 0 for r in v)
    a, b = f(none, 'cost_usd'), f(index, 'cost_usd')
    print(f'{name}: 回 {len(none)}/{len(index)} 費用 {a:.3f} → {b:.3f}（{(b / a - 1) * 100:+.0f}%） '
          f'字の中央値 {st.median(r["read_chars"] for r in none):,.0f} → {st.median(r["read_chars"] for r in index):,.0f} '
          f'時間の中央値 {st.median(r["wall_sec"] for r in none):.0f} → {st.median(r["wall_sec"] for r in index):.0f} 秒')
    for i in sorted({item(r) for r in index}):
        x, y = [r for r in none if item(r) == i], [r for r in index if item(r) == i]
        print(f'   {i}: 費用 {f(x, "cost_usd"):.3f} → {f(y, "cost_usd"):.3f}  個別 {[round(r["cost_usd"], 3) for r in x]} → {[round(r["cost_usd"], 3) for r in y]}')


def split(rows):
    return [r for r in rows if r['cond'] == 'none'], [r for r in rows if r['cond'] == 'index']


def by_item(name, none, index, key):
    d = []
    for i in sorted({r['item'] for r in index}):
        x, y = [r[key] for r in none if r['item'] == i], [r[key] for r in index if r['item'] == i]
        d.append(st.mean(y) - st.mean(x))
        print(f'   {i}: {name} {st.mean(x):.3f} → {st.mean(y):.3f}  個別 {x} → {y}')
    print(f'   題材ごとの平均: {name} {st.mean(st.mean(r[key] for r in none if r["item"] == i) for i in {r["item"] for r in index}):.3f}'
          f' → {st.mean(st.mean(r[key] for r in index if r["item"] == i) for i in {r["item"] for r in index}):.3f}')


def old_req():
    out = []
    sealed = {}
    for b in ('A', 'A2'):
        wds = json.loads((OLD / b / 'workdirs.json').read_text()) if (OLD / b / 'workdirs.json').exists() else {}
        for r in load(OLD / b / 'runs.jsonl'):
            if r['cond'] != 'single' or r['change'] not in mat.CHANGES:
                continue
            stem = f'{r["change"]}__single-r{r["rep"]}'
            wd = wds.get(stem) or str(mat.OLD / 'runs' / r['change'] / f'single-r{r["rep"]}')
            ans = open(wd + '/ANSWER.md').read()
            s = run.score_ids(r['change'], ans, 'RQ-')
            assert s['hit'] == r['hit_req'], (stem, s['hit'], r['hit_req'])
            out.append({**r, **s, 'item': r['change']})
    return out


def main():
    a, b = split(load(RES / 'design' / 'runs.jsonl'))
    cost('変更設計', a, b); by_item('再現率', a, b, 'recall'); by_item('適合率', a, b, 'precision')
    a, b = split(load(RES / 'bug' / 'runs.jsonl'))
    cost('不具合', a, b)
    for v in (a, b):
        print('   要件', sum(r['req_ok'] for r in v), 'ファイル', sum(r['file_ok'] for r in v), '/', len(v))
    a, b = split(load(RES / 'review' / 'runs.jsonl'))
    cost('レビュー', a, b)
    for v in (a, b):
        print('   見つけた', sum(r['found'] for r in v), '/', sum(r['planted'] for r in v), '行', [r['rows'] for r in v], '食い違いの無いファイルの行', [r['rows_on_decoys'] for r in v])
    a, b = old_req(), load(RES / 'req' / 'runs.jsonl')
    cost('変更要件', a, b); by_item('再現率', a, b, 'recall')
    a = [{**r, 'item': r['app']} for r in load(OLD / 'B' / 'runs.jsonl') if r['cond'] == 'single']
    b = load(RES / 'impl' / 'runs.jsonl')
    cost('実装', a, b)
    for v in (a, b):
        print('   隠したテスト', sum(r['hidden_pass'] for r in v), '/', sum(r['hidden_total'] for r in v), Counter((r['item'], r['hidden_pass']) for r in v))
    last = {(r['app'], r['cond'], r['rep']): r for r in load(OLD / 'C' / 'answers.jsonl')}
    a = [{**r, 'item': r['app']} for k, r in last.items() if k[1] == 'single']
    b = load(RES / 'ask' / 'runs.jsonl')
    cost('質問', a, b)
    for name, p, cond in (('索引なし', OLD / 'C' / 'grades.jsonl', 'single'), ('索引あり', RES / 'ask' / 'grades.jsonl', 'index')):
        g = defaultdict(dict)
        for x in load(p):
            if x['cond'] == cond and x['verdict']:
                g[(x['app'], x['rep'])][x['judge']] = x['verdict']
        tot = Counter(); n = 0; bad = Counter()
        for (app, rep), js in g.items():
            assert len(js) == 3, (app, rep, len(js))
            for q in run.questions(app):
                ok = sum(bool(j.get(q['id'])) for j in js.values()) >= 2
                tot[app] += ok; n += 1
                if not ok:
                    bad[q['id']] += 1
        print('  ', name, sum(tot.values()), '/', n, dict(tot), '落ちた問い', dict(bad))
    p = RES / 'miss.jsonl'
    if p.exists():
        g = defaultdict(list)
        for x in load(p):
            g[x['change']].append(x['verdict'])
        T = M = R = 0
        for c in mat.CHANGES:
            t = len({i for i in json.loads((mat.EVA / c / 'truth.json').read_text())['truth_ds']})
            ids = sorted({i for v in g[c] for i in v})
            req = [i for i in ids if sum(v.get(i, [''])[0] == 'required' for v in g[c]) >= 2]
            T += t; M += len(ids); R += len(req)
            print(f'   見落とし {c}: 正解 {t}、2 回以上落ちた {len(ids)}、必ず変わる {len(req)}（{len(req) / t:.1%}） {req}')
        print(f'   見落としの合計: {M}/{T}、必ず変わる {R}/{T} = {R / T:.1%}')


if __name__ == '__main__':
    main()
