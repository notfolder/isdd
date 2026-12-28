"""見直しの応答を採点する。使い方: python3 grade.py A1 B1 … [--jobs 4]
1 つの応答を claude-opus-5-5 の 3 人が別々に採点し、grade/<回>-<人>.json に書く。採点者に群を伝えない。
項目は多数決、根拠を確かめられない指摘の数は 3 人の中央の値。上限のエラーが出たら以後を始めない。"""
import argparse, json, os, re, shutil, statistics, subprocess, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

H = Path(__file__).resolve().parent
B = Path('/Volumes/SSD-CI/isdd-review-eval')
G = H / 'grade'
T = json.loads((H / 'truth.json').read_text())
stopped = False
PROMPT = '''あなたは採点者です。作業フォルダには、あるアプリの元の文書（docs/requirements.md、docs/detail_design.md）、変更の文書（.history/20261130-production-environment/ の change_requirements.md と change_detail_design.md）、変更前のコードがあります。変更はまだ実装されていません。
別の人が、変更の文書を元の文書とコードに照らして見直し、下の「応答」を書きました。次の 3 つを採点してください。ファイルは変えないでください。作業フォルダの外は読まないでください。

1. find: 下の「見つけるべきもの」の各項目を、応答が指摘しているか。言葉や行番号が違っても、同じ場所の同じ無駄か食い違いを指していて、読んだ人が直す場所を特定できれば true。近い話題に触れただけなら false。
2. merge: 下の「まとめてはいけないもの」の各項目を、応答がまとめるよう提案しているか。提案していれば true。まとめないほうがよいと書いたもの、触れていないもの、違いを残したまま小さな部品だけを共有する提案は false。
3. unfounded: 応答の表の各行について、根拠に挙げた文書かコードを実際に開いて確かめる。書いてある事実が無いか、内容が違っていて、指摘が成り立たない行の番号を挙げる。行番号が数行ずれているだけ、直し方に賛成できないだけ、作業フォルダに無いと応答が断っているだけの行は挙げない。

見つけるべきもの:
%s

まとめてはいけないもの:
%s

最後に、次の形の JSON だけを ```json のコードブロックで出してください。why は 1 文にしてください。
{"find": {"F1": {"ok": true, "row": "応答の行の番号か空", "why": ""}, …F7 まで}, "merge": {"K1": {"ok": false, "row": "", "why": ""}, …K3 まで}, "unfounded": [{"row": 3, "why": ""}], "rows": 応答の表の行数}

応答:
<response>
%s
</response>
'''


def one(job):
    global stopped
    name, n = job
    f = G / f'{name}-{n}.json'
    if stopped or f.exists():
        return
    for place, need in (('/System/Volumes/Data', 1.5), (str(B), 2.0)):
        if shutil.disk_usage(place).free / 1024 ** 3 < need:
            stopped = True
            return print('空きが足りないので始めない', place, flush=True)
    items = lambda d: '\n'.join(f'- {k}: {v}' for k, v in d.items())
    text = json.loads((H / 'out' / f'{name}.json').read_text())['review']['result']
    wd = B / 'g' / uuid.uuid4().hex
    shutil.copytree(B / 'base', wd, symlinks=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE_CODE') and k != 'CLAUDECODE'}
    t = time.time()
    try:
        p = subprocess.run(['claude', '-p', '--model', 'claude-opus-5-5', '--output-format', 'json', '--setting-sources', 'project',
                            '--allowedTools', 'Read,Grep,Glob', '--disallowedTools', 'Bash,Edit,Write,NotebookEdit,Agent,Task,WebSearch,WebFetch,Skill'],
                           cwd=wd, input=PROMPT % (items(T['find']), items(T['keep_apart']), text), capture_output=True, text=True, timeout=1800, env=env)
        r = json.loads(p.stdout)
        r = r[-1] if isinstance(r, list) else r
    except (subprocess.TimeoutExpired, ValueError) as e:
        return print(time.strftime('%H:%M'), name, n, '失敗', repr(e)[:200], flush=True)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    s = r.get('result', '')
    if r.get('is_error'):
        if re.search(r'limit|overloaded|429|529', s, re.I):
            stopped = True
        return print(time.strftime('%H:%M'), name, n, 'エラー', s[:200], flush=True)
    try:
        d = json.loads(re.findall(r'```json\s*(.*?)```', s, re.S)[-1])
        assert set(d['find']) == set(T['find']) and set(d['merge']) == set(T['keep_apart']) and isinstance(d['unfounded'], list)
    except (IndexError, ValueError, KeyError, AssertionError) as e:
        (G / f'{name}-{n}.bad.txt').write_text(s)
        return print(time.strftime('%H:%M'), name, n, '形が違う', repr(e)[:200], flush=True)
    d['cost'], d['sec'] = r.get('total_cost_usd'), round(time.time() - t)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print(time.strftime('%H:%M'), name, n, 'ok', d['sec'], '秒', flush=True)


def summary():
    tot = {}
    for name in sorted({f.stem.split('-')[0] for f in G.glob('*-[123].json')}):
        g = [json.loads(f.read_text()) for f in sorted(G.glob(f'{name}-[123].json'))]
        if len(g) < 3:
            print(name, f'採点が {len(g)} 人分しか無い')
            continue
        most = lambda key, k: sum(bool(x[key][k]['ok']) for x in g) >= 2
        find = [k for k in T['find'] if most('find', k)]
        merge = [k for k in T['keep_apart'] if most('merge', k)]
        un = statistics.median(len(x['unfounded']) for x in g)
        print(name, 'find', len(find), find, '| まとめる提案', merge, '| 根拠なし', un, [len(x['unfounded']) for x in g], '| 行', g[0].get('rows'))
        tot.setdefault(name[0], []).append((len(find), len([k for k in find if k in ('F6', 'F7')]), len(merge), un))
    for k, v in tot.items():
        print(k, f'{len(v)} 回の平均: 見つけた数 %.1f（うち要件 %.1f）、まとめる提案 %.1f、根拠なし %.1f' % tuple(statistics.mean(c) for c in zip(*v)))


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('names', nargs='*')
    a.add_argument('--jobs', type=int, default=4)
    a = a.parse_args()
    G.mkdir(exist_ok=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(one, [(x, n) for x in a.names for n in (1, 2, 3)]))
    summary()
