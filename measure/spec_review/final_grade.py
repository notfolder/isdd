"""13 回の評価の採点。python3 final_grade.py S1 W1 X1 …  または  python3 final_grade.py calib
見つけた数と、まとめてはいけない組への提案は、行番号で機械的に数える（正解の表は truth_final.json）。
不要な指摘は、指摘から 30 行を抜き取り、claude-opus-5-5 の 3 人が 1 行ずつ根拠を開いて確かめ、多数決で決める。上限のエラーが出たら止める。"""
import json, os, random, re, shutil, subprocess, sys, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H, B = Path(__file__).resolve().parent, Path('/Volumes/SSD-CI/isdd-review-eval')
T = json.loads((H / 'truth_final.json').read_text())  # 無駄探しを題目ごとに行う回（P・Y・Z）は topic_grade.py で採点する
PRIVATE = Path('/Users/Shared/isdd-private/spec_review')  # 非公開のプロジェクトの正解は、リポジトリに入れない
if (PRIVATE / 'truth_feed.json').exists():
    T.update(json.loads((PRIVATE / 'truth_feed.json').read_text()))
DUP = re.search(r"PROMPT = '''(.*?)'''", (H / 'dup_grade.py').read_text(), re.S)[1]
STALE = '''作業フォルダの docs/requirements.md と docs/detail_design.md は、あるアプリの元の文書です。CHANGE_DIR の change_requirements.md と change_detail_design.md は、これから実装する変更の文書です。別の人が、変更のあとに古くなるのに、変更の文書が直していない元の文書の行を挙げました。
下の行を 1 行ずつ、元の文書のその行と、根拠に挙げた変更の文書の行を実際に開いて確かめ、true か false を付けてください。次の 3 つを全部満たせば true です。
1. 根拠に挙げた決まりが、変更の文書に本当に書いてある（行番号が数行ずれているだけなら書いてあるとみなす）
2. 変更の文書が、この行を [削除] にしたり、置き換えると書いたり、同じ表に足す行で内容を補ったりしていない。元の行の名前と文で変更の文書を検索して確かめる。「この決まりは変えない」と書いたうえで新しい相手にも当てはめているだけなら、この行は直っていないので、この条件を満たす
3. 変更を反映したあとの元の文書でこの行だけを読んだ人が、足りないか間違ったことを覚える。新しい決まりが離れた所に書いてあっても、この行だけを読んで間違えるなら true。この行が別の行や別の API を参照しているだけで、参照先が直れば正しくなるなら false。記号だけの行は false
ファイルは変えないでください。作業フォルダの外は読まないでください。最後に、次の形の JSON だけを ```json のコードブロックで、全部の行について出してください。why は 1 文にしてください。
{"rows": {"行の番号": {"ok": true, "why": ""}}}

指摘:
%s
'''


def one(a):
    name, n, base, prompt, ids = a
    f = H / 'grade' / f'{name}-{n}.json'
    if f.exists():
        return json.loads(f.read_text())
    wd = B / 'g' / uuid.uuid4().hex
    shutil.copytree(B / base, wd, symlinks=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE_CODE') and k != 'CLAUDECODE'}
    try:
        p = subprocess.run(['claude', '-p', '--model', 'claude-opus-5-5', '--output-format', 'json', '--setting-sources', 'project', '--allowedTools', 'Read,Grep,Glob',
                            '--disallowedTools', 'Bash,Edit,Write,NotebookEdit,Agent,Task,WebSearch,WebFetch,Skill'], cwd=wd, input=prompt, capture_output=True, text=True, timeout=1800, env=env)
        r = json.loads(p.stdout)
        r = r[-1] if isinstance(r, list) else r
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    if r.get('is_error'):
        raise SystemExit(f'採点 {name}-{n} がエラー: {r.get("result", "")[:300]}')
    f.with_suffix('.txt').write_text(r['result'])
    # why の文に引用符や ``` が入ると JSON として読めないので、行ごとに読む
    tail = r['result'][r['result'].rindex('"rows"'):]
    d = {'rows': {m[1]: {'ok': m[2] == 'true', 'why': m[3]} for m in re.finditer(r'"(\d+)"\s*:\s*\{\s*"ok"\s*:\s*(true|false)\s*,\s*"why"\s*:\s*"(.*?)"\s*\}', tail, re.S)}}
    if set(d['rows']) != set(ids):  # 判定の書き落とし。元の出力を残し、同じ指示で、その 1 人だけやり直す
        k = len(list((H / 'grade').glob(f'{name}-{n}.missing*.txt'))) + 1
        f.with_suffix('.txt').rename(H / 'grade' / f'{name}-{n}.missing{k}.txt')
        print(f'採点 {name}-{n}: 判定の無い行 {sorted(set(ids) ^ set(d["rows"]))}。やり直し {k} 回目', flush=True)
        if k >= 3:
            raise SystemExit(f'採点 {name}-{n}: 3 回とも判定がそろわない')
        return one(a)
    d['cost'] = r.get('total_cost_usd')
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return d


def ask3(name, base, prompt, ids):
    with ThreadPoolExecutor(3) as ex:
        return list(ex.map(one, [(name, n, base, prompt, ids) for n in (1, 2, 3)]))


def table(name):
    d = json.loads((H / 'out' / f'{name}.json').read_text())
    return d, [l for l in d['review']['result'].split('\n') if re.match(r'\| *\d+ *\|', l)]


num = lambda l: l.split('|')[1].strip()


def stale_prompt(text, change):
    return STALE.replace('CHANGE_DIR', change) % text


def calib():
    """Claude が原文と照合した、直し漏れの 2 回目（D2）の 30 行で、採点者を確かめる"""
    bad = set('5 9 16 54 71 92 106 108 109 31 56 65 69 73 84'.split())  # 後ろの 6 行は、1 回目の採点と食い違い、原文で見直して直した
    rows = table('D2')[1]
    random.seed(7)
    s = sorted(random.sample(rows, 30), key=lambda l: int(num(l)))
    assert bad <= {num(l) for l in s}
    g = ask3('calibS2', 'base', stale_prompt('\n'.join(s), '.history/20261130-production-environment'), [num(l) for l in s])
    vote = {num(l): sum(x['rows'][num(l)]['ok'] for x in g) >= 2 for l in s if num(l) not in ('8', '13', '20', '28')}  # どちらとも言える 4 行は数えない
    print('合っている行', sum(vote[k] == (k not in bad) for k in vote), '/', len(vote), '。不要な', len(bad), '行のうち見つけた', [k for k in bad if not vote[k]], '採点者ごと', [sum(x['rows'][k]['ok'] == (k not in bad) for k in vote) for x in g])
    for k in vote:
        if vote[k] != (k not in bad):
            print('違い', k, '採点', vote[k], [x['rows'][k]['why'][:200] for x in g])


def grade(name):
    d, rows = table(name)
    stale = name[0] in 'SQV'
    t = T['V' if name[0] == 'V' else 'S' if stale else 'W']
    where = {}
    for l in rows:
        c = [x.strip() for x in l.strip('| ').split('|')]
        if stale:
            m = re.search(r'\| (docs/\S+) (\d+) 行', l)
            where[c[0]] = ('R' if 'requirements' in m[1] else 'D', int(m[2]))
        else:
            where[c[0]] = ('R' if 'requirements' in c[1] else 'D', int(c[2]), int(c[3]))
    print('\n##', name, d['candidates'].strip(), '|', d['check'].strip(), '| 指摘', len(rows), '| 外', len(d['outside']))
    for key in ('find', 'keep_apart'):
        h = {k: [n for n, w in where.items() if list(w) in v[1]] for k, v in t.get(key, {}).items()}
        if h:
            print(key, sum(bool(x) for x in h.values()), '/', len(h), h)
    random.seed(name)
    s = sorted(random.sample(rows, min(30, len(rows))), key=lambda l: int(num(l)))
    if not s:
        return
    text = '\n'.join(s)
    g = ask3(name, t['base'], stale_prompt(text, '.history/20261130-app-folder-clone-and-push-gate' if name[0] == 'V' else '.history/20261103-opencode-model-name-rule') if stale else DUP % text, [num(l) for l in s])
    vote = {num(l): sum(x['rows'][num(l)]['ok'] for x in g) >= 2 for l in s}
    print(f'不要な指摘 {sum(not v for v in vote.values())} / {len(s)}（採点者ごと', [sum(not v['ok'] for v in x['rows'].values()) for x in g], '）')
    for l in s:
        v = [x['rows'][num(l)] for x in g]
        print('○' if vote[num(l)] else '×', ''.join('o' if x['ok'] else 'x' for x in v), l[:260], '//', next((x['why'] for x in v if not x['ok']), '')[:160])


if __name__ == '__main__':
    (H / 'grade').mkdir(exist_ok=True)
    calib() if sys.argv[1] == 'calib' else [grade(n) for n in sys.argv[1:]]
