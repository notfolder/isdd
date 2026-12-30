"""直した文を 2 人の AI が読む形の試し。保存済みの回の直しを、製品と同じ書き出しで、何度も読ませる。
python3 twice.py make             材料 out/twice/1.md… と key.json を作る（モデルは動かさない）
python3 twice.py run H1 O1 ...    1 回につき材料を全部、別々の会話で読ませる。H は Haiku 5.5、O は Opus 5.5
python3 twice.py grade H1 H2 ...  1 人で読んだときと、2 人のどちらかが差し戻したときの数
"""
import itertools, json, re, shutil, subprocess, sys, tempfile, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import level_grade as g
H = Path(__file__).resolve().parent
OUT = H / 'out/twice'
TRUTH = [H / 'twice_truth_graph.json', Path('/Users/Shared/isdd-private/spec_review/twice_truth_samon.json')]
TOOL = H.parents[1] / 'shared/scripts/spec_review.py'
HEAD = '# 確かめる組（'


def books(run):
    """[(指示文, [(行, 組の本文)])]。その回の最後の判断を、製品の check に書き出させる。元の文に戻った行は入らない"""
    g.use(run)
    files = json.loads((H / 'out' / f'{run}.json').read_text())['files']
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        shutil.copytree(g.B, t / 'docs')
        r = t / '.history/x/review'
        r.mkdir(parents=True)
        (r / 'level.md').write_text(files['level.md'])
        d = json.loads(files['reread.json'])
        d['seen'] = {k: v for k, v in d['seen'].items() if v['verdict'] == '差し戻す' and v['at'][0] == 'R'}
        d['books'], d['last'] = {}, 0
        (r / 'reread.json').write_text(json.dumps(d))
        go = lambda c: subprocess.run([sys.executable, str(TOOL), c, '.history/x'], cwd=t, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        while 'もう一度 parts' in (o := go('parts')) and '直すものがある' not in o:
            pass
        out = go('check')
        assert '行を、別のエージェントがまだ読んでいない' in out, out[:600]
        at = json.loads((r / 'reread.json').read_text())['books']
        res = []
        for f in sorted((r / 'reread').glob('??.md')):
            head, _, body = f.read_text().partition(HEAD)
            pairs = re.split(r'\n## (K\d+)\n\n', body)[1:]
            res.append((head, [(int(at[f.stem][k]['at'][1:]), v) for k, v in zip(pairs[::2], pairs[1::2])]))
        return res


def make():
    truth = [x for p in TRUTH for x in json.loads(p.read_text())['items']]
    OUT.mkdir(parents=True, exist_ok=True)
    key, n = {}, 0
    for run in dict.fromkeys(x['run'] for x in truth):
        want = {x['line']: x for x in truth if x['run'] == run}
        for head, pairs in books(run):
            own = {l for l, _ in pairs}
            if not own & set(want):
                continue
            n += 1
            head = re.sub(r'`[^`]*\.result\.md`', '`result.md`', head)
            (OUT / f'{n}.md').write_text(f'{head}{HEAD}{len(pairs)} 組）\n' + ''.join(f'\n## K{i:02}\n\n{b}' for i, (_, b) in enumerate(pairs, 1)))
            key[n] = {f'K{i:02}': [run, l, want[l]['want'] if l in want else None] for i, (l, _) in enumerate(pairs, 1)}
            print(n, run, '組', len(pairs), '差し戻す', [l for l, _ in pairs if l in want and want[l]['want'] == '差し戻す'], '通す', [l for l, _ in pairs if l in want and want[l]['want'] == '通す'])
    assert sum(v[2] is not None for k in key.values() for v in k.values()) == len(truth), '正解の行が材料に無い'
    (OUT / 'key.json').write_text(json.dumps(key, ensure_ascii=False, indent=1))


def grade(names):
    key = json.loads((OUT / 'key.json').read_text())
    got = {n: {i: {m[1]: (m[2], m[3].strip(' |')) for m in re.finditer(r'^\|\s*(K\d+)\s*\|\s*(通す|差し戻す)\s*\|(.*)$', x['answer'], re.M)} for i, x in json.loads((OUT / f'{n}.json').read_text()).items()} for n in names}
    rows = [(i, k, *v) for i, b in key.items() for k, v in b.items()]
    no = lambda n, i, k: got[n][i].get(k, ('書いていない', ''))[0] == '差し戻す'
    for want in ('差し戻す', '通す', None):
        mine = [r for r in rows if r[4] == want]
        one = [sum(no(n, i, k) for i, k, *_ in mine) for n in names]
        two = [sum(no(a, i, k) or no(b, i, k) for i, k, *_ in mine) for a, b in itertools.combinations(names, 2)]
        print(f'\n正解「{want}」{len(mine)} 組。差し戻した数 1 人 {one} 平均 {sum(one) / len(one):.2f}', f'／ 2 人のどちらか 最小 {min(two)} 平均 {sum(two) / len(two):.2f} 最大 {max(two)}' if two else '')
        for i, k, run, l, _ in mine:
            c = [n for n in names if no(n, i, k)]
            if want or c:
                print(f'  {run} R{l}: {len(c)}/{len(names)}', [got[n][i][k][1][:90] for n in c][:3])
    print('\n書いていない', [(n, i, k) for n in names for i, k, *_ in rows if k not in got[n][i]])


def main():
    cmd, names = sys.argv[1], sys.argv[2:]
    if cmd == 'make':
        return make()
    if cmd == 'grade':
        return grade(names)
    assert all('確認済み' in json.loads(p.read_text())['status'] for p in TRUTH), '正解が利用者の確認を受けていない'
    argv, sys.argv = sys.argv, ['run.py']  # run.py は読み込むと引数の回を始めるので、空にして読む
    import run
    sys.argv = argv
    parts = sorted(json.loads((OUT / 'key.json').read_text()))

    def one(x):
        name, i = x
        if run.stopped:
            return x, None
        wd = run.B / 'w' / uuid.uuid4().hex
        wd.mkdir(parents=True)
        (wd / 'reread.md').write_text((OUT / f'{i}.md').read_text())
        a = run.ask(wd, '`reread.md` を読み、書いてあるとおりに結果のファイルを書く。', OUT / f'{name}-{i}.jsonl', None, 'Read,Write,Edit', 30, 'claude-opus-5-5' if name[0] == 'O' else 'claude-haiku-5-5')
        f = wd / 'result.md'
        print(name, i, '誤り' if a['is_error'] else 'ok', a['sec'], '秒', round(a['cost'] or 0, 3), 'ドル', '結果あり' if f.exists() else '結果なし', flush=True)
        return x, {'ask': a, 'answer': f.read_text() if f.exists() else ''}
    names = [n for n in names if not (OUT / f'{n}.json').exists()]
    with ThreadPoolExecutor(4) as ex:
        res = dict(ex.map(one, [(n, i) for n in names for i in parts]))
    for n in names:
        if all(res[n, i] for i in parts):
            (OUT / f'{n}.json').write_text(json.dumps({i: res[n, i] for i in parts}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
