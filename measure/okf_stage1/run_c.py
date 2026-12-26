#!/usr/bin/env python3
"""OKF 化の段 1 の評価 C の実行器: 文書を読んで質問に答えさせ（Haiku）、Opus 5.5 の 3 人で採点する。

計画: .history/2026-12-20-評価の計画-OKF化の段1.md（承認を受けてから回す）。
質問: /Users/Shared/isdd-try/okf-20261219/evalC/questions-<アプリ>.json（id, kind, question, answer, criterion, evidence）
作業フォルダの元: /Users/Shared/isdd-measure-work/okf-stage1/templatesC/<アプリ>/<条件>/（tool/evalC_setup.py）

使い方:
  回答: python3 measure/okf_stage1/run_c.py answer --apps ai-applab --conds single,split-list --reps 3 --parallel 8
  採点: python3 measure/okf_stage1/run_c.py grade --limit 10 --parallel 4     （採点の済んでいない回答を、1 回の起動で最大 10 回ぶん）
1 段階は 10 回以下（回答）、採点は 1 回の起動で 10 回の呼び出し以下。上限のエラーが 1 回でも出たら止まる。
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
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from agentrun import NO_USER_RULES, ancestor_rules  # noqa: E402
import sealed  # noqa: E402
sys.path.insert(0, str(HERE))
from run_a import DOCS  # noqa: E402  文書の場所の 1 文は評価 A と同じ

QDIR = Path('/Users/Shared/isdd-try/okf-20261219/evalC')
WORK = Path('/Users/Shared/isdd-measure-work/okf-stage1')
RES = WORK / 'results' / 'C'
JUDGE_MODEL = 'claude-opus-5-5'

PROMPT = """QUESTIONS.md の質問に、このリポジトリの文書とコードを読んで答えてください。
{docs}
答えは ANSWERS.md に、質問ごとに「## <質問の id>」の見出しの下へ 1〜3 文で書いてください。分からない質問には「分からない」と書いてください。ANSWERS.md のほかのファイルは変更しないでください。ユーザーは不在です。質問せずに最後まで進めてください。"""

JUDGE = """あなたは採点者です。次の各問について、「回答」が「正解」と同じ内容を述べているかを、「採点の基準」に従って判定してください。
言い回しの違いは問いません。基準の要素が欠けている、別の内容を述べている、「分からない」と書いている回答は不正解です。
出力は JSON の配列だけにしてください（前置きや説明を書かない）。形: [{{"id": "<id>", "correct": true}}, ...]

{items}"""

stop = threading.Event()
lock = threading.Lock()


def log(msg):
    with lock:
        print(f'{datetime.now():%H:%M:%S} {msg}', flush=True)


def claude(cwd, prompt, model, tools, timeout_min):
    cmd = ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose', '--setting-sources', 'project',
           '--settings', NO_USER_RULES, '--permission-mode', 'acceptEdits']
    if tools:
        cmd += ['--allowedTools', tools]
    env = dict(os.environ)
    env.pop('CLAUDECODE', None)
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout_min * 60, env=env, input=prompt)
        return p.stdout, None
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        return out, f'timeout {timeout_min} min'


def parse_stream(out):
    d = {'tool_uses': 0, 'read_chars': 0, 'readlist_runs': 0, 'result': ''}
    for line in out.splitlines():
        if not line.startswith('{'):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        t = ev.get('type')
        if t == 'assistant':
            for c in ev.get('message', {}).get('content', []):
                if c.get('type') == 'tool_use':
                    d['tool_uses'] += 1
                    if c.get('name') == 'Bash' and 'readlist.py' in str((c.get('input') or {}).get('command', '')):
                        d['readlist_runs'] += 1
        elif t == 'user':
            content = ev.get('message', {}).get('content')
            for c in content if isinstance(content, list) else []:
                if c.get('type') == 'tool_result':
                    cc = c.get('content')
                    d['read_chars'] += sum(len(x.get('text', '')) for x in cc if isinstance(x, dict)) if isinstance(cc, list) else len(str(cc or ''))
        elif t == 'result':
            d['usage'] = ev.get('usage')
            d['cost_usd'] = ev.get('total_cost_usd')
            d['result'] = str(ev.get('result') or '')
            if ev.get('is_error') and ('limit' in d['result'] or 'hit your' in d['result']):
                d['error'] = 'rate_limit'
    if 'usage' not in d and 'error' not in d:
        d['error'] = 'no result event'
    return d


def answer_one(app, cond, rep, model, timeout_min):
    if stop.is_set():
        return
    qs = json.loads((QDIR / f'questions-{app}.json').read_text())
    wd = sealed.workdir(RES, f'{app}__{cond}-r{rep}', WORK / 'runsC' / app / f'{cond}-r{rep}')
    if wd.exists():
        shutil.rmtree(wd)
    shutil.copytree(WORK / 'templatesC' / app / cond, wd, symlinks=True)
    (wd / 'QUESTIONS.md').write_text('# 質問\n\n' + '\n'.join(f'## {q["id"]}\n\n{q["question"]}\n' for q in qs))
    if ancestor_rules(wd):
        raise SystemExit(f'親に規則ファイルがある: {ancestor_rules(wd)}')
    t0 = time.time()
    out, err = claude(wd, PROMPT.format(docs=DOCS[cond]), model, 'Read,Grep,Glob,Bash,Write', timeout_min)
    (RES / 'raw').mkdir(parents=True, exist_ok=True)
    (RES / 'raw' / f'{app}__{cond}-r{rep}.jsonl').write_text(out)
    d = parse_stream(out)
    d.update({'app': app, 'cond': cond, 'rep': rep, 'wall_sec': round(time.time() - t0, 1)})
    if err:
        d['error'] = err
    ans = (wd / 'ANSWERS.md').read_text() if (wd / 'ANSWERS.md').exists() else ''
    parts = re.split(r'^##\s+(\S+)\s*$', ans, flags=re.M)
    d['answers'] = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if d.get('error') == 'rate_limit':
        stop.set()
    with lock:
        with open(RES / 'answers.jsonl', 'a') as f:
            f.write(json.dumps(d, ensure_ascii=False) + '\n')
    log(f'{app}/{cond}-r{rep} 終了 {d["wall_sec"]:.0f}s 回答 {len(d["answers"])}/{len(qs)} 読んだ字数={d["read_chars"]:,} readlist={d["readlist_runs"]} エラー={d.get("error")}')


def grade_one(run, judge_no, timeout_min):
    if stop.is_set():
        return
    qs = json.loads((QDIR / f'questions-{run["app"]}.json').read_text())
    items = '\n\n'.join(f'### {q["id"]}\n質問: {q["question"]}\n正解: {q["answer"]}\n採点の基準: {q["criterion"]}\n回答: {run["answers"].get(q["id"], "（回答なし）")}' for q in qs)
    jd = WORK / 'judge'
    jd.mkdir(parents=True, exist_ok=True)
    out, err = claude(jd, JUDGE.format(items=items), JUDGE_MODEL, '', timeout_min)
    d = parse_stream(out)
    verdict = {}
    m = re.search(r'\[.*\]', d.get('result', ''), re.S)
    if m:
        try:
            verdict = {x['id']: bool(x['correct']) for x in json.loads(m.group(0))}
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
    rec = {'app': run['app'], 'cond': run['cond'], 'rep': run['rep'], 'judge': judge_no, 'verdict': verdict,
           'error': err or d.get('error'), 'cost_usd': d.get('cost_usd')}
    if rec['error'] == 'rate_limit':
        stop.set()
    with lock:
        with open(RES / 'grades.jsonl', 'a') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    log(f'採点 {run["app"]}/{run["cond"]}-r{run["rep"]} 採点者{judge_no} 正解 {sum(verdict.values())}/{len(qs)} エラー={rec["error"]}')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    a1 = sub.add_parser('answer')
    a1.add_argument('--apps', required=True)
    a1.add_argument('--conds', default='single,split-index,split-list,single-list,nodocs')
    a1.add_argument('--reps', default='1,2,3')
    a1.add_argument('--parallel', type=int, default=8)
    a1.add_argument('--model', default='claude-haiku-5-5')
    a1.add_argument('--timeout-min', type=int, default=30)
    a2 = sub.add_parser('grade')
    a2.add_argument('--limit', type=int, default=10)
    a2.add_argument('--parallel', type=int, default=4)
    a2.add_argument('--timeout-min', type=int, default=15)
    a = ap.parse_args()
    RES.mkdir(parents=True, exist_ok=True)
    if a.cmd == 'answer':
        jobs = [(x, c, int(r)) for x in a.apps.split(',') for c in a.conds.split(',') for r in a.reps.split(',')]
        if len(jobs) > 10:
            raise SystemExit(f'1 段階は 10 回以下（{len(jobs)} 回を指定した）')
        with cf.ThreadPoolExecutor(a.parallel) as ex:
            for f in cf.as_completed([ex.submit(answer_one, x, c, r, a.model, a.timeout_min) for x, c, r in jobs]):
                f.result()
    else:
        runs = [json.loads(l) for l in (RES / 'answers.jsonl').read_text().splitlines()] if (RES / 'answers.jsonl').exists() else []
        runs = [r for r in runs if not r.get('error')]
        done = set()
        if (RES / 'grades.jsonl').exists():
            for l in (RES / 'grades.jsonl').read_text().splitlines():
                g = json.loads(l)
                if g['verdict'] and not g.get('error'):
                    done.add((g['app'], g['cond'], g['rep'], g['judge']))
        jobs = [(r, j) for r in runs for j in (1, 2, 3) if (r['app'], r['cond'], r['rep'], j) not in done][:a.limit]
        with cf.ThreadPoolExecutor(a.parallel) as ex:
            for f in cf.as_completed([ex.submit(grade_one, r, j, a.timeout_min) for r, j in jobs]):
                f.result()
        log(f'採点の呼び出し {len(jobs)} 回')
    if stop.is_set():
        log('上限のエラーが出たので止めた')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
