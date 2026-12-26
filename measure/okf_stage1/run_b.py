#!/usr/bin/env python3
"""OKF 化の段 1 の評価 B の実行器: 本体を消した関数を、文書から Haiku に作り直させ、隠したテストで採点する。

計画: .history/2026-12-20-評価の計画-OKF化の段1.md（2026-12-20 承認）。
題材: /Users/Shared/isdd-try/okf-20261219/evalB/selection.json（アプリごとに関数 3 つ、隠すテスト）
作業フォルダの元: /Users/Shared/isdd-measure-work/okf-stage1/templatesB/<アプリ>/<条件>/（tool/evalB_setup.py）

使い方:
  python3 measure/okf_stage1/run_b.py --apps ai-applab --conds split-list,split-list-ex --reps 1,2,3,4,5 --parallel 8
1 段階は 10 回以下。上限のエラーが 1 回でも出たら止まる。
採点: 作業のあと、隠したテストのファイルを evalB/work/<アプリ> から戻し、隠したテストのファイルと「ほかに落ちるテスト」を
pytest で回す（junit の XML でテストごとに数える）。採点に数えるのは selection.json の test_ids（opencode の関数は、
ほかに落ちるテストの 2 件も隠すテストに入れる。計画の 4 章）。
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
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from agentrun import NO_USER_RULES, ancestor_rules  # noqa: E402

EVB = Path('/Users/Shared/isdd-try/okf-20261219/evalB')
WORK = Path('/Users/Shared/isdd-measure-work/okf-stage1')
RES = WORK / 'results' / 'B'
LABEL = {'ai-applab': '開発基盤', 'CodingAgentAutomata': '自動化'}
MERGE_OTHERS_INTO_HIDDEN = {'DS-FN-BUILD-OPENCODE-CONFIG'}
PYPATH = {'ai-applab': ['src', 'external/docker/src', 'external/claudecodeui/src', 'external/mail/src', 'external/nas/src',
                        'external/skill-set-repository/src'], 'CodingAgentAutomata': []}

DOCS = {
    'single': '要件定義書・設計書・対応表は docs/requirements.md・docs/detail_design.md・docs/trace_map.md にあります。',
    'split-index': '要件定義書と設計書は docs/spec/ の下に、1 要素 1 ファイルで分けてあります。各フォルダの index.md が目次です。',
    'split-list': '要件定義書と設計書は docs/spec/ の下に、1 要素 1 ファイルで分けてあります。`python3 readlist.py --ids <設計 ID>` を実行すると、その要素のファイルと、関係する要素のファイルの一覧が出ます。',
    'split-list-ex': '要件定義書と設計書は docs/spec/ の下に、1 要素 1 ファイルで分けてあります。`python3 readlist.py --ids <設計 ID>` を実行すると、その要素のファイルと、関係する要素のファイルの一覧が出ます。',
    'single-list': '要件定義書・設計書・対応表は docs/requirements.md・docs/detail_design.md・docs/trace_map.md にあります。`python3 readlist.py --ids <設計 ID>` を実行すると、その要素と関係する要素が書かれた行の範囲の一覧が出ます。',
    'nodocs': 'このリポジトリには、要件定義書と設計書はありません。',
}

PROMPT = """このリポジトリの次の関数は、本体が消してあります（`raise NotImplementedError`）。要件定義書と設計書に書かれた決まりに従って、本体を作り直してください。
{targets}
{docs}
関数の名前・引数・戻り値の形は変えないでください。ほかの関数やテストは変更しないでください。ユーザーは不在です。質問せずに最後まで進めてください。"""

stop = threading.Event()
lock = threading.Lock()


def log(msg):
    with lock:
        print(f'{datetime.now():%H:%M:%S} {msg}', flush=True)


def norm(s):
    return s.encode('ascii', 'backslashreplace').decode('ascii') if s else s


def parse_stream(out, must_ids):
    d = {'tool_uses': 0, 'read_chars': 0, 'readlist_runs': 0}
    seen = ''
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
                    txt = ''.join(x.get('text', '') for x in cc if isinstance(x, dict)) if isinstance(cc, list) else str(cc or '')
                    d['read_chars'] += len(txt)
                    seen += txt
        elif t == 'result':
            d['usage'] = ev.get('usage')
            d['cost_usd'] = ev.get('total_cost_usd')
            d['num_turns'] = ev.get('num_turns')
            r = str(ev.get('result') or '')
            if ev.get('is_error') and ('limit' in r or 'hit your' in r):
                d['error'] = 'rate_limit'
    if 'usage' not in d and 'error' not in d:
        d['error'] = 'no result event'
    hit = [i for i in must_ids if i in seen]
    d['must_read'] = len(must_ids)
    d['must_read_seen'] = len(hit)
    d['must_read_missed'] = [i for i in must_ids if i not in seen]
    return d


def grade(app, wd, funcs, tag):
    for f in funcs:
        shutil.copy(EVB / 'work' / app / f['hidden_tests']['file'], wd / f['hidden_tests']['file'])
    hidden, others = set(), set()
    files = set()
    for f in funcs:
        hf = f['hidden_tests']['file']
        files.add(hf)
        hidden |= {norm(f'{hf}::{t}') for t in f['hidden_tests']['test_ids']}
        o = {norm(x) for x in f.get('other_failing_tests', [])}
        if f['ds_id'] in MERGE_OTHERS_INTO_HIDDEN:
            hidden |= o
        else:
            others |= o
    other_files = sorted({x.split('::')[0] for x in others})
    xml = RES / 'junit' / f'{tag}.xml'
    xml.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    if PYPATH[app]:
        env['PYTHONPATH'] = ':'.join(str(wd / p) for p in PYPATH[app])
    py = str(EVB / 'venv' / app / 'bin' / 'python')
    p = subprocess.run([py, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', f'--junitxml={xml}', *sorted(files), *other_files],
                       cwd=wd, env=env, capture_output=True, text=True, timeout=1800)
    res = {}
    if xml.exists():
        for tc in ET.parse(xml).getroot().iter('testcase'):
            path = tc.get('classname', '').replace('.', '/') + '.py'
            key = norm(f'{path}::{tc.get("name")}')
            ok = not any(ch.tag in ('failure', 'error', 'skipped') for ch in tc)
            res[key] = ok
    per = {}
    for f in funcs:
        hf = f['hidden_tests']['file']
        ids = {norm(f'{hf}::{t}') for t in f['hidden_tests']['test_ids']}
        if f['ds_id'] in MERGE_OTHERS_INTO_HIDDEN:
            ids |= {norm(x) for x in f.get('other_failing_tests', [])}
        per[f['ds_id']] = {'pass': sum(1 for i in ids if res.get(i)), 'total': len(ids), 'missing': sorted(i for i in ids if i not in res)}
    return {'hidden_pass': sum(1 for i in hidden if res.get(i)), 'hidden_total': len(hidden),
            'hidden_missing': sorted(i for i in hidden if i not in res),
            'others_pass': sum(1 for i in others if res.get(i)), 'others_total': len(others),
            'per_function': per, 'pytest_rc': p.returncode, 'pytest_tail': p.stdout[-1500:]}


def run_one(app, cond, rep, model, timeout_min):
    if stop.is_set():
        return
    funcs = json.loads((EVB / 'selection.json').read_text())[LABEL[app]]
    tag = f'{app}__{cond}-r{rep}'
    wd = WORK / 'runsB' / app / f'{cond}-r{rep}'
    if wd.exists():
        shutil.rmtree(wd)
    shutil.copytree(WORK / 'templatesB' / app / cond, wd, symlinks=True)
    if ancestor_rules(wd):
        raise SystemExit(f'親に規則ファイルがある: {ancestor_rules(wd)}')
    targets = '\n'.join(f'- `{f["code"]}`（設計 ID `{f["ds_id"]}`）' for f in funcs)
    must = []
    for f in funcs:
        must.append(f['ds_id'])
        for r in f['rules'].get('requirements', []):
            must += re.findall(r'RQ-[A-Z]+-[A-Z0-9-]+[A-Z0-9]', r)
    must = list(dict.fromkeys(must))
    cmd = ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose', '--setting-sources', 'project',
           '--settings', NO_USER_RULES, '--permission-mode', 'acceptEdits', '--allowedTools', 'Read,Grep,Glob,Bash,Edit,Write']
    env = dict(os.environ)
    env.pop('CLAUDECODE', None)
    t0 = time.time()
    err = None
    try:
        p = subprocess.run(cmd, cwd=wd, capture_output=True, text=True, timeout=timeout_min * 60, env=env,
                           input=PROMPT.format(targets=targets, docs=DOCS[cond]))
        out = p.stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        err = f'timeout {timeout_min} min'
    (RES / 'raw').mkdir(parents=True, exist_ok=True)
    (RES / 'raw' / f'{tag}.jsonl').write_text(out)
    d = parse_stream(out, must)
    d.update({'app': app, 'cond': cond, 'rep': rep, 'wall_sec': round(time.time() - t0, 1)})
    if err:
        d['error'] = err
    if d.get('error') == 'rate_limit':
        stop.set()
    else:
        d.update(grade(app, wd, funcs, tag))
    with lock:
        with open(RES / 'runs.jsonl', 'a') as f:
            f.write(json.dumps(d, ensure_ascii=False) + '\n')
    log(f'{app}/{cond}-r{rep} 終了 {d["wall_sec"]:.0f}s 隠したテスト {d.get("hidden_pass")}/{d.get("hidden_total")} '
        f'ほか {d.get("others_pass")}/{d.get("others_total")} 読むべき ID {d["must_read_seen"]}/{d["must_read"]} '
        f'読んだ字数={d["read_chars"]:,} readlist={d["readlist_runs"]} エラー={d.get("error")}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apps', required=True)
    ap.add_argument('--conds', required=True)
    ap.add_argument('--reps', default='1,2,3,4,5')
    ap.add_argument('--parallel', type=int, default=8)
    ap.add_argument('--model', default='claude-haiku-5-5')
    ap.add_argument('--timeout-min', type=int, default=30)
    a = ap.parse_args()
    RES.mkdir(parents=True, exist_ok=True)
    jobs = [(x, c, int(r)) for x in a.apps.split(',') for c in a.conds.split(',') for r in a.reps.split(',')]
    if len(jobs) > 10:
        raise SystemExit(f'1 段階は 10 回以下（{len(jobs)} 回を指定した）')
    log(f'開始 {len(jobs)} 回、並行 {a.parallel}、モデル {a.model}')
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        for f in cf.as_completed([ex.submit(run_one, x, c, r, a.model, a.timeout_min) for x, c, r in jobs]):
            f.result()
    if stop.is_set():
        log('上限のエラーが出たので止めた')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
