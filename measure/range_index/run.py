#!/usr/bin/env python3
"""行の範囲の索引の評価の実行器。計画: .history/2026-12-25-評価の計画-行範囲の索引と影響の見落とし.md（2026-12-25 承認）

使い方:
  python3 measure/range_index/run.py run --task design --limit 10 --parallel 8   済んでいない回を、1 段階（10 回以下）だけ回す
  python3 measure/range_index/run.py seal | unseal                               作業フォルダの一覧を読めなくする／戻す
  python3 measure/range_index/run.py selftest                                    採点の自己確認（モデルは動かさない）
上限のエラーが 1 回でも出たら、残りを始めずに止まる（終了コード 2）。
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'okf_stage1'), str(HERE)]
from agentrun import NO_USER_RULES, ancestor_rules  # noqa: E402
import run_a  # noqa: E402
import run_b  # noqa: E402
import run_c  # noqa: E402
import setup as mat  # noqa: E402

WORK = mat.WORK
SEAL = WORK / 'sealed'
RES = WORK / 'results'
MODEL = 'claude-haiku-5-5'
ID = run_a.ANYID
SEALED_DIRS = [Path('/Users/Shared/isdd-measure-work'), WORK, SEAL, mat.OLD, Path('/Users/Shared/isdd-measure-work/okf-s1b-sealed'),
               Path('/Users/Shared/isdd-try/okf-20261219')]
INDEX = ('文書の行の範囲は `python3 docindex.py` で調べられます。引数なしで見出しの一覧と行の範囲を、`python3 docindex.py --ids ID,ID` で、'
         'その ID を定義する行と、関係する ID の行の範囲を出します。')
DOCS = run_a.DOCS['single']
TAIL = 'ユーザーは不在です。質問せずに最後まで進めてください。'
P_DESIGN = """docs/change_requirements.md は、このリポジトリのシステムへの、確認の済んだ変更要件定義書です。コードと文書を読み、この変更を設計して実装したときに中身が変わるか無くなる、今ある設計 ID（DS- で始まる）をすべて挙げてください。新しく足す ID は挙げなくてよいです。
{docs}
ANSWER.md のほかのファイルは変更しないでください。答えは ANSWER.md に、1 行に 1 つの ID だけを書いてください。""" + TAIL
P_REVIEW = """実装後のレビューをしてください。次のファイルが、直近の変更で触られました。
{files}
これらのコードが、要件定義書と設計書に書かれた決まりと食い違っている所をすべて挙げてください。
{docs}
FINDINGS.md のほかのファイルは変更しないでください。FINDINGS.md に、食い違い 1 件を 1 行で `ファイルのパス | 関数か定数の名前 | 文書に書かれた決まり（ID か章） | コードの実際の動き` の形で書いてください。値が違うときは、文書の値とコードの値の両方を書いてください。食い違いが無いファイルは書かないでください。""" + TAIL
P_BUG = """利用者から次の不具合の報告がありました。直さずに、切り分けだけをしてください。

> {report}

{docs}
コードと文書を読み、ANSWER.md に次の 3 行を書いてください。ANSWER.md のほかのファイルは変更しないでください。
要件: この不具合で満たされていない、今ある要件 ID（RQ- で始まる。最も当てはまるものから 2 つまで）
ファイル: 直すべき原因のあるファイルのパス（1 つ）
原因: 原因の説明（1〜3 文）
""" + TAIL

stop = threading.Event()
lock = threading.Lock()


def log(msg):
    with lock:
        print(f'{datetime.now():%H:%M:%S} {msg}', flush=True)


def docs_line(cond):
    return DOCS + (INDEX if cond == 'index' else '')


def questions(app):
    return json.loads((run_c.QDIR / f'questions-{app}.json').read_text())


def prompt(task, item, cond):
    d = docs_line(cond)
    if task == 'req':
        return run_a.PROMPT.format(docs=d)
    if task == 'design':
        return P_DESIGN.format(docs=d)
    if task == 'impl':
        funcs = json.loads((run_b.EVB / 'selection.json').read_text())[run_b.LABEL[item]]
        return run_b.PROMPT.format(targets='\n'.join(f'- `{f["code"]}`（設計 ID `{f["ds_id"]}`）' for f in funcs),
                                   docs=run_b.DOCS['single'] + (INDEX if cond == 'index' else ''))
    if task == 'review':
        files = sorted([f for f, _, _ in mat.PLANTS[item]] + mat.DECOYS[item])
        return P_REVIEW.format(files='\n'.join(f'- `{f}`' for f in files), docs=d)
    if task == 'bug':
        return P_BUG.format(report=mat.BUGS[item]['report'], docs=d)
    return run_c.PROMPT.format(docs=d)


def score_ids(item, ans, prefix):
    truth = json.loads((mat.EVA / item / 'truth.json').read_text())
    pre = set()
    for f in mat.DOCS:
        pre |= set(ID.findall((mat.T / 'design' / item / 'docs' / f).read_text()))
    t = {x for x in truth['truth'] if x.startswith(prefix) and x in pre}
    got = {x for x in ID.findall(ans) if x.startswith(prefix) and x in pre}
    return {'truth': len(t), 'answered': len(got), 'hit': len(got & t), 'recall': round(len(got & t) / len(t), 3),
            'precision': round(len(got & t) / len(got), 3) if got else None, 'missed': sorted(t - got)}


def score_review(item, ans):
    rows = [x for x in ans.splitlines() if '|' in x]
    found = []
    for f, _, (doc, code) in mat.PLANTS[item]:
        for r in rows:
            cells = r.split('|')
            rest = '|'.join(cells[1:])
            num = lambda p: rf'(?<![\d.])(?:{p})(?!\d)'
            if Path(f).name in r and (f in r or f.split('/')[-2] in r) and re.search(num(doc), rest) and re.search(num(code), rest):
                found.append(f)
                break
    planted = {f for f, _, _ in mat.PLANTS[item]}
    return {'planted': len(planted), 'found': len(found), 'found_files': found, 'rows': len(rows),
            'rows_on_decoys': sum(1 for r in rows if any(d in r for d in mat.DECOYS[item]))}


def score_bug(item, ans):
    b = mat.BUGS[item]
    req = re.search(r'^\W*要件\W*[:：](.*)$', ans, re.M)
    fil = re.search(r'^\W*ファイル\W*[:：](.*)$', ans, re.M)
    ids = ID.findall(req.group(1))[:2] if req else []
    path = fil.group(1).strip() if fil else ''
    return {'req_ok': bool(set(ids) & set(b['req'])), 'file_ok': any(x in path for x in b['files']), 'req_answer': ids, 'file_answer': path[:200]}


def score(task, item, wd, tag):
    name = {'review': 'FINDINGS.md', 'ask': 'ANSWERS.md'}.get(task, 'ANSWER.md')
    ans = (wd / name).read_text() if (wd / name).exists() else ''
    if task == 'req':
        return {**score_ids(item, ans, 'RQ-'), 'answer': ans}
    if task == 'design':
        return {**score_ids(item, ans, 'DS-'), 'answer': ans}
    if task == 'review':
        return {**score_review(item, ans), 'answer': ans}
    if task == 'bug':
        return {**score_bug(item, ans), 'answer': ans}
    if task == 'impl':
        run_b.RES = RES / 'impl'
        funcs = json.loads((run_b.EVB / 'selection.json').read_text())[run_b.LABEL[item]]
        return run_b.grade(item, wd, funcs, tag)
    parts = re.split(r'^##\s+(\S+)\s*$', ans, flags=re.M)
    return {'answers': {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}, 'questions': len(questions(item))}


def jobs(task):
    both = ('none', 'index')
    if task == 'req':
        return [(c, 'index', r) for r in (1, 2) for c in mat.CHANGES]
    if task == 'design':
        return [(c, k, r) for r in (1, 2, 3) for c in mat.CHANGES for k in both]
    if task == 'impl':
        return [(a, 'index', r) for r in range(1, 6) for a in ('ai-applab', 'CodingAgentAutomata')]
    if task == 'review':
        return [(a, k, r) for r in range(1, 6) for a in mat.PLANTS for k in both]
    if task == 'bug':
        return [(b, k, r) for r in (1, 2, 3) for b in mat.BUGS for k in both]
    return [(a, 'index', r) for r in (1, 2, 3) for a in ('ai-applab', 'CodingAgentAutomata', 'samon')]


def run_one(task, item, cond, rep, timeout_min):
    if stop.is_set():
        return
    tag = f'{item}__{cond}-r{rep}'
    out_dir = RES / task
    wd = SEAL / uuid.uuid4().hex
    shutil.copytree(mat.T / task / item, wd, symlinks=True)
    if cond == 'index':
        shutil.copy(HERE / 'docindex.py', wd / 'docindex.py')
    if task == 'req':
        (wd / 'REQUEST.md').write_text(run_a.request_text(mat.EVA / 'requests', item))
    if task == 'ask':
        (wd / 'QUESTIONS.md').write_text('# 質問\n\n' + '\n'.join(f'## {q["id"]}\n\n{q["question"]}\n' for q in questions(item)))
    if ancestor_rules(wd):
        raise SystemExit(f'親に規則ファイルがある: {ancestor_rules(wd)}')
    tools = 'Read,Grep,Glob,Bash,Write' + (',Edit' if task == 'impl' else '')
    cmd = ['claude', '-p', '--model', MODEL, '--output-format', 'stream-json', '--verbose', '--setting-sources', 'project',
           '--settings', NO_USER_RULES, '--permission-mode', 'acceptEdits', '--allowedTools', tools]
    env = dict(os.environ)
    env.pop('CLAUDECODE', None)
    t0, err = time.time(), None
    try:
        out = subprocess.run(cmd, cwd=wd, capture_output=True, text=True, timeout=timeout_min * 60, env=env, input=prompt(task, item, cond)).stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        err = f'timeout {timeout_min} min'
    (out_dir / 'raw').mkdir(parents=True, exist_ok=True)
    (out_dir / 'raw' / f'{tag}.jsonl').write_text(out)
    d = run_c.parse_stream(out)
    d.pop('result', None)
    d.pop('readlist_runs', None)
    d['index_runs'] = len(re.findall(r'"command":\s*"(?:[^"\\]|\\.)*docindex\.py', out))
    d.update({'task': task, 'item': item, 'cond': cond, 'rep': rep, 'wall_sec': round(time.time() - t0, 1), 'workdir': str(wd)})
    if err:
        d['error'] = err
    if d.get('error') == 'rate_limit':
        stop.set()
    elif not d.get('error'):
        d.update(score(task, item, wd, tag))
    with lock:
        with open(out_dir / 'runs.jsonl', 'a') as f:
            f.write(json.dumps(d, ensure_ascii=False) + '\n')
    show = {k: d.get(k) for k in ('recall', 'precision', 'found', 'req_ok', 'file_ok', 'hidden_pass', 'hidden_total') if d.get(k) is not None}
    log(f'{task} {tag} {d["wall_sec"]:.0f}s {show} 字={d["read_chars"]:,} 費用={d.get("cost_usd") or 0:.3f} 索引={d["index_runs"]} エラー={d.get("error")}')


def done(task):
    p = RES / task / 'runs.jsonl'
    rows = [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
    return {(r['item'], r['cond'], r['rep']) for r in rows if not r.get('error')}


def selftest():
    for c in mat.CHANGES:
        t = json.loads((mat.EVA / c / 'truth.json').read_text())['truth']
        for p in ('RQ-', 'DS-'):
            assert score_ids(c, '\n'.join(t), p)['recall'] == 1 and score_ids(c, '', p)['recall'] == 0
        assert not [x for x in ID.findall((mat.T / 'design' / c / 'docs' / 'change_requirements.md').read_text()) if x.startswith('DS-') and x in t]
    good = {'ai-applab': ['12 時間|24 時間', '3 回|5 回', '90 日|30 日', '8 文字|6 文字', '5 件|10 件', '100〜499|100〜399'],
            'CodingAgentAutomata': ['24 時間|72 時間', '10800 秒|3600 秒', '10 回|5 回', '3 回|10 回', '4 文字|6 文字', '20 件|50 件']}
    for a, vals in good.items():
        ans = '\n'.join(f'{f}|x|{v}' for (f, _, _), v in zip(mat.PLANTS[a], vals))
        assert score_review(a, ans)['found'] == 6 and score_review(a, '')['found'] == 0, score_review(a, ans)
        for f, subs, _ in mat.PLANTS[a]:
            s = (mat.T / 'review' / a / f).read_text()
            assert all(b in s for _, b in subs) and not any(x in s for x, _ in subs), f
    for b, v in mat.BUGS.items():
        s = score_bug(b, f'要件: `{v["req"][0]}`\nファイル: a/{v["files"][0]}\n原因: x')
        assert s['req_ok'] and s['file_ok'] and not score_bug(b, '')['req_ok']
        assert all(x in (mat.T / 'bug' / b / 'docs' / 'requirements.md').read_text() for x in v['req'])
        assert all(list((mat.T / 'bug' / b).rglob(x)) for x in v['files'])
    n = 0
    for p in sorted(mat.T.glob('*/*')):
        shutil.copy(HERE / 'docindex.py', p / 'docindex.py')
        ids = sorted({x for f in mat.DOCS for x in ID.findall((p / 'docs' / f).read_text())})
        out = subprocess.run([sys.executable, 'docindex.py', '--ids', ','.join(ids)], cwd=p, capture_output=True, text=True, check=True).stdout
        (p / 'docindex.py').unlink()
        blocks = dict((b.split(' ', 1)[0].strip(), b) for b in out.split('## ')[1:])
        cache = {f: (p / 'docs' / f).read_text().splitlines() for f in mat.DOCS + ('change_requirements.md',) if (p / 'docs' / f).exists()}
        for i in ids:
            m = re.search(r'(?:定義する行|ほかに書かれた行)\tdocs/(\S+?):(\d+)-(\d+)', blocks[i])
            assert m and any(i in x for x in cache[m.group(1)][int(m.group(2)) - 1:int(m.group(3))]), (p, i)
            n += 1
    print('自己確認 OK。索引で引けた ID 延べ', n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['run', 'seal', 'unseal', 'selftest'])
    ap.add_argument('--task')
    ap.add_argument('--limit', type=int, default=10)
    ap.add_argument('--parallel', type=int, default=8)
    ap.add_argument('--timeout-min', type=int, default=30)
    a = ap.parse_args()
    SEAL.mkdir(parents=True, exist_ok=True)
    if a.cmd == 'selftest':
        return selftest()
    if a.cmd in ('seal', 'unseal'):
        for p in SEALED_DIRS:
            m = p.stat().st_mode
            p.chmod(m & ~0o444 if a.cmd == 'seal' else m | 0o444)
        return 0
    if a.limit > 10 or a.parallel > 8:
        raise SystemExit('1 段階は 10 回以下、並行は 8 本以下')
    todo = [j for j in jobs(a.task) if j not in done(a.task)][:a.limit]
    log(f'開始 {a.task} {len(todo)} 回')
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        for f in cf.as_completed([ex.submit(run_one, a.task, *j, a.timeout_min) for j in todo]):
            f.result()
    if stop.is_set():
        log('上限のエラーが出たので止めた')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
