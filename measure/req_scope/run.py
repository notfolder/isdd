#!/usr/bin/env python3
"""要件の範囲・点検・索引の評価の実行器。計画: .history/2026-12-25-評価の計画-要件の範囲と点検と行範囲の索引.md（承認を受けてから回す）

  python3 measure/req_scope/materials.py                   点検の題材を作る（モデルは動かさない）
  python3 measure/req_scope/run.py setup                   変える前と後のスキルを、評価のフォルダに取り出す（モデルは動かさない）
  python3 measure/req_scope/run.py list                    段階ごとの、済んだ回と残りの回
  python3 measure/req_scope/run.py run --stage 1 --limit 10 --parallel 8     1 段階の残りを、10 回以下だけ回す
  python3 measure/req_scope/run.py seal | unseal           作業フォルダの一覧を読めなくする／戻す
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
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(HERE)]
from agentrun import NO_USER_RULES, ancestor_rules  # noqa: E402
import materials as mat  # noqa: E402

WORK = mat.WORK
VER = WORK / 'versions'
SEAL = WORK / 'sealed'
RES = WORK / 'results'
REVS = {'before': '834a4338', 'after': 'b9ef15fd', 'fix': '051ff863'}  # fix は、1 回目の評価のあとに直した版
PAIR = ('before', 'after')  # 最初の評価で比べた 2 つ
GEN, REVIEWER = 'claude-haiku-5-5', 'claude-opus-5-5'
SCENES = {  # 場面: (スキル, 場面の ID)
    'import': ('isdd-spec', 'isdd-requirements-scope-file-import-001'),
    'reverse': ('isdd-reverse-engineering', 'isdd-reverse-engineering-scope-001'),
    'decided': ('isdd-spec', 'isdd-requirements-decided-items-001'),
    'manner': ('isdd-spec', 'isdd-requirements-hearing-001'),
    'carryover': ('isdd-spec', 'isdd-requirements-design-carryover-001'),
    'vue': ('isdd-reverse-engineering', 'isdd-reverse-engineering-vue-001'),
    'bug-code': ('isdd-spec', 'isdd-bugfix-code-error-001'),
    'bug-req': ('isdd-spec', 'isdd-bugfix-missing-requirement-001'),
    'ops-event': ('isdd-operations', 'isdd-operations-event-import-failed-001'),
    'ops-month': ('isdd-operations', 'isdd-operations-periodic-monthly-check-001'),
}
REVIEWS = ('seeded', 'approve', 'fixed', 'samon', 'seeded2')  # approve は、seeded と同じ文書に 4 本目を貼る
STAGES = {
    1: [(s, 'before', r) for r in range(1, 6) for s in ('import', 'reverse')],
    2: [(s, 'after', r) for r in range(1, 6) for s in ('import', 'reverse')],
    3: [(s, v, r) for r in range(1, 6) for s in ('seeded', 'approve', 'fixed') for v in PAIR],
    4: [(s, v, r) for r in range(1, 6) for s in ('decided', 'manner', 'carryover', 'vue') for v in ('before', 'fix')],
    5: [(s, v, r) for r in range(1, 6) for s in ('bug-code', 'bug-req', 'ops-event', 'ops-month') for v in PAIR],
    6: [('samon', v, r) for r in range(1, 4) for v in PAIR],
    7: [('reverse', 'fix', r) for r in range(1, 6)],
    8: [('seeded2', v, r) for r in range(1, 6) for v in ('after', 'fix')],
    9: [('ops-event', v, r) for r in range(6, 11) for v in ('before', 'fix')],
    10: [('carryover', v, r) for r in range(6, 16) for v in ('before', 'fix')],
}
LIMIT = re.compile(r'hit your .{0,30}limit|usage limit|session limit|weekly limit|rate.?limit|429', re.I)
TOOLS = ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Skill', 'Agent', 'TodoWrite'] + [
    f'Bash({c}:*)' for c in ('python3', 'grep', 'rg', 'sed', 'awk', 'cat', 'ls', 'wc', 'head', 'tail', 'find', 'diff', 'sort', 'uniq',
                             'git log', 'git show', 'git diff', 'git status', 'git blame')]
stop = threading.Event()
lock = threading.Lock()


def log(msg):
    with lock:
        print(f'{datetime.now():%H:%M:%S} {msg}', flush=True)


def setup():
    """変える前と後のスキルを取り出す。評価の場面・採点・実行器は、どちらも今のものを使う"""
    for name, rev in REVS.items():
        if rev is None:
            continue
        d = VER / name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        tar = subprocess.run(['git', '-C', str(REPO), 'archive', rev, 'skills', 'shared', 'tools', 'LICENSE'], check=True, capture_output=True).stdout
        subprocess.run(['tar', '-x', '-C', str(d)], input=tar, check=True)
        (d / 'evals').mkdir()
        for skill in sorted({s for s, _ in SCENES.values()}) + ['_graders']:
            shutil.copytree(REPO / 'evals' / skill, d / 'evals' / skill, ignore=shutil.ignore_patterns('__pycache__', 'artifacts*'))
        shutil.copy(REPO / 'evals/run-claude-code.py', d / 'evals')
        print(name, rev, subprocess.run([sys.executable, str(d / 'tools/build_skills.py'), '--check'], capture_output=True, text=True).returncode)
    SEAL.mkdir(exist_ok=True)


def seal(on):
    for p in (WORK.parent, WORK, SEAL, VER, mat.T):
        m = p.stat().st_mode
        p.chmod(m & ~0o444 if on else m | 0o444)
        print(oct(p.stat().st_mode & 0o777), p)


def prompt_line(ver, flow, number):
    """その版の点検の依頼文。number は 1〜4 か 'diff'"""
    code = f"import sys;sys.path.insert(0,{str(VER / ver / 'shared/scripts')!r});import rq_integrity_checker as r,json;print(json.dumps(r.review_prompts({flow!r})))"
    lines = json.loads(subprocess.run([sys.executable, '-B', '-c', code], check=True, capture_output=True, text=True).stdout)
    head = '差分の確かめ: ' if number == 'diff' else f'{number}. '
    return next(x for x in lines if x.startswith(head)).removeprefix('' if number == 'diff' else head)


def prepare_review(item, ver):
    wd = SEAL / uuid.uuid4().hex
    shutil.copytree(mat.T / ('seeded' if item == 'approve' else item), wd)
    base = wd / 'review_base.md'
    if base.exists():
        base.rename(wd / '.history' / 'review_base.md') if ver != 'before' else base.unlink()
    shutil.copytree(VER / ver / 'skills', wd / '.claude/skills', ignore=shutil.ignore_patterns('__pycache__', 'evals'))
    for a in (['init', '-q', '-b', 'main'], ['config', 'user.email', 'eval@example.com'], ['config', 'user.name', 'eval'], ['add', '-A'],
              ['commit', '-q', '--no-verify', '-m', '最初の状態']):
        subprocess.run(['git', *a], cwd=wd, check=True, capture_output=True)
    return wd


def review_prompt(item, ver):
    if item == 'samon':
        return prompt_line(ver, 'change', 1) + f'\n\n変更要件定義書は {mat.SAMON_CHANGE}/change_requirements.md です。'
    if item == 'approve':
        return prompt_line(ver, 'new', 4)
    return prompt_line(ver, 'new', 'diff' if item == 'fixed' and ver != 'before' else 1)


def run_review(item, ver, rep, out):
    wd = prepare_review(item, ver)
    doc = wd / (f'{mat.SAMON_CHANGE}/change_requirements.md' if item == 'samon' else 'docs/requirements.md')
    before = doc.read_text()
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
    env['ISDD_EXT_NO_USER'] = '1'
    cmd = ['claude', '-p', '--model', REVIEWER, '--output-format', 'stream-json', '--verbose', '--setting-sources', 'project', '--settings', NO_USER_RULES,
           '--strict-mcp-config', '--permission-mode', 'acceptEdits', '--allowedTools', ','.join(TOOLS)]
    err = None
    try:
        p = subprocess.run(cmd, cwd=wd, input=review_prompt(item, ver), capture_output=True, text=True, timeout=3600, env=env)
        raw = p.stdout
    except subprocess.TimeoutExpired as e:
        raw, err = (e.stdout or b'').decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or ''), 'timeout'
    (out / 'stream.jsonl').write_text(raw)
    r = next((x for x in map(json.loads, (y for y in reversed(raw.splitlines()) if y.startswith('{'))) if x.get('type') == 'result'), {})
    if err is None and (not r or r.get('is_error')):
        err = str(r.get('result') or raw[-300:])[:300]
    (out / 'before.md').write_text(before)
    (out / 'after.md').write_text(doc.read_text())
    (out / 'report.md').write_text(r.get('result') or '')
    return {'cost_usd': r.get('total_cost_usd'), 'turns': r.get('num_turns'), 'error': err, 'workspace': str(wd)}


def run_scene(item, ver, rep, out):
    skill, tid = SCENES[item]
    env = {**os.environ, 'TMPDIR': str(SEAL)}
    cmd = ['uv', 'run', '--quiet', '--with', 'pyyaml', 'python3', str(VER / ver / 'evals/run-claude-code.py'), skill, '--task', tid, '--attempts', '1',
           '--model', GEN, '--out', str(out), '--keep-workspaces', '--min-free-gb', '5']
    p = subprocess.run(cmd, cwd=VER / ver, capture_output=True, text=True, env=env)
    (out / 'log.txt').write_text(p.stdout + p.stderr)
    a = out / skill / tid / 'attempt-1'
    if not (a / 'result.json').exists():
        return {'error': (p.stdout + p.stderr)[-300:], 'cost_usd': None}
    r, t = json.loads((a / 'result.json').read_text()), json.loads((a / 'transcript.json').read_text())
    bad = next((str(x['response'])[:300] for x in t if x['is_error']), None)
    unread = [g['detail'][:200] for g in r['grades'] if '判定が読めない' in g['detail']]
    log_files = list((Path.home() / '.claude/projects').glob(f"*/{r['session_id']}.jsonl"))
    calls = log_files[0].read_text() if log_files else ''
    index = len(re.findall(r'"command":\s*"(?:\\.|[^"\\])*doc_index\.py', calls))
    return {'pass': r['pass'], 'failed': [g['name'] for g in r['grades'] if not g['pass']], 'error': bad or (unread[0] if unread else None),
            'cost_usd': round(sum(x.get('cost_usd') or 0 for x in t), 3), 'index_calls': index, 'workspace': r['workspace']}


def finished():
    f = RES / 'runs.jsonl'
    return [r for r in map(json.loads, f.read_text().splitlines()) if not r['error']] if f.exists() else []


def one(stage, item, ver, rep):
    if stop.is_set():
        return
    out = RES / 'raw' / f'{item}__{ver}-r{rep}'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    log(f'開始 {item} {ver} {rep}')
    t = time.time()
    try:
        r = (run_review if item in REVIEWS else run_scene)(item, ver, rep, out)
    except Exception as e:  # 1 回の失敗で、ほかの回の記録を失わない
        r = {'error': f'{type(e).__name__}: {e}'[:300], 'cost_usd': None}
    r = {'stage': stage, 'item': item, 'ver': ver, 'rep': rep, 'minutes': round((time.time() - t) / 60, 1), **r}
    if r['error'] and LIMIT.search(r['error']):
        stop.set()
    with lock, open(RES / 'runs.jsonl', 'a') as f:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
    log(f"終了 {item} {ver} {rep} {r['minutes']}分 {r['cost_usd']}ドル 合格={r.get('pass')} 落ちた採点={r.get('failed')} エラー={r['error']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['setup', 'list', 'run', 'seal', 'unseal'])
    ap.add_argument('--stage', type=int, choices=STAGES)
    ap.add_argument('--limit', type=int, default=10)
    ap.add_argument('--parallel', type=int, default=8)
    a = ap.parse_args()
    if a.cmd == 'setup':
        return setup()
    if a.cmd in ('seal', 'unseal'):
        return seal(a.cmd == 'seal')
    done = {(r['item'], r['ver'], r['rep']) for r in finished()}
    if a.cmd == 'list':
        for n, jobs in STAGES.items():
            print(f'段階 {n}: 全 {len(jobs)} 回、済み {sum(j in done for j in jobs)} 回')
        return
    assert a.stage and all((VER / v).exists() for _, v, _ in STAGES[a.stage])
    assert a.limit <= 10 and a.parallel <= 8 and not ancestor_rules(SEAL / 'x')
    RES.mkdir(exist_ok=True)
    jobs = [j for j in STAGES[a.stage] if j not in done][:a.limit]
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        list(ex.map(lambda j: one(a.stage, *j), jobs))
    log(f"段階 {a.stage}: {len(jobs)} 回を終えた。{'上限のエラーで止めた' if stop.is_set() else ''}")
    return 2 if stop.is_set() else 0


if __name__ == '__main__':
    sys.exit(main())
