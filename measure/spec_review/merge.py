"""同じ操作を 1 件にまとめる手順（H・O）と、足す前に似た既存を示す手順（B が手順なし、A が手順あり）の評価。
python3 merge.py run H1 H2 H3 O1 O2 [--jobs 4]   H・B・A は Haiku 5.5、O は Opus 5.5
python3 merge.py grade H1 O1 B1 ...              組と ID を数え、読んで確かめる行を並べる
題材の原文を含むもの（決まったこと、正解、結果）は、リポジトリの外か、コミットしない out/ に置く
"""
import json, re, shutil, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
argv, sys.argv = sys.argv, ['run.py']  # run.py は読み込むと引数の回を始めるので、空にして読む
import run
sys.argv = argv
H = Path(__file__).resolve().parent
PRIVATE = Path('/Users/Shared/isdd-private/spec_review')
SKILL = '.claude/skills/isdd-spec'
OUT = H / 'out/merge'
MODEL = lambda name: 'claude-opus-5-5' if name[0] == 'O' else 'claude-haiku-5-5'
# 書き分けの見直しは済んだことにする。同じ操作のまとめだけを確かめるため、元の値の検査を通さない
ONLY_SAME = "\nSIZE = 10 ** 6\nlevel = lambda only=None: ([], [], [], [])\n\n\nif __name__ == '__main__':"


def one(name):
    f = OUT / f'{name}.json'
    if run.stopped or f.exists():
        return print(name, '飛ばした')
    for place, need in (('/System/Volumes/Data', 1.5), (str(run.B), 2.0)):
        free = shutil.disk_usage(place).free / 1024 ** 3
        if free < need:
            run.stopped = True
            return print(name, f'始めない: {place} の空き {free:.1f}GB が {need}GB より少ない', flush=True)
    same = name[0] in 'HO'
    base = run.B / ('base_samon' if same else 'base_app')
    wd, change = run.B / 'w' / uuid.uuid4().hex, '.history/20261230-change'
    shutil.copytree(base / 'docs', wd / 'docs')
    (wd / change).mkdir(parents=True)
    skill, log = H.parents[1] / 'skills/isdd-spec', lambda x: OUT / f'{name}{x}.jsonl'
    d = {'name': name, 'wd': str(wd), 'readers': [], 'rounds': []}
    tools = lambda s: run.TOOLS + ''.join(f',Bash(python3 {i}{w}{s}:*)' for i in ('', '-I ') for w in ('', f'{wd}/'))
    if same:
        shutil.copytree(skill, wd / SKILL)
        script = wd / SKILL / 'scripts/spec_review.py'
        text = script.read_text()
        assert text.count("\nif __name__ == '__main__':") == 1
        script.write_text(text.replace("\nif __name__ == '__main__':", ONLY_SAME))
        (wd / change / 'change_requirements.md').write_text('# 変更要件定義書\n')
        more = tools(f'{SKILL}/scripts/spec_review.py')
        last = d['review'] = run.ask(wd, (H / 'merge_prompt.md').read_text().replace('{CHANGE}', change), log(''), None, more, 120, MODEL(name))
        books = wd / change / 'review/reread'
        for n in range(8):
            wait = [x for x in sorted(books.glob('??.md')) if not x.with_name(x.stem + '.result.md').exists()]
            if not wait or last['is_error'] or run.stopped:
                break
            for x in wait:
                d['readers'].append(run.ask(wd, f'`{x.relative_to(wd)}` を読み、書いてあるとおりに結果のファイルを書く。', log(f'.reader{x.stem}'), None, 'Read,Write,Edit', 20, MODEL(name)))
            last = run.ask(wd, '別のエージェントが読み終わり、結果のファイルを書いた。同じコマンドをもう一度実行して、続きを行ってください。', log(f'.round{n + 1}'), last['sid'], more, 120, MODEL(name))
            d['rounds'].append(last)
        d['tool'] = {}
        for c in ('same', 'check', 'shown', 'apply'):  # 製品では実装後レビューが apply を実行する。ここでは実行器が行う
            t = subprocess.run([sys.executable, f'{SKILL}/scripts/spec_review.py', c, change], cwd=wd, capture_output=True, text=True)
            d['tool'][c] = [t.returncode, t.stdout + t.stderr]
            if t.returncode:
                break
    else:
        near = ''
        if name[0] == 'A':
            (wd / 'scripts').mkdir()
            for n in ('spec_review.py', 'isdd_settings.py'):
                shutil.copy(skill / 'scripts' / n, wd / 'scripts')
            part = re.search(r'^## 1\..*?(?=^## 2\.)', (skill / 'references/spec-review.md').read_text(), re.M | re.S)[0]
            near = '\n変更要件定義書を書いたら、次の手順も行ってください。コマンドは `python3 scripts/spec_review.py <コマンド> {CHANGE}` の形で実行します。\n\n' + part
        prompt = (H / 'near_prompt.md').read_text().replace('{DECIDED}', (PRIVATE / 'near_decided_points.md').read_text().strip()).replace('{NEAR}', near).replace('{CHANGE}', change)
        last = d['review'] = run.ask(wd, prompt, log(''), None, tools('scripts/spec_review.py') if near else run.TOOLS, 45, MODEL(name))
    d['touched'] = [n for n in ('requirements.md', 'detail_design.md') if (wd / 'docs' / n).read_bytes() != (base / 'docs' / n).read_bytes()]
    d['files'] = {str(x.relative_to(wd / change)): x.read_text() for x in sorted((wd / change).rglob('*')) if x.is_file()}
    used = [t for x in [d['review'], *d['readers'], *d['rounds']] for t in x['tools']]
    d['outside'] = [t for t in used if '/Users/' in t or '../' in t]
    d['answer'], d['error'] = last['result'], last['is_error']
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    cost = sum(x['cost'] or 0 for x in d['readers'] + [last])  # 会話を続けた回の費用は、その会話の合計で返る
    sec = sum(x['sec'] for x in [d['review'], *d['readers'], *d['rounds']])
    print(time.strftime('%H:%M'), name, '誤り' if d['error'] else 'ok', sec, '秒', round(cost, 2), 'ドル 外', len(d['outside']), {k: v[0] for k, v in d.get('tool', {}).items()}, d['answer'][-120:].replace('\n', ' '), flush=True)


def merged(text):
    out = []
    for part in re.split(r'^## *同じ操作[:：]', text, flags=re.M)[1:]:
        out.append((part.split('\n')[0].strip(), {int(n): l for n, l in re.findall(r'^R(\d+)[:：] ?(.*)$', part, re.M)}, (re.search(r'^共通[:：] *(.+)$', part, re.M) or ['', ''])[1]))
    return out


def grade(name):
    d, truth = json.loads((OUT / f'{name}.json').read_text()), json.loads((PRIVATE / 'same_truth.json').read_text())
    print(f'\n==== {name}')
    if name[0] in 'HO':
        base = (run.B / 'base_samon/docs/requirements.md').read_text().split('\n')
        groups = merged(d['files'].get('review/same_decided.md', ''))
        for kind in ('merge', 'apart'):
            print({'merge': 'まとめるのが正しい組', 'apart': 'まとめてはいけない組'}[kind], {k: any(set(v) <= set(g) for _, g, _ in groups) for k, v in truth[kind].items()})
        print('選ぶ元の数を共通に書いた（誤り）', [c for _, g, c in groups if set(truth['merge']['M2']) <= set(g) and truth['pool'] in c.replace(' ', '')])
        print('まとめた組', len(groups), '結果', {k: v[0] for k, v in d.get('tool', {}).items()}, '書き換えた正本', d['touched'])
        for head, g, common in groups:
            print(f'\n## {head}\n共通: {common}')
            for n, after in g.items():
                print(f'  {n} 前: {base[n - 1]}\n  {n} 後: {after}')
        for k, v in d.get('tool', {}).items():
            if v[0]:
                print(k, v[1][:1500])
    else:
        t, lines = truth['near'], d['files'].get('change_requirements.md', '').replace('\\[', '[').replace('\\]', ']').split('\n')
        ids = lambda mark: {re.search(r'RQ-FT-[A-Z0-9-]+', l)[0]: l for l in lines if mark in l and re.search(r'RQ-FT-[A-Z0-9-]+', l)}
        add, cut = ids('[追加]'), ids('[削除]')
        old = (run.B / 'base_app/docs/requirements.md').read_text()
        new = {k: v for k, v in add.items() if k not in old}
        print('既存を直した', t['fix'] in add and t['fix'] in cut, '| 新しい要件のうち「' + t['same_word'] + '」を含むもの', [k for k, v in new.items() if t['same_word'] in v])
        for k, words in t['new'].items():
            print(k, '新しく足した', [i for i, v in new.items() if all(w in v for w in words)], '既存の行に入れた', [i for i, v in add.items() if i not in new and all(w in v for w in words)])
        print('追加', sorted(add), '\n削除', sorted(cut))
        print('\n'.join(l for l in lines if t['same_word'] in l))


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    cmd, a = sys.argv[1], sys.argv[2:]
    jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else 4
    names = [x for x in a if re.fullmatch(r'[HOBA]\d+', x)]
    if cmd == 'run':
        with ThreadPoolExecutor(jobs) as ex:
            for r in [ex.submit(one, n) for n in names]:
                r.result()
    else:
        for n in names:
            grade(n)
