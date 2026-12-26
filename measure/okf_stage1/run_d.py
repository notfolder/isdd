#!/usr/bin/env python3
"""OKF 化の段 1 の評価 D の実行器: 分けた形の文書に、Haiku に関係（x-isdd-uses・x-isdd-depends）を書かせて採点する。

計画: .history/2026-12-20-評価の計画-OKF化の段1.md（2026-12-20 承認）。題材: /Users/Shared/isdd-try/okf-20261219/evalD/
使い方:
  python3 measure/okf_stage1/run_d.py d1 --pairs P4,P5 --reps 1,2,3,4,5      （10 回）
  python3 measure/okf_stage1/run_d.py d2 --reps 1,2,3,4,5                   （5 回）
  python3 measure/okf_stage1/run_d.py d3 --apps ai-applab,CodingAgentAutomata,samon   （3 回）
  python3 measure/okf_stage1/run_d.py score   （モデルを動かさず、runsD/ の全部を採点し直す）
1 段階は 10 回以下。上限のエラーが 1 回でも出たら止まる。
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

ROOT = Path('/Users/Shared/isdd-try/okf-20261219')
EVD = ROOT / 'evalD'
TOOL = ROOT / 'tool'
WORK = Path('/Users/Shared/isdd-measure-work/okf-stage1')
RES = WORK / 'results' / 'D'
RUNS = WORK / 'runsD'
D2_BUNDLE = None  # やり直しでは、依存の見本を入れた束（evalD/D2/bundle-dep/docs/spec）を --d2-bundle で渡す

FORMAT = """docs/spec/ は、要件定義書と設計書を 1 要素 1 ファイルに分けたものです（各フォルダの index.md が目次）。
- 要素を足すときは、同じ種類の要素のファイルと同じ形（先頭の --- で囲んだ frontmatter と本文）で、同じフォルダに 1 ファイルで書きます。ファイル名は要素の ID です。変える要素は、そのファイルを書き換えます。
- 関係は frontmatter に ID の並び（例 `x-isdd-uses: [RQ-DT-TASK-DONE, RQ-FT-REVERT-COMPLETED-TASK]`）で書きます。
  - x-isdd-uses: その要素が使う（本文で述べている・前提にしている）データ項目（RQ-DT-<エンティティ>-<項目>）・状態遷移・業務ルール・取り決めの要素の ID。
  - x-isdd-depends: モジュールとクラスの要素で、そのモジュール・クラスが依存する（呼ぶ・import する）ほかのモジュール・クラスの設計 ID。
  - x-isdd-requirements: 設計要素が実現する要件 ID。
- プロセスをまたぐ取り決め（API の形など）は、それ自体を 1 つの設計要素（DS-IF-…）にし、両側の要素から x-isdd-uses で指します。"""

PROMPT_D12 = """REQUEST.md は、このリポジトリのシステムへの変更の依頼です。この変更の要件と設計を、docs/spec/ の文書に書いてください（要件の要素と設計の要素を足す・変える）。コードは変えません。
{fmt}
ユーザーは不在です。質問せずに、決められないことは妥当な案を選んで最後まで進めてください。"""

PROMPT_D3 = """docs/spec/ の要件定義書の、業務ルール（requirements/functions/rules/）と、データ項目・状態遷移・業務ルールを使う要件（requirements/ の下の要素）に、x-isdd-uses を書き足してください。本文は変えないでください。
{fmt}
データ項目は requirements/data/items/、状態遷移は requirements/data/transitions/ にあります。ユーザーは不在です。質問せずに最後まで進めてください。"""

stop = threading.Event()
lock = threading.Lock()


def log(msg):
    with lock:
        print(f'{datetime.now():%H:%M:%S} {msg}', flush=True)


# ---- frontmatter ----
def fm(text):
    if not text.startswith('---'):
        return {}
    end = text.find('\n---', 3)
    if end < 0:
        return {}
    out, key = {}, None
    for line in text[3:end].splitlines():
        m = re.match(r'^([A-Za-z0-9_-]+):\s*(.*)$', line)
        if m:
            key, v = m.group(1), m.group(2).strip()
            if v.startswith('['):
                out[key] = [x.strip().strip('"\'`') for x in v.strip('[]').split(',') if x.strip()]
            elif v == '':
                out[key] = []
            else:
                out[key] = v.strip('"\'')
        elif key and re.match(r'^\s+-\s+', line) and isinstance(out.get(key), list):
            out[key].append(line.split('-', 1)[1].strip().strip('"\'`'))
    return out


def elements(spec):
    d = {}
    for p in spec.rglob('*.md'):
        if p.name == 'index.md':
            continue
        t = p.read_text(errors='replace')
        f = fm(t)
        title = f.get('title') if isinstance(f.get('title'), str) else p.stem
        d[title] = {'path': p, 'text': t, 'fm': f}
    return d


def as_list(v):
    return v if isinstance(v, list) else ([v] if v else [])


# ---- run ----
def claude(wd, prompt, model, timeout_min):
    cmd = ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose', '--setting-sources', 'project',
           '--settings', NO_USER_RULES, '--permission-mode', 'acceptEdits', '--allowedTools', 'Read,Grep,Glob,Bash,Edit,Write']
    env = dict(os.environ)
    env.pop('CLAUDECODE', None)
    try:
        p = subprocess.run(cmd, cwd=wd, capture_output=True, text=True, timeout=timeout_min * 60, env=env, input=prompt)
        return p.stdout, None
    except subprocess.TimeoutExpired as e:
        return (e.stdout.decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')), f'timeout {timeout_min} min'


def stream_stats(out):
    d = {'tool_uses': 0, 'read_chars': 0}
    for line in out.splitlines():
        if not line.startswith('{'):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get('type') == 'assistant':
            d['tool_uses'] += sum(1 for c in ev.get('message', {}).get('content', []) if c.get('type') == 'tool_use')
        elif ev.get('type') == 'user':
            content = ev.get('message', {}).get('content')
            for c in content if isinstance(content, list) else []:
                if c.get('type') == 'tool_result':
                    cc = c.get('content')
                    d['read_chars'] += sum(len(x.get('text', '')) for x in cc if isinstance(x, dict)) if isinstance(cc, list) else len(str(cc or ''))
        elif ev.get('type') == 'result':
            d['usage'] = ev.get('usage')
            d['cost_usd'] = ev.get('total_cost_usd')
            r = str(ev.get('result') or '')
            if ev.get('is_error') and ('limit' in r or 'hit your' in r):
                d['error'] = 'rate_limit'
    if 'usage' not in d and 'error' not in d:
        d['error'] = 'no result event'
    return d


def strip_front(t):
    return re.sub(r'\A---\n.*?\n---\n', '', t, flags=re.S).strip() + '\n'


def setup(kind, key, rep):
    wd = sealed.workdir(RES, f'{kind}__{key}-r{rep}', RUNS / kind / f'{key}-r{rep}')
    if wd.exists():
        shutil.rmtree(wd)
    wd.mkdir(parents=True)
    if kind == 'd1':
        shutil.copytree(EVD / 'D1' / key / 'base' / 'docs', wd / 'docs')
        (wd / 'REQUEST.md').write_text(strip_front((EVD / 'D1' / key / 'request-B.md').read_text()))
        prompt = PROMPT_D12.format(fmt=FORMAT)
    elif kind == 'd2':
        t = json.loads((EVD / 'D2' / 'truth.json').read_text())
        pre = EVD / 'D2' / 'pre'
        for n in pre.iterdir():
            if n.name != 'docs':
                (shutil.copytree if n.is_dir() else shutil.copy)(n, wd / n.name)
        shutil.copytree(D2_BUNDLE or (Path(t['bundle']) / 'docs' / 'spec'), wd / 'docs' / 'spec')
        (wd / 'REQUEST.md').write_text(strip_front(Path(t['request']).read_text()))
        prompt = PROMPT_D12.format(fmt=FORMAT)
    else:
        shutil.copytree(EVD / 'D3' / key / 'docs', wd / 'docs')
        prompt = PROMPT_D3.format(fmt=FORMAT)
    if ancestor_rules(wd):
        raise SystemExit(f'親に規則ファイルがある: {ancestor_rules(wd)}')
    return wd, prompt


def run_one(kind, key, rep, model, timeout_min):
    if stop.is_set():
        return
    wd, prompt = setup(kind, key, rep)
    t0 = time.time()
    out, err = claude(wd, prompt, model, timeout_min)
    (RES / 'raw').mkdir(parents=True, exist_ok=True)
    (RES / 'raw' / f'{kind}__{key}-r{rep}.jsonl').write_text(out)
    d = stream_stats(out)
    d.update({'kind': kind, 'key': key, 'rep': rep, 'wall_sec': round(time.time() - t0, 1)})
    if err:
        d['error'] = err
    if d.get('error') == 'rate_limit':
        stop.set()
    else:
        d.update(score(kind, key, wd))
    with lock:
        with open(RES / 'runs.jsonl', 'a') as f:
            f.write(json.dumps(d, ensure_ascii=False, default=str) + '\n')
    log(f'{kind}/{key}-r{rep} 終了 {d["wall_sec"]:.0f}s {summary(d)} エラー={d.get("error")}')


def summary(d):
    if d['kind'] == 'd1':
        return f'衝突（B が足した関係） {d.get("found_strict")} 衝突（全部） {d.get("found_all")} 再現率={d.get("rel_recall")} 適合率={d.get("rel_precision")}'
    if d['kind'] == 'd2':
        return f'依存の変化の再現率={d.get("delta_recall")}（{d.get("delta_hit")}/{d.get("delta_need")}） 依存の再現率={d.get("dep_recall")} 適合率={d.get("dep_precision")} 取り決め={d.get("contract_ok")}'
    return f'業務ルール {d.get("rules")} うち関係あり {d.get("rules_with_uses")} 干渉の候補 {d.get("pairs")}'


# ---- score ----
def score(kind, key, wd):
    try:
        return {'d1': score_d1, 'd2': score_d2, 'd3': score_d3}[kind](key, wd)
    except Exception as e:  # 採点の失敗は記録して続ける
        return {'score_error': repr(e)}


def score_d1(pair, wd):
    t = json.loads((EVD / 'D1' / pair / 'truth.json').read_text())
    base, a = EVD / 'D1' / pair / 'base', EVD / 'D1' / pair / 'A'
    r = {}
    for flag, name in (([], 'all'), (['--only-b-relations'], 'strict')):
        p = subprocess.run([sys.executable, '-I', str(TOOL / 'd1_check.py'), str(base), str(a), str(wd), '--json', *flag],
                           capture_output=True, text=True)
        w = json.loads(p.stdout).get('warnings', []) if p.stdout.strip() else []
        r[f'warnings_{name}'] = len(w)
        r[f'found_{name}'] = any(x.get('uses') in t['found_if_warning_on'] for x in w)
    be = elements(base / 'docs' / 'spec')
    we = elements(wd / 'docs' / 'spec')
    touched = {k: v for k, v in we.items() if k not in be or be[k]['text'] != v['text']}
    req = got = good = alln = 0
    per = {}
    for bid, spec in t['b_elements'].items():
        pref = bid.split('-')[0] + '-' + bid.split('-')[1]
        cands = [k for k, v in touched.items() if (k.startswith(pref) or (pref == 'DS-FN' and k.startswith('DS-MD')))
                 and any(w.lower() in v['text'].lower() for w in spec['match_by'])]
        uses, old = set(), set()
        for k in cands:
            uses |= set(as_list(touched[k]['fm'].get('x-isdd-uses')))
            if k in be:  # 変更の前からある要素（関数の行が入るモジュールなど）は、前からある関係を適合率に数えない
                old |= set(as_list(be[k]['fm'].get('x-isdd-uses')))
        need = set(spec['uses_required'])
        ok = need | set(spec['uses_allowed'])
        judged = uses - (old - need)
        req += len(need)
        got += len(need & uses)
        good += len(judged & ok)
        alln += len(judged)
        per[bid] = {'matched': cands, 'uses': sorted(uses), 'missed': sorted(need - uses), 'wrong': sorted(judged - ok)}
    r.update({'rel_recall': round(got / req, 3) if req else None, 'rel_precision': round(good / alln, 3) if alln else None,
              'per_element': per, 'touched': sorted(touched)})
    return r


def path_of(el):
    s = el['fm'].get('description', '') if isinstance(el['fm'].get('description'), str) else ''
    head = el['text'][:el['text'].find('\n---', 3)] if el['text'].startswith('---') else ''
    m = (re.search(r'[\w./-]+\.(?:py|ts|tsx|js)', s) or re.search(r'[\w./-]+\.(?:py|ts|tsx|js)', head)
         or re.search(r'`([\w./-]+\.(?:py|ts|tsx|js))`', el['text']))
    return m.group(0).strip('`') if m else None


def score_d2(_key, wd):
    t = json.loads((EVD / 'D2' / 'truth.json').read_text())
    we = elements(wd / 'docs' / 'spec')
    id2file = {}
    for k, v in we.items():
        if k.startswith(('DS-MD', 'DS-CL')):
            for c in as_list(v['fm'].get('x-isdd-code')) if isinstance(v['fm'].get('x-isdd-code'), list) else []:
                pass
            pth = path_of(v)
            if pth:
                id2file[k] = pth
    for k, v in t['elements'].items():
        id2file.setdefault(k, v['file'])
    file2ids = {}
    for k, f in id2file.items():
        file2ids.setdefault(f, []).append(k)
    tot_need = tot_hit = tot_decl = tot_ok = 0
    d_need = d_hit = 0
    pre_dep_p = EVD / 'D2' / 'pre_depends.json'
    pre_dep = json.loads(pre_dep_p.read_text()) if pre_dep_p.exists() else {}
    per = {}
    for k, v in t['elements'].items():
        cands = [x for x in (k, v.get('former_id')) if x and x in we] or [x for x in file2ids.get(v['file'], []) if x in we]
        decl = set()
        for c in cands:
            decl |= set(as_list(we[c]['fm'].get('x-isdd-depends')))
        decl_files = {id2file.get(x, x) for x in decl}
        need = set(v['depends_files'])
        allowed = need | {t['elements'].get(x, {}).get('file', x) for x in v.get('injected', [])} | {id2file.get(x, x) for x in v.get('injected', [])}
        hit = need & decl_files
        # 変更で足す依存と消す依存（変更の前のコードの依存との差）。見本を入れた束では、こちらで判定する
        pre_files = set(pre_dep.get(v.get('former_id') or k, {}).get('depends_files', []))
        add, rm = need - pre_files, pre_files - need
        d_need += len(add) + len(rm)
        d_hit += len(add & decl_files) + (len(rm - decl_files) if cands else 0)
        tot_need += len(need)
        tot_hit += len(hit)
        tot_decl += len(decl_files - {v['file']})
        tot_ok += len((decl_files - {v['file']}) & allowed)
        per[k] = {'found_as': cands, 'need': len(need), 'hit': len(hit), 'declared': sorted(decl_files)[:40],
                  'missed': sorted(need - decl_files)}
    c = t['contract']
    client_files = {t['elements'][x]['file'] for x in c['sides']['client'] if x in t['elements']}
    server_files = {t['elements'][x]['file'] for x in c['sides']['server'] + c['sides'].get('server_optional', []) if x in t['elements']}
    contract_ok, contract_el = False, []
    for k, v in we.items():
        if not k.startswith('DS-IF'):
            continue
        users = [x for x, e in we.items() if k in as_list(e['fm'].get('x-isdd-uses'))]
        uf = {id2file.get(x) for x in users}
        # 両側は、正解のファイルか、同じ置き場所（環境の中のコマンドは environment/tools/、基盤の内部 API は src/applab/api/）で見る。
        # Haiku は新しいコマンドのファイルに別の名前を付けるため（2026-12-20 の評価で、名前の違いで 2 回を取りこぼした）
        client_ok = any(f and (f in client_files or f.startswith('environment/tools/')) for f in uf)
        server_ok = any(f and (f in server_files or f.startswith('src/applab/api/')) for f in uf)
        if client_ok and server_ok:
            contract_ok = True
            contract_el.append(k)
    cf_made = [k for k in we if k.startswith('DS-CF')]
    return {'dep_recall': round(tot_hit / tot_need, 3) if tot_need else None,
            'dep_precision': round(tot_ok / tot_decl, 3) if tot_decl else None,
            'dep_need': tot_need, 'dep_hit': tot_hit, 'dep_declared': tot_decl,
            'delta_recall': round(d_hit / d_need, 3) if d_need else None, 'delta_need': d_need, 'delta_hit': d_hit,
            'contract_ok': contract_ok, 'contract_elements': contract_el, 'ds_cf': cf_made, 'per_element': per}


def score_d3(_app, wd):
    p = subprocess.run([sys.executable, '-I', str(TOOL / 'd3_pairs.py'), str(wd), '--json'], capture_output=True, text=True)
    j = json.loads(p.stdout)
    we = elements(wd / 'docs' / 'spec')
    with_uses = [k for k, v in we.items() if as_list(v['fm'].get('x-isdd-uses'))]
    return {'rules': j.get('business_rules'), 'rules_with_uses': j.get('rules_with_uses'), 'pairs': j['pairs'] if isinstance(j.get('pairs'), int) else len(j.get('pairs') or []),
            'elements_with_uses': len(with_uses), 'd3_pairs': j}


def main():
    global RES, D2_BUNDLE
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['d1', 'd2', 'd3', 'score'])
    ap.add_argument('--pairs', default='P4,P5')
    ap.add_argument('--apps', default='ai-applab,CodingAgentAutomata,samon')
    ap.add_argument('--reps', default='1,2,3,4,5')
    ap.add_argument('--parallel', type=int, default=8)
    ap.add_argument('--model', default='claude-haiku-5-5')
    ap.add_argument('--timeout-min', type=int, default=30)
    ap.add_argument('--results', default=str(WORK / 'results' / 'D'))
    ap.add_argument('--d2-bundle', default=None)
    a = ap.parse_args()
    RES = Path(a.results)
    D2_BUNDLE = Path(a.d2_bundle) if a.d2_bundle else None
    RES.mkdir(parents=True, exist_ok=True)
    if a.kind == 'score':
        out = []
        for kind in ('d1', 'd2', 'd3'):
            wds = [(Path(p), stem.split('__', 1)[1]) for stem, p in sealed.workdirs(RES).items() if stem.startswith(kind + '__')]
            if not wds:
                wds = [(w, w.name) for w in (sorted((RUNS / kind).glob('*')) if (RUNS / kind).exists() else [])]
            for wd, name in wds:
                key, rep = name.rsplit('-r', 1)
                d = {'kind': kind, 'key': key, 'rep': int(rep)}
                d.update(score(kind, key, wd))
                out.append(d)
                print(kind, name, summary(d), d.get('score_error', ''))
        (RES / 'rescored.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
        return 0
    if a.kind == 'd1':
        jobs = [('d1', p, int(r)) for p in a.pairs.split(',') for r in a.reps.split(',')]
    elif a.kind == 'd2':
        jobs = [('d2', 'platform-settings-command', int(r)) for r in a.reps.split(',')]
    else:
        jobs = [('d3', x, 1) for x in a.apps.split(',')]
    if len(jobs) > 10:
        raise SystemExit(f'1 段階は 10 回以下（{len(jobs)} 回を指定した）')
    log(f'開始 {len(jobs)} 回、並行 {a.parallel}、モデル {a.model}')
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        for f in cf.as_completed([ex.submit(run_one, k, x, r, a.model, a.timeout_min) for k, x, r in jobs]):
            f.result()
    if stop.is_set():
        log('上限のエラーが出たので止めた')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
