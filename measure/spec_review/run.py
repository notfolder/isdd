"""python3 run.py A1 B1 ... [--jobs 4]  結果は out/<回>.json・.jsonl"""
import json, os, shutil, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent
B = Path('/Volumes/SSD-CI/isdd-review-eval')
OUT = H / 'out'
TOOLS = 'Read,Grep,Glob,Write,Edit,Bash(grep:*),Bash(sed -n:*),Bash(ls:*),Bash(wc:*),Bash(cat:*),Bash(head:*),Bash(tail:*),Bash(find:*),Bash(diff:*)'
DENY = 'Agent,Task,WebFetch,WebSearch,Skill,Workflow'
stopped = False


def ask(wd, prompt, log, sid=None):
    global stopped
    cmd = ['claude', '-p', '--model', 'claude-haiku-5-5', '--output-format', 'stream-json', '--verbose',
           '--setting-sources', 'project', '--permission-mode', 'acceptEdits', '--allowedTools', TOOLS, '--disallowedTools', DENY]
    if sid:
        cmd += ['--resume', sid]
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE_CODE') and k != 'CLAUDECODE'}
    t = time.time()
    try:
        p = subprocess.run(cmd, cwd=wd, input=prompt, capture_output=True, text=True, timeout=45 * 60, env=env)
        out, err = p.stdout, p.stderr[-500:]
    except subprocess.TimeoutExpired as e:
        out, err = (e.stdout or b'').decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or ''), 'timeout'
    log.write_text(out)
    r, tools = {}, []
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get('type') == 'result':
            r = ev
        if ev.get('type') == 'assistant':
            tools += [json.dumps(c['input'], ensure_ascii=False)[:400] for c in ev['message']['content'] if c.get('type') == 'tool_use']
    if not r or r.get('is_error'):
        stopped = stopped or 'limit' in str(r.get('result', '')).lower()
    return {'sec': round(time.time() - t), 'sid': r.get('session_id'), 'result': r.get('result', ''), 'is_error': r.get('is_error', True),
            'cost': r.get('total_cost_usd'), 'turns': r.get('num_turns'), 'tools': tools, 'stderr': err}


def one(name):
    if stopped or (OUT / f'{name}.json').exists():
        return print(name, '飛ばした')
    wd = B / 'w' / uuid.uuid4().hex
    shutil.copytree(B / 'base', wd)
    d = {'name': name, 'wd': str(wd)}
    sid = None
    if name[0] == 'B':
        d['first'] = ask(wd, (H / 'tasks_prompt.md').read_text(), OUT / f'{name}.first.jsonl')
        sid = d['first']['sid']
        d['tasks_written'] = (wd / '.history/20261130-production-environment/tasks.md').exists()
    if name[0] == 'A' or (sid and not d['first']['is_error']):
        d['review'] = ask(wd, (H / 'review_prompt.md').read_text(), OUT / f'{name}.jsonl', sid)
    allt = [t for k in ('first', 'review') for t in d.get(k, {}).get('tools', [])]
    d['outside'] = [t for t in allt if any(x in t for x in ('/Users/', 'spec_review', str(B / 'base'), '../')) and str(wd) not in t]
    (OUT / f'{name}.json').write_text(json.dumps(d, ensure_ascii=False, indent=1))
    v = d.get('review', {})
    print(time.strftime('%H:%M'), name, '誤り' if v.get('is_error', True) else 'ok', 'first', d.get('first', {}).get('sec'), 'review', v.get('sec'), 'turns', v.get('turns'),
          'cost', d.get('first', {}).get('cost'), v.get('cost'), '外', len(d['outside']), flush=True)


OUT.mkdir(exist_ok=True)
a = sys.argv[1:]
jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else 2
names = [x for x in a if x[0] in 'AB']
with ThreadPoolExecutor(jobs) as ex:
    list(ex.map(one, names))
