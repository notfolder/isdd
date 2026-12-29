"""段階 4（直し漏れを見つけられるか）。python3 stale4.py run prod1 sets1 ... [--jobs 4] / score 1 2 ...
原文が入るので、結果はリポジトリの外（B/out）に置く"""
import json, re, shutil, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import importlib.util
H = Path(__file__).resolve().parent
B = Path('/Volumes/SSD-CI/isdd-review-eval/stale4')
CHANGE = {'prod': '.history/20261130-production-environment', 'sets': '.history/20261202-combinable-skill-sets'}
TRUTH = {'prod': {'detail_design': (28, 70, 575, 719, 1286), 'requirements': (375, 492)},
         'sets': {'detail_design': (164, 236, 922, 1459, 2431, 2448, 2450, 2453)}}


def runner():  # run.py の ask を使う（main の部分は動かさない）
    src = (H / 'run.py').read_text().split('\nOUT.mkdir(')[0]
    g = {'__file__': str(H / 'run.py'), '__name__': 'run'}
    exec(compile(src, 'run.py', 'exec'), g)
    return g


def one(g, name):
    v, out = name[:4], B / 'out' / f'{name}.json'
    if (B / 'STOP').exists() or out.exists():
        return print(name, '飛ばした', flush=True)
    if any(shutil.disk_usage(p).free < 3 * 1024 ** 3 for p in ('/System/Volumes/Data', str(B))):
        (B / 'STOP').touch()
        return print(name, '始めない: ディスクの空きが 3GB より少ない', flush=True)
    wd = B / 'w' / uuid.uuid4().hex
    shutil.copytree(B / 'base' / v, wd)
    for n in ('doc_review.py', 'stale_review.py'):
        shutil.copy(H / n, wd / 'scripts/isdd' / n)
    change, d = CHANGE[v], {'name': name, 'wd': str(wd)}
    prompt = lambda f: (H / f).read_text().replace('{CHANGE}', change)
    tool = lambda c: subprocess.run([sys.executable, 'scripts/isdd/stale_review.py', c, change], cwd=wd, capture_output=True, text=True)
    d['changes'] = g['ask'](wd, prompt('stale1_prompt.md'), B / 'out' / f'{name}.changes.jsonl', None, g['TOOLS'], 60)
    if not d['changes']['is_error']:
        d['candidates'] = tool('candidates').stdout
        d['review'] = g['ask'](wd, prompt('stale2_prompt.md'), B / 'out' / f'{name}.jsonl', d['changes']['sid'],
                               g['TOOLS'] + ',Bash(python3 scripts/isdd/stale_review.py:*)', 150)
        d['check'], d['list'] = tool('check').stdout, tool('list').stdout
    if g['stopped']:
        (B / 'STOP').touch()
    d['files'] = {f.name: f.read_text() for f in (wd / change / 'review').glob('*.md')}
    d['outside'] = [t for k in ('changes', 'review') for t in d.get(k, {}).get('tools', []) if any(x in t for x in ('/Users/', 'after_', '../', 'stale4/base')) and str(wd) not in t]
    out.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    r = d.get('review', {})
    print(time.strftime('%H:%M'), name, '誤り' if r.get('is_error', True) else 'ok', '秒', d['changes']['sec'], r.get('sec'), d.get('candidates', '').strip()[:60], d.get('check', '').split('\n')[0], '外', len(d['outside']), flush=True)


def rows(d):
    doc, cand = '', {}
    for l in d['files'].get('candidates.md', '').split('\n'):
        if l.startswith('## '):
            doc = Path(l[3:].split(':')[0]).stem
        elif m := re.match(r'(R\d+) (\d+) 行', l):
            cand[m[1]] = (doc, int(m[2]))
    got = {m[1]: (m[2], m[3]) for m in re.finditer(r'^\| *(R\d+) *\| *(古くなる|直し済み|合っている) *\| *(.+?) *\|? *$', d['files'].get('stale.md', ''), re.M)}
    return cand, got


def score(nums):
    alls = [0, 0]
    for n in nums:
        found = total = 0
        for v, truth in TRUTH.items():
            f = B / 'out' / f'{v}{n}.json'
            if not f.exists():
                print(v, n, '結果が無い')
                continue
            cand, got = rows(json.loads(f.read_text()))
            at = {p: r for r, p in cand.items()}
            for doc, lines in truth.items():
                for x in lines:
                    r, total = at.get((doc, x)), total + 1
                    j = got.get(r, ('判断なし', '')) if r else ('候補に入らない', '')
                    found += j[0] == '古くなる'
                    print(f'  {v}{n} {doc} {x}: {j[0]} {j[1][:260]}')
            old = {k: (B / 'base' / v / 'docs' / f'{k}.md').read_text().split('\n') for k in ('requirements', 'detail_design')}
            new = {k: set((B / f'after_{v}-{k}.md').read_text().split('\n')) for k in old}
            hit = [cand[r] for r, j in got.items() if j[0] == '古くなる' and r in cand]
            ch = sum(old[k][x - 1] not in new[k] for k, x in hit)
            alls[0] += ch
            alls[1] += len(hit)
            print(f'{v}{n}: 候補 {len(cand)}、判断 {len(set(got) & set(cand))}、古くなる {len(hit)}、うち反映で書き換えられた {ch}')
        print(f'{n} 回目: 見つけた正解 {found} / {total}（言葉が合うかは別に読む）')
    print('古くなるの合計のうち書き換えられた行', alls)


if __name__ == '__main__':
    a = sys.argv[2:]
    if sys.argv[1] == 'score':
        score(a)
    else:
        jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else 2
        g = runner()
        with ThreadPoolExecutor(jobs) as ex:
            list(ex.map(lambda n: one(g, n), [x for x in a if x[:4] in CHANGE]))
