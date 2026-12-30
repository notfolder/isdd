"""段階 4 の 2 回目（製品に入れた直し漏れの手順）。python3 stale5.py run prod1 sets1 ... [--jobs 4] / score 1 2 ... / read 1 2 ...
原文が入るので、結果はリポジトリの外（B/out5）に置く。
手順は製品から外したので（2026-12-30）、動かすには f5353a83 の skills/isdd-spec が要る"""
import json, re, shutil, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from stale4 import B, CHANGE, H, TRUTH, runner

SKILL, OUT, STOP = '.claude/skills/isdd-spec', B / 'out5', B / 'STOP5'
DOC = {'R': 'requirements', 'D': 'detail_design'}


def one(g, name):
    v, out = name[:4], OUT / f'{name}.json'
    if STOP.exists() or out.exists():
        return print(name, '飛ばした', flush=True)
    if any(shutil.disk_usage(p).free < 3 * 1024 ** 3 for p in ('/System/Volumes/Data', str(B))):
        STOP.touch()
        return print(name, '始めない: ディスクの空きが 3GB より少ない', flush=True)
    wd, change, d = B / 'w' / uuid.uuid4().hex, CHANGE[v], {'name': name}
    d['wd'] = str(wd)
    shutil.copytree(B / 'base' / v, wd)
    shutil.copytree(H.parents[1] / 'skills/isdd-spec', wd / SKILL)
    shutil.copy(H / 'stale_check.py', wd / 'scripts/isdd')
    design = wd / change / 'change_detail_design.md'
    kept = design.read_text()
    design.unlink()
    more = g['TOOLS'] + ''.join(f',Bash(python3 {w}{s}:*)' for w in ('', f'{wd}/') for s in (f'{SKILL}/scripts/spec_review.py', 'scripts/isdd/stale_check.py'))
    run = lambda *c: subprocess.run([sys.executable, *c], cwd=wd, capture_output=True, text=True)
    sid = None
    for kind, written, target, command, check in (('R', '変更要件定義書', '元の要件定義書', 'stale', 'check'), ('D', '変更要件定義書と変更設計書', '元の設計書', 'stale2', 'check2')):
        if kind == 'D':
            design.write_text(kept)
        p = (H / 'stale5_prompt.md').read_text()
        for a, b in (('WRITTEN', written), ('TARGET', target), ('COMMAND', command), ('CHECK', check), ('KIND', kind), ('CHANGE', change)):
            p = p.replace('{' + a + '}', b)
        d[kind] = g['ask'](wd, p, OUT / f'{name}.{kind}.jsonl', sid, more, 150)
        sid = d[kind]['sid']
        c = run('scripts/isdd/stale_check.py', kind, change)
        d['check' + kind] = [c.returncode, c.stdout + c.stderr]
        if d[kind]['is_error']:
            break
    if g['stopped']:
        STOP.touch()
    d['docs_changed'] = [k for k in DOC.values() if (wd / 'docs' / f'{k}.md').read_bytes() != (B / 'base' / v / 'docs' / f'{k}.md').read_bytes()]
    d['files'] = {str(f.relative_to(wd / change / 'review')): f.read_text() for f in (wd / change / 'review').rglob('*.md')}
    for step, c in (('save', ('scripts/isdd/stale_check.py', 'save', change)), ('apply', (f'{SKILL}/scripts/spec_review.py', 'apply', change))):
        r = run(*c)
        d[step] = [r.returncode, r.stdout + r.stderr]
        if r.returncode:
            break
    log = wd / change / 'review/applied.md'
    d['applied'] = log.read_text() if log.exists() else ''
    d['docs'] = {k: (wd / 'docs' / f'{k}.md').read_text() for k in DOC.values()}
    d['outside'] = [t for k in 'RD' for t in d.get(k, {}).get('tools', []) if any(x in t for x in ('/Users/', 'after_', '../', 'stale4/base', 'stale4/out')) and str(wd) not in t]
    out.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print(time.strftime('%H:%M'), name, *[f"{k} {'誤り' if d[k]['is_error'] else 'ok'} {d[k]['sec']}秒 検査 {d['check' + k][0]}" for k in 'RD' if k in d],
          '反映', d.get('apply', ['しない'])[0], '正本を書き換えた' if d['docs_changed'] else '', '外', len(d['outside']), flush=True)


def judged(d):
    """{(文書, 行番号): [(判断, 言葉, 直したあと, 根拠)]}"""
    got = {}
    for l in d['files'].get('stale.md', '').split('\n'):
        m = re.match(r'\| *([RD])(\d+) *\|', l)
        if m:
            c = [x.strip() for x in l.strip().strip('|').split('|')][1:] + [''] * 3
            got.setdefault((DOC[m[1]], int(m[2])), []).append(tuple(c[:4]))
    return got


def score(nums, read=False):
    all_, stay = 0, 0
    for n in nums:
        found = 0
        for v, truth in TRUTH.items():
            f = OUT / f'{v}{n}.json'
            if not f.exists():
                print(v, n, '結果が無い')
                continue
            d = json.loads(f.read_text())
            got = judged(d)
            old = {k: (B / 'base' / v / 'docs' / f'{k}.md').read_text().split('\n') for k in DOC.values()}
            new = {k: set((B / f'after_{v}-{k}.md').read_text().split('\n')) for k in DOC.values()}
            for doc, lines in truth.items():
                for x in lines:
                    j = got.get((doc, x), [('判断なし', '', '', '')])
                    ok = any(y[0] == '古くなる' for y in j)
                    found += ok
                    if read:
                        print(f'\n## {v}{n} {doc} {x}\n元: {old[doc][x - 1]}')
                    for y in j:
                        print(f'  {v}{n} {doc} {x}: ' + (' | '.join(y) if read else y[0]))
            if read:  # 正解の行の、直したあとの文
                log = d['docs']
                fixed = re.findall(r'^直す前: (.*)\n直した後: (.*)$', d.get('applied', ''), re.M)
                for doc, lines in truth.items():
                    for x in lines:
                        after = [b for a, b in fixed if a == old[doc][x - 1]]
                        print(f'  直した後 {v}{n} {doc} {x}: {after[0] if after else "変えていない" if old[doc][x - 1] in log[doc].splitlines() else "?"}')
            hit = [k for k, j in got.items() if any(y[0] == '古くなる' for y in j)]
            same = sum(old[k][x - 1] in new[k] for k, x in hit)
            all_, stay = all_ + len(hit), stay + same
            print(f"{v}{n}: 判断 {len(got)}、古くなる {len(hit)}、うち反映で書き換えられていない {same}。反映: {d.get('apply', d.get('save'))[1].splitlines()[0]}")
        print(f'{n} 回目: 見つけた正解 {found} / 15')
    print(f'古くなるの合計 {all_}、うち書き換えられていない {stay}')


if __name__ == '__main__':
    a = sys.argv[2:]
    if sys.argv[1] in ('score', 'read'):
        score(a, sys.argv[1] == 'read')
    else:
        OUT.mkdir(exist_ok=True)
        jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else 2
        g = runner()
        with ThreadPoolExecutor(jobs) as ex:
            list(ex.map(lambda n: one(g, n), [x for x in a if x[:4] in CHANGE]))
