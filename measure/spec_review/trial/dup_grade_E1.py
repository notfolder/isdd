"""python3 dup_grade.py E1  見つけた数は行番号で数え、指摘から 30 行を抜き取って claude-opus-5-5 の 3 人に確かめさせる"""
import json, os, random, re, shutil, subprocess, sys, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H, B = Path(__file__).resolve().parent, Path('/Volumes/SSD-CI/isdd-review-eval')
T = json.loads((H / 'dup_truth.json').read_text())
PROMPT = '''作業フォルダの docs/requirements.md（要件定義書）と docs/detail_design.md（設計書）は、1 つのアプリの文書です。別の人が、同じ文書の中の 2 か所を比べて「同じ（1 か所にまとめても、伝わる決まりが減らない）」か「食い違い（両方とも正しいことはない、または片方が古い）」と判断しました。
下の指摘を 1 行ずつ、両方の行とその前後を実際に開いて確かめ、判断が正しければ true、間違いなら false としてください。
- 「同じ」は、まとめると対象・条件・権限・失敗したときの扱い・値のどれかの決まりが消えるなら false。文書の章の役割で両方に要る行（一覧の表と、その詳しい説明など）も false
- 「食い違い」は、書いてあることが両立するなら false
- 直し方の好みは採点しない
ファイルは変えないでください。作業フォルダの外は読まないでください。最後に、次の形の JSON だけを ```json のコードブロックで、全部の行について出してください。why は 1 文にしてください。
{"rows": {"指摘の番号": {"ok": true, "why": ""}}}

指摘:
%s
'''


def one(a):
    name, n, text, ids = a
    f = H / 'grade' / f'{name}-{n}.json'
    if f.exists():
        return json.loads(f.read_text())
    wd = B / 'g' / uuid.uuid4().hex
    shutil.copytree(B / 'base_caa', wd)
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE_CODE') and k != 'CLAUDECODE'}
    try:
        p = subprocess.run(['claude', '-p', '--model', 'claude-opus-5-5', '--output-format', 'json', '--setting-sources', 'project', '--allowedTools', 'Read,Grep,Glob',
                            '--disallowedTools', 'Bash,Edit,Write,NotebookEdit,Agent,Task,WebSearch,WebFetch,Skill'], cwd=wd, input=PROMPT % text, capture_output=True, text=True, timeout=1800, env=env)
        r = json.loads(p.stdout)
        r = r[-1] if isinstance(r, list) else r
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    if r.get('is_error'):
        raise SystemExit(f'採点 {n} がエラー: {r.get("result", "")[:300]}')
    d = json.loads(re.findall(r'```json\s*(.*?)```', r['result'], re.S)[-1])
    assert set(d['rows']) == set(ids), set(ids) ^ set(d['rows'])
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return d


name = sys.argv[1]
d = json.loads((H / 'out' / f'{name}.json').read_text())
rows = [[c.strip() for c in l.strip('| ').split('|')] for l in d['review']['result'].split('\n')[2:] if l.startswith('|')]
inside = lambda n, w: n == w if isinstance(w, int) else int(w.split('-')[0]) <= n <= int(w.split('-')[1])
hit = lambda ps: [r[0] + ':' + r[4] for r in rows for k, a, b in ps if ('requirements' in r[1]) == (k == 'R') and inside(int(r[2]), a) and inside(int(r[3]), b)]
print(name, d['candidates'].strip(), '|', d['check'].strip(), '| 指摘', len(rows))
for key in ('find', 'keep_apart'):
    h = {k: hit(v[1]) for k, v in T[key].items()}
    print(key, sum(bool(x) for x in h.values()), '/', len(h), h)
random.seed(name)
s = sorted(random.sample(rows, min(30, len(rows))), key=lambda r: int(r[0]))
if s:
    text = '\n'.join('| ' + ' | '.join(r) + ' |' for r in s)
    with ThreadPoolExecutor(3) as ex:
        g = list(ex.map(one, [(name, n, text, [r[0] for r in s]) for n in (1, 2, 3)]))
    print('抜き取り', len(s), '行。採点者ごとの誤り', [sum(not v['ok'] for v in x['rows'].values()) for x in g])
    for r in s:
        v = [x['rows'][r[0]] for x in g]
        print('○' if sum(x['ok'] for x in v) >= 2 else '×', ''.join('o' if x['ok'] else 'x' for x in v), ' | '.join(r)[:230], '//', next((x['why'] for x in v if not x['ok']), '')[:160])
