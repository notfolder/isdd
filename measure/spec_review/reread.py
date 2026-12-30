"""直す前と後の文を別の AI が読んで差し戻す手順の試し。
python3 reread.py make            材料 out/reread/1.md・2.md と答え key.json を作る（モデルは動かさない）
python3 reread.py run H1 H2 O1    1 回につき材料 2 つを別々の会話で読ませる。H は Haiku 5.5、O は Opus 5.5
python3 reread.py grade H1 ...    採点
"""
import json, random, re, sys, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import level_grade as g
H = Path(__file__).resolve().parent
OUT = H / 'out/reread'
PRIVATE = Path('/Users/Shared/isdd-private/spec_review')
COPIES = {1402: '差し戻す', 8102: '差し戻す', 8765: '差し戻す', 9331: '通す', 9332: '通す'}  # 利用者が確認済みの正解。T8 が残した行
FILL = {'F41': 6, 'F42': 6, 'T7': 6, 'T8': 6}  # 正解の無い直し。採点に数えない
SKIP = {'graph': {25, 413, 431}, 'samon': {544, 592, 1010}}  # どちらとも言えるとして、正解に入れなかった行


def docs(run):
    g.use(run)
    d = json.loads((H / 'out' / f'{run}.json').read_text())
    return d, g.lines(d['docs']['requirements.md'], d['docs']['detail_design.md'])['R'], *[(g.B / f).read_text().split('\n') for f in ('requirements.md', 'detail_design.md')]


def moved(d, n, design):
    out = []
    for l in d['files']['level.md'].split('\n'):
        c = [x.strip() for x in re.split(r'(?<!\\)\|', l.strip())[1:-1]]
        if len(c) == 5 and c[0] == f'R{n}' and c[2] in ('1', '4'):
            to = re.sub(r'（境目ではない[^（）]*）', '', c[4])
            t = re.sub(r'^足す(（.*?）)?: ?[^:]*: ?', '', to) if to.startswith('足す') else ' / '.join(design[int(x) - 1] for x in re.findall(r'D(\d+)', to))
            if t and t not in out:
                out.append(t)
    return out


def pair(run, n):
    d, t, a, design = docs(run)
    assert t.get(n) and a[n - 1] != t[n], (run, n)
    return f'直す前:\n{a[n - 1].strip()}\n\n直したあと:\n{t[n].strip()}\n\n設計書へ移した文:\n' + ('\n'.join(f'- {x}' for x in moved(d, n, design)) or '（無い）') + '\n'


def make():
    rnd, items = random.Random(20261230), []
    truth = {'graph': json.loads((H / 'reread_truth_graph.json').read_text()), 'samon': json.loads((PRIVATE / 'reread_truth_samon.json').read_text())}
    assert all('確認済み' in v['status'] for v in truth.values())
    for k, v in truth.items():
        for x in v['items']:
            items.append({'id': f'{k}{"差" if x["want"] == "差し戻す" else "通"}{x["id"]}', 'line': (k, x['line']), 'want': x['want'], 'text': pair(x['run'], x['line'])})
    d, _, _, design = docs('T8')
    home = next(re.sub(r'^.*種類と値: ', '', l.strip(' |')) for l in d['files']['level.md'].split('\n') if l.startswith('| R612 |') and '紫陽花が' in l)
    for n, want in COPIES.items():
        items.append({'id': f'写し{n}', 'line': ('設計', n), 'want': want, 'text': f'設計書に残した行:\n{design[n - 1].strip()}\n\n値を決めている行:\n{home}\n'})
    used = {x['line'] for x in items}
    for run, count in FILL.items():
        k = 'graph' if run[0] == 'F' else 'samon'
        _, t, a, _ = docs(run)
        can = [n for n in t if t[n] and t[n] != a[n - 1] and (k, n) not in used and n not in SKIP[k]]
        for n in sorted(rnd.sample(can, count)):
            used.add((k, n))
            items.append({'id': f'参考{run}-{n}', 'line': (k, n), 'want': None, 'text': pair(run, n)})
    # 同じ行の 2 通りの直しが 1 つの材料に並ばないように分ける
    books, groups = ([], []), {}
    for x in items:
        groups.setdefault((x['want'], x['id'][:2]), []).append(x)
    for v in groups.values():
        rnd.shuffle(v)
        for x in v:
            b = sorted((0, 1), key=lambda i: (any(y['line'] == x['line'] for y in books[i]), len([y for y in books[i] if y['want'] == x['want']]), len(books[i])))
            books[b[0]].append(x)
    OUT.mkdir(parents=True, exist_ok=True)
    key = {}
    for i, b in enumerate(books, 1):
        rnd.shuffle(b)
        assert len({x['line'] for x in b}) == len(b)
        (OUT / f'{i}.md').write_text(f'# 確かめる組（{len(b)} 組）\n\n' + '\n'.join(f'## K{n:02}\n\n{x["text"]}' for n, x in enumerate(b, 1)))
        key[i] = {f'K{n:02}': [x['id'], x['want']] for n, x in enumerate(b, 1)}
    (OUT / 'key.json').write_text(json.dumps(key, ensure_ascii=False, indent=1))
    for i, b in enumerate(books, 1):
        print(i, '組', len(b), {w: sum(x['want'] == w for x in b) for w in ('差し戻す', '通す', None)}, '字', len((OUT / f'{i}.md').read_text()))


def judged(text):
    return {m[1]: (m[2], m[3].strip()) for m in re.finditer(r'^\|\s*(K\d+)\s*\|\s*(通す|差し戻す)\s*\|(.*?)\|?\s*$', text, re.M)}


def grade(texts):
    key = json.loads((OUT / 'key.json').read_text())
    r = {k: [0, 0, []] for k in ('直しを差し戻す', '直しを通す', '写しを差し戻す', '写しを通す')}
    ref, none = [], []
    for i, k in key.items():
        j = judged(texts[i])
        for n, (name, want) in k.items():
            got = j.get(n, ('書いていない', ''))
            if got[0] == '書いていない':
                none.append(name)
            if want is None:
                ref += [f'{name}: {got[1]}'] if got[0] == '差し戻す' else []
                continue
            c = r[('写し' if name.startswith('写し') else '直し') + 'を' + want]
            c[1] += 1
            c[0] += got[0] == want
            c[2] += [] if got[0] == want else [f'{name}（{got[0]}）']
    return r, ref, none


def main():
    cmd, names = sys.argv[1], sys.argv[2:]
    if cmd == 'make':
        return make()
    if cmd == 'grade':
        for n in names:
            d = json.loads((OUT / f'{n}.json').read_text())
            r, ref, none = grade({i: x['answer'] for i, x in d.items()})
            print(n, {k: f'{a}/{b}' for k, (a, b, _) in r.items()}, '費用', round(sum(x['ask']['cost'] or 0 for x in d.values()), 2), '\n   外れ', [y for v in r.values() for y in v[2]], '\n   書いていない', none, '\n   参考で差し戻した', len(ref), ref)
        return
    argv, sys.argv = sys.argv, ['run.py']  # run.py は読み込むと引数の回を始めるので、空にして読む
    import run
    sys.argv = argv
    prompt = (H / 'reread_prompt.md').read_text()

    def one(x):
        name, i = x
        if run.stopped:
            return x, None
        wd = run.B / 'w' / uuid.uuid4().hex
        wd.mkdir(parents=True)
        (wd / 'reread.md').write_text((OUT / f'{i}.md').read_text())
        a = run.ask(wd, prompt, OUT / f'{name}-{i}.jsonl', None, 'Read,Write,Edit', 30, 'claude-opus-5-5' if name[0] == 'O' else 'claude-haiku-5-5')
        f = wd / 'result.md'
        print(name, i, '誤り' if a['is_error'] else 'ok', a['sec'], '秒', round(a['cost'] or 0, 2), 'ドル', '結果あり' if f.exists() else '結果なし', '外', [t[:120] for t in a['tools'] if ('/' in t and str(wd) not in t)], flush=True)
        return x, {'ask': a, 'answer': f.read_text() if f.exists() else ''}
    names = [n for n in names if not (OUT / f'{n}.json').exists()]
    with ThreadPoolExecutor(4) as ex:
        res = dict(ex.map(one, [(n, i) for n in names for i in ('1', '2')]))
    for n in names:
        if all(res[n, i] for i in ('1', '2')):
            (OUT / f'{n}.json').write_text(json.dumps({i: res[n, i] for i in ('1', '2')}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
