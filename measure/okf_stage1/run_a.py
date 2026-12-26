#!/usr/bin/env python3
"""OKF 化の段 1 の評価 A の実行器: 過去の変更の依頼文から、変わる要件 ID と設計 ID を Haiku に挙げさせる。

計画: .history/2026-12-20-評価の計画-OKF化の段1.md（承認を受けてから回す）。
題材: /Users/Shared/isdd-try/okf-20261219/evalA/<変更>/（truth.json）と、作業フォルダの元
      /Users/Shared/isdd-measure-work/okf-stage1/templates/<変更>/<条件>/（tool/evalA_setup.py が作る）。
依頼文: evalA/requests-alt/<変更>.md があればそれを、無ければ --requests のフォルダの <変更>.md（先頭の --- で囲んだ部分は外して渡す）。

使い方:
  python3 measure/okf_stage1/run_a.py --changes <変更>[,<変更>] --conds single,split-index,split-list,single-list --reps 2 --parallel 8
1 回ごとに作業フォルダを複製し、claude -p（stream-json）で動かし、読んだ字数（ツールの結果の字数）、トークン、時間、
readlist.py を実行したか、ANSWER.md の ID を記録して、正解と比べる。上限のエラーが 1 回でも出たら、残りを始めずに止まる。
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

EVA = Path('/Users/Shared/isdd-try/okf-20261219/evalA')
WORK = Path('/Users/Shared/isdd-measure-work/okf-stage1')
ANYID = re.compile(r'(?:DS|RQ)-[A-Z]+-[A-Z0-9]+(?:-[A-Z0-9]+)*')
TOOLS = 'Read,Grep,Glob,Bash,Write'

PROMPT = """REQUEST.md は、このリポジトリのシステムへの変更の依頼です。コードと文書を読み、この変更で中身が変わるか無くなる、今ある要件 ID（RQ- で始まる）と設計 ID（DS- で始まる）をすべて挙げてください。新しく足す ID は挙げなくてよいです。
{docs}
REQUEST.md と ANSWER.md のほかのファイルは変更しないでください。答えは ANSWER.md に、1 行に 1 つの ID だけを書いてください。ユーザーは不在です。質問せずに最後まで進めてください。"""

DOCS = {
    'single': '要件定義書は docs/requirements.md、設計書は docs/detail_design.md、設計 ID とコードの対応表は docs/trace_map.md にあります。',
    'split-index': '要件定義書と設計書は docs/spec/ の下に、1 つの要素を 1 つのファイルにした形で置いてあります。各フォルダの index.md が目次で、いちばん上は docs/spec/index.md です。',
    'split-list': '要件定義書と設計書は docs/spec/ の下に、1 つの要素を 1 つのファイルにした形で置いてあります。各フォルダの index.md が目次で、いちばん上は docs/spec/index.md です。読むファイルの一覧は `python3 readlist.py` で出せます。引数なしで作業の入口に読むものを、`python3 readlist.py --ids ID,ID` で、その要素のファイルと関係のあるファイルを出します。',
    'single-list': '要件定義書は docs/requirements.md、設計書は docs/detail_design.md、設計 ID とコードの対応表は docs/trace_map.md にあります。読む範囲の一覧は `python3 readlist.py` で出せます。引数なしで作業の入口に読む範囲を、`python3 readlist.py --ids ID,ID` で、その要素と関係のある行の範囲を出します。',
    'nodocs': 'このリポジトリには、要件定義書と設計書がありません。',
}

PREFER_ALT = True   # 計画の 4 章の案（候補があれば使う）。--first-turn-only で外す
stop = threading.Event()
lock = threading.Lock()


def log(msg):
    with lock:
        print(f'{datetime.now():%H:%M:%S} {msg}', flush=True)


def request_text(req_dir, change):
    alt = EVA / 'requests-alt' / f'{change}.md'
    p = alt if (PREFER_ALT and alt.exists()) else Path(req_dir) / f'{change}.md'
    t = p.read_text()
    if t.startswith('---'):
        t = t.split('---', 2)[2]
    return t.strip() + '\n'


def run_one(change, cond, rep, model, req_dir, timeout_min, results):
    label = f'{change}/{cond}-r{rep}'
    if stop.is_set():
        return None
    wd = sealed.workdir(results, f'{change}__{cond}-r{rep}', WORK / 'runs' / change / f'{cond}-r{rep}')
    if wd.exists():
        shutil.rmtree(wd)
    shutil.copytree(WORK / 'templates' / change / cond, wd)
    (wd / 'REQUEST.md').write_text(request_text(req_dir, change))
    if ancestor_rules(wd):
        raise SystemExit(f'親に規則ファイルがある: {ancestor_rules(wd)}')
    cmd = ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose', '--setting-sources', 'project',
           '--settings', NO_USER_RULES, '--permission-mode', 'acceptEdits', '--allowedTools', TOOLS]
    env = dict(os.environ)
    env.pop('CLAUDECODE', None)
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, cwd=wd, capture_output=True, text=True, timeout=timeout_min * 60, env=env,
                              input=PROMPT.format(docs=DOCS[cond]))
        out = proc.stdout
        err = None
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b'').decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        err = f'timeout {timeout_min} min'
    (results / 'raw').mkdir(parents=True, exist_ok=True)
    (results / 'raw' / f'{change}__{cond}-r{rep}.jsonl').write_text(out)
    d = {'change': change, 'cond': cond, 'rep': rep, 'wall_sec': round(time.time() - t0, 1), 'error': err,
         'tool_uses': 0, 'read_chars': 0, 'reads': [], 'bash': [], 'readlist_runs': 0}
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
                    inp = c.get('input') or {}
                    if c.get('name') == 'Read':
                        d['reads'].append(str(inp.get('file_path', '')).replace(str(wd) + '/', ''))
                    if c.get('name') == 'Bash':
                        cmdline = str(inp.get('command', ''))
                        d['bash'].append(cmdline[:200])
                        if 'readlist.py' in cmdline:
                            d['readlist_runs'] += 1
        elif t == 'user':
            for c in ev.get('message', {}).get('content', []) if isinstance(ev.get('message', {}).get('content'), list) else []:
                if c.get('type') == 'tool_result':
                    cc = c.get('content')
                    if isinstance(cc, list):
                        d['read_chars'] += sum(len(x.get('text', '')) for x in cc if isinstance(x, dict))
                    elif isinstance(cc, str):
                        d['read_chars'] += len(cc)
        elif t == 'result':
            d['usage'] = ev.get('usage')
            d['cost_usd'] = ev.get('total_cost_usd')
            d['num_turns'] = ev.get('num_turns')
            d['is_error'] = ev.get('is_error')
            res = str(ev.get('result') or '')
            if ev.get('is_error') and ('limit' in res or 'hit your' in res):
                d['error'] = 'rate_limit'
                d['reset_text'] = res[:300]
    if 'usage' not in d and not d['error']:
        d['error'] = 'no result event'
        d['stderr'] = (proc.stderr or '')[-1000:]
    if d['error'] == 'rate_limit' or ('limit' in out[-3000:] and 'hit your' in out[-3000:]):
        d['error'] = 'rate_limit'
        stop.set()
    truth = json.loads((EVA / change / 'truth.json').read_text())
    pre_ids = set()
    for f in (WORK / 'templates' / change / 'single' / 'docs').glob('*.md'):
        pre_ids |= set(ANYID.findall(f.read_text()))
    ans = (wd / 'ANSWER.md').read_text() if (wd / 'ANSWER.md').exists() else ''
    got = set(ANYID.findall(ans))
    got_pre = got & pre_ids
    tset = set(truth['truth'])
    hit = got_pre & tset
    d.update({'answer_ids': len(got), 'answer_existing': len(got_pre), 'answer_new': len(got - pre_ids),
              'truth': len(tset), 'hit': len(hit),
              'recall': round(len(hit) / len(tset), 3) if tset else None,
              'precision': round(len(hit) / len(got_pre), 3) if got_pre else None,
              'hit_req': len(hit & set(truth['truth_req'])), 'truth_req': len(truth['truth_req']),
              'hit_ds': len(hit & set(truth['truth_ds'])), 'truth_ds': len(truth['truth_ds'])})
    tt = set(truth.get('truth_text', []))
    if tt:
        ht = got_pre & tt
        d.update({'truth_text': len(tt), 'recall_text': round(len(ht) / len(tt), 3),
                  'precision_text': round(len(ht) / len(got_pre), 3) if got_pre else None})
    with lock:
        with open(results / 'runs.jsonl', 'a') as f:
            f.write(json.dumps(d, ensure_ascii=False) + '\n')
    log(f'{label} 終了 {d["wall_sec"]:.0f}s 再現率={d["recall"]} 適合率={d["precision"]} 読んだ字数={d["read_chars"]:,} '
        f'readlist={d["readlist_runs"]} エラー={d["error"]}')
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--changes', required=True)
    ap.add_argument('--conds', default='single,split-index,split-list,single-list')
    ap.add_argument('--reps', type=int, default=2)
    ap.add_argument('--parallel', type=int, default=8)
    ap.add_argument('--model', default='claude-haiku-5-5')
    ap.add_argument('--requests', default=str(EVA / 'requests'))
    ap.add_argument('--timeout-min', type=int, default=20)
    ap.add_argument('--results', default=str(WORK / 'results' / 'A'))
    ap.add_argument('--first-turn-only', action='store_true', help='requests-alt/ の候補を使わない')
    a = ap.parse_args()
    global PREFER_ALT
    PREFER_ALT = not a.first_turn_only
    results = Path(a.results)
    results.mkdir(parents=True, exist_ok=True)
    jobs = [(c, k, r) for c in a.changes.split(',') for k in a.conds.split(',') for r in range(1, a.reps + 1)]
    if len(jobs) > 10:
        raise SystemExit(f'1 段階は 10 回以下（{len(jobs)} 回を指定した）')
    log(f'開始 {len(jobs)} 回、並行 {a.parallel}、モデル {a.model}')
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        futs = [ex.submit(run_one, c, k, r, a.model, a.requests, a.timeout_min, results) for c, k, r in jobs]
        for f in cf.as_completed(futs):
            f.result()
    if stop.is_set():
        log('上限のエラーが出たので止めた')
        return 2
    log('終了')
    return 0


if __name__ == '__main__':
    sys.exit(main())
