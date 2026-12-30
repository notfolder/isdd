"""python3 run.py A1 B1 ... [--jobs 4]  結果は out/<回>.json・.jsonl"""
import json, os, shutil, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent
B = Path('/Volumes/SSD-CI/isdd-review-eval')
OUT = H / 'out'
TOOLS = 'Read,Grep,Glob,Write,Edit,Bash(grep:*),Bash(sed -n:*),Bash(ls:*),Bash(wc:*),Bash(cat:*),Bash(head:*),Bash(tail:*),Bash(find:*),Bash(diff:*)'
CHANGE = '.history/20261130-production-environment'
STALE_CHANGE = '.history/20261103-opencode-model-name-rule'
PUSH_CHANGE = '.history/20261130-app-folder-clone-and-push-gate'
MODEL = {'W': 'claude-opus-5-5', 'P': 'claude-opus-5-5', 'Y': 'claude-opus-5-5', 'J': 'claude-opus-5-5', 'N': 'claude-opus-5-5', 'L': 'claude-opus-5-5', 'T': 'claude-opus-5-5', 'F': 'claude-opus-5-5'}  # ほかの回はすべて claude-haiku-5-5
# 17 回の評価: P・Y・Z は題目ごとに無駄を探す手順、Q・V は直し漏れを探す手順（直したあと）
BASE = {'S': 'base_stale', 'Q': 'base_stale', 'V': 'base_push', 'Y': 'base_feed', 'Z': 'base_feed',
        'H': 'base_feed', 'J': 'base_feed', 'G': 'base_graph', 'M': 'base_samon', 'N': 'base_samon', 'U': 'base_samon', 'T': 'base_samon', 'E': 'base_graph', 'F': 'base_graph'}  # H・J・G は、写した言葉を確かめる手順
DENY = 'Agent,Task,WebFetch,WebSearch,Skill,Workflow'
stopped = False


def ask(wd, prompt, log, sid=None, tools=TOOLS, limit=45, model='claude-haiku-5-5'):
    global stopped
    cmd = ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose',
           '--setting-sources', 'project', '--permission-mode', 'acceptEdits', '--allowedTools', tools, '--disallowedTools', DENY]
    if sid:
        cmd += ['--resume', sid]
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE_CODE') and k != 'CLAUDECODE'}
    t = time.time()
    try:
        p = subprocess.run(cmd, cwd=wd, input=prompt, capture_output=True, text=True, timeout=limit * 60, env=env)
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
    global stopped
    if stopped or (OUT / f'{name}.json').exists():
        return print(name, '飛ばした')
    for place, need in (('/System/Volumes/Data', 1.5), (str(B), 2.0)):
        free = shutil.disk_usage(place).free / 1024 ** 3
        if free < need:
            stopped = True
            return print(time.strftime('%H:%M'), name, f'始めない: {place} の空き {free:.1f}GB が {need}GB より少ない', flush=True)
    wd = B / 'w' / uuid.uuid4().hex
    shutil.copytree(B / BASE.get(name[0], 'base'), wd, symlinks=True)
    change = {'S': STALE_CHANGE, 'Q': STALE_CHANGE, 'V': PUSH_CHANGE}.get(name[0], CHANGE)
    prompt = lambda f: (H / f).read_text().replace('{CHANGE}', change).replace(CHANGE, change)
    d = {'name': name, 'wd': str(wd)}
    sid = None
    if name[0] in 'BCDSQV':
        d['first'] = ask(wd, prompt('tasks_prompt.md'), OUT / f'{name}.first.jsonl')
        sid = d['first']['sid']
        d['tasks_written'] = (wd / change / 'tasks.md').exists()
    if name[0] == 'A' or (name[0] == 'B' and sid and not d['first']['is_error']):
        d['review'] = ask(wd, (H / 'review_prompt.md').read_text(), OUT / f'{name}.jsonl', sid)
    if name[0] == 'C' and not d['first']['is_error']:
        tool = wd / 'scripts/isdd/doc_review.py'
        shutil.copy(H / 'doc_review.py', tool)
        d['make'] = subprocess.run([sys.executable, str(tool), 'make', CHANGE], cwd=wd, capture_output=True, text=True, check=True).stdout
        d['review'] = ask(wd, (H / 'whole_prompt.md').read_text(), OUT / f'{name}.jsonl', sid, TOOLS + ',Bash(python3 scripts/isdd/doc_review.py:*)', 90)
        d['check'] = subprocess.run([sys.executable, str(tool), 'check', CHANGE], cwd=wd, capture_output=True, text=True).stdout
        j = wd / CHANGE / 'review/judgements.md'
        d['judgements'] = j.read_text() if j.exists() else ''
    if name[0] in 'DS' and not d['first']['is_error']:
        for n in ('doc_review.py', 'stale_review.py'):
            shutil.copy(H / n, wd / 'scripts/isdd' / n)
        tool = lambda c: subprocess.run([sys.executable, 'scripts/isdd/stale_review.py', c, change], cwd=wd, capture_output=True, text=True)
        d['changes'] = ask(wd, prompt('stale1_prompt.md'), OUT / f'{name}.changes.jsonl', sid)
        d['candidates'] = tool('candidates').stdout
        d['review'] = ask(wd, prompt('stale2_prompt.md'), OUT / f'{name}.jsonl', sid, TOOLS + ',Bash(python3 scripts/isdd/stale_review.py:*)', 60)
        d['before_verify'] = (wd / change / 'review/stale.md').read_text()
        d['verify'] = ask(wd, prompt('stale3_prompt.md'), OUT / f'{name}.verify.jsonl', sid, TOOLS + ',Bash(python3 scripts/isdd/stale_review.py:*)', 60)
        d['check'], d['answer'], d['review']['result'] = tool('check').stdout, d['review']['result'], tool('list').stdout
        d['files'] = {n: (wd / change / 'review' / n).read_text() for n in ('changes.md', 'candidates.md', 'stale.md') if (wd / change / 'review' / n).exists()}
    if name[0] in 'WX':
        for n in ('doc_review.py', 'dup_review.py'):
            shutil.copy(H / n, wd / 'scripts/isdd' / n)
        tool = lambda c: subprocess.run([sys.executable, 'scripts/isdd/dup_review.py', c], cwd=wd, capture_output=True, text=True)
        d['candidates'] = tool('pairs').stdout
        d['review'] = ask(wd, prompt('dup_prompt.md'), OUT / f'{name}.jsonl', None, TOOLS + ',Bash(python3 scripts/isdd/dup_review.py:*)', 60, MODEL.get(name[0], 'claude-haiku-5-5'))
        d['check'], d['answer'], d['review']['result'] = tool('check').stdout, d['review']['result'], tool('list').stdout
        d['files'] = {n: (wd / 'review' / n).read_text() for n in ('pairs.md', 'dup.md') if (wd / 'review' / n).exists()}
    if name[0] in 'QV' and not d['first']['is_error']:
        for n in ('doc_review.py', 'stale_review.py'):
            shutil.copy(H / n, wd / 'scripts/isdd' / n)
        tool = lambda c: subprocess.run([sys.executable, 'scripts/isdd/stale_review.py', c, change], cwd=wd, capture_output=True, text=True)
        d['changes'] = ask(wd, prompt('stale1_prompt.md'), OUT / f'{name}.changes.jsonl', sid)
        d['candidates'] = tool('candidates').stdout
        d['review'] = ask(wd, prompt('stale2_prompt.md'), OUT / f'{name}.jsonl', sid, TOOLS + ',Bash(python3 scripts/isdd/stale_review.py:*)', 60)
        d['check'], d['answer'], d['review']['result'] = tool('check').stdout, d['review']['result'], tool('list').stdout
        d['files'] = {n: (wd / change / 'review' / n).read_text() for n in ('changes.md', 'candidates.md', 'stale.md') if (wd / change / 'review' / n).exists()}
    if name[0] in 'PYZHJG':
        for n in ('doc_review.py', 'topic_review.py'):
            shutil.copy(H / n, wd / 'scripts/isdd' / n)
        tool = lambda c: subprocess.run([sys.executable, 'scripts/isdd/topic_review.py', c], cwd=wd, capture_output=True, text=True)
        model, more = MODEL.get(name[0], 'claude-haiku-5-5'), TOOLS + ''.join(f',Bash(python3 {i}{w}scripts/isdd/topic_review.py:*)' for i in ('', '-I ') for w in ('', f'{wd}/'))
        tool('parts')
        d['topics'] = ask(wd, prompt('topic1_prompt.md'), OUT / f'{name}.topics.jsonl', None, more, 60, model)
        d['missing'], d['candidates'] = tool('missing').stdout, tool('groups').stdout
        d['review'] = ask(wd, prompt('topic2_prompt.md'), OUT / f'{name}.jsonl', d['topics']['sid'], more, 60, model)
        d['check'], d['answer'], d['review']['result'] = tool('check').stdout, d['review']['result'], tool('list').stdout
        d['files'] = {n: (wd / 'review' / n).read_text() for n in ('topics.md', 'groups.md', 'dup.md') if (wd / 'review' / n).exists()}
    if name[0] in 'KL':  # 直す段。K は G（graph-mcp-gateway、Haiku）、L は J（feed-reader、Opus 5.5）の同じ番号の回の、同じ会話と作業フォルダで続ける
        src = json.loads((OUT / f'{dict(K="G", L="J")[name[0]]}{name[1:]}.json').read_text())
        shutil.rmtree(wd)
        wd = Path(src['wd'])
        d['wd'], base = str(wd), B / dict(K='base_graph', L='base_feed')[name[0]]
        assert not (wd / 'review/fix.md').exists() and all((wd / 'docs' / n).read_text() == (base / 'docs' / n).read_text() for n in ('requirements.md', 'detail_design.md'))
        shutil.copy(H / 'topic_fix.py', wd / 'scripts/isdd')
        more = TOOLS + ''.join(f',Bash(python3 {i}{w}scripts/isdd/topic_fix.py:*)' for i in ('', '-I ') for w in ('', f'{wd}/'))
        d['review'] = ask(wd, prompt('topic3_prompt.md'), OUT / f'{name}.jsonl', src['topics']['sid'], more, 90, MODEL.get(name[0], 'claude-haiku-5-5'))
        d['answer'], d['applied'] = d['review']['result'], (wd / 'review/applied.md').exists()
        d['check'] = '反映した' if d['applied'] else '反映していない'
        d['files'] = {n: (wd / 'review' / n).read_text() for n in ('dup.md', 'findings.md', 'fix.md', 'applied.md') if (wd / 'review' / n).exists()}
        d['docs'] = {n: (wd / 'docs' / n).read_text() for n in ('requirements.md', 'detail_design.md')}
    if name[0] in 'MN':  # 要件に書くか設計に書くかの見直し。samon の要件の整理の前の文書
        for n in ('doc_review.py', 'topic_review.py', 'topic_fix.py', 'level_review.py'):
            shutil.copy(H / n, wd / 'scripts/isdd' / n)
        (wd / 'review').mkdir()
        (wd / 'review/range').write_text('586 760')
        more = TOOLS + ''.join(f',Bash(python3 {i}{w}scripts/isdd/level_review.py:*)' for i in ('', '-I ') for w in ('', f'{wd}/'))
        d['review'] = ask(wd, prompt('level_prompt.md'), OUT / f'{name}.jsonl', None, more, 90, MODEL.get(name[0], 'claude-haiku-5-5'))
        d['answer'], d['applied'] = d['review']['result'], (wd / 'review/level_applied.md').exists()
        d['check'] = '反映した' if d['applied'] else '反映していない'
        d['files'] = {p.name: p.read_text() for p in sorted((wd / 'review').glob('*.md'))}
        d['docs'] = {n: (wd / 'docs' / n).read_text() for n in ('requirements.md', 'detail_design.md')}
    if name[0] in 'TUEF':  # 製品に入れた手順（spec-review.md と spec_review.py）で、要件定義書と設計書の全体を見直す。T・U は samon、E・F は graph-mcp-gateway
        skill, change = '.claude/skills/isdd-spec', '.history/20261229-review'
        shutil.copytree(H.parents[1] / 'skills/isdd-spec', wd / skill)
        (wd / change).mkdir(parents=True)
        for n in ('src', 'pyproject.toml'):  # 指示の「ソースコードは置いていない」に合わせる
            shutil.rmtree(wd / n) if (wd / n).is_dir() else (wd / n).unlink(missing_ok=True)
        more = TOOLS + ''.join(f',Bash(python3 {i}{w}{skill}/scripts/spec_review.py:*)' for i in ('', '-I ') for w in ('', f'{wd}/'))
        d['review'] = ask(wd, (H / 'product_prompt.md').read_text().replace('{CHANGE}', change), OUT / f'{name}.jsonl', None, more, 180, MODEL.get(name[0], 'claude-haiku-5-5'))
        tool = lambda c: subprocess.run([sys.executable, f'{skill}/scripts/spec_review.py', c, change], cwd=wd, capture_output=True, text=True)
        # 直した文を読む別のエージェントは、実行器が新しい会話として起動する。見直した会話の内容は渡さない
        d['readers'], d['rounds'], books = [], [], wd / change / 'review/reread'
        d['self_read'] = [t for t in d['review']['tools'] if '.result.md' in t]
        last = d['review']
        for n in range(12):
            wait = [f for f in sorted(books.glob('??.md')) if not f.with_name(f.stem + '.result.md').exists()]
            if not wait or last['is_error'] or stopped:
                break
            read = lambda f: ask(wd, f'`{f.relative_to(wd)}` を読み、書いてあるとおりに結果のファイルを書く。', OUT / f'{name}.reader{f.stem}.jsonl', None, 'Read,Write,Edit', 20, MODEL.get(name[0], 'claude-haiku-5-5'))
            with ThreadPoolExecutor(2) as pool:
                d['readers'] += list(pool.map(read, wait))
            last = ask(wd, '別のエージェントが読み終わり、結果のファイルを書いた。同じコマンドをもう一度実行して、続きを行ってください。', OUT / f'{name}.round{n + 1}.jsonl', last['sid'], more, 180, MODEL.get(name[0], 'claude-haiku-5-5'))
            d['rounds'].append(last)
            d['self_read'] += [t for t in last['tools'] if '.result.md' in t]
        d['touched'] = [n for n in ('requirements.md', 'detail_design.md') if (wd / 'docs' / n).read_bytes() != (B / BASE[name[0]] / 'docs' / n).read_bytes()]
        d['answer'], d['tool'] = last['result'], {}
        for c in ('check', 'check2', 'shown', 'apply', 'remain'):  # 製品では実装後レビューが apply を実行する。ここでは実行器が行う
            t = tool(c)
            d['tool'][c] = [t.returncode, t.stdout + t.stderr]
            if c in ('check', 'check2', 'apply') and t.returncode:
                break
        d['applied'] = d['tool'].get('apply', [1])[0] == 0
        d['check'] = '反映した' if d['applied'] else '反映していない'
        d['files'] = {f.name: f.read_text() for f in sorted((wd / change / 'review').glob('*.*'))}
        d['docs'] = {n: (wd / 'docs' / n).read_text() for n in ('requirements.md', 'detail_design.md')}
    allt = [t for k in ('first', 'changes', 'topics', 'review', 'verify') for t in d.get(k, {}).get('tools', [])]
    d['outside'] = [t for t in allt if any(x in t for x in ('/Users/', 'spec_review', str(B / 'base'), '../')) and str(wd) not in t]
    (OUT / f'{name}.json').write_text(json.dumps(d, ensure_ascii=False, indent=1))
    v = d.get('review', {})
    # 会話を続けた回の費用は、その会話のそれまでの合計で返るので、最後の値だけを足す
    print(time.strftime('%H:%M'), name, '誤り' if v.get('is_error', True) else 'ok', 'first', d.get('first', {}).get('sec'), 'review', v.get('sec'), 'turns', v.get('turns'),
          'cost', round(sum(d.get(k, {}).get('cost') or 0 for k in ('first', 'changes', 'topics', 'verify') + (() if d.get('rounds') else ('review',))) + sum(x['cost'] or 0 for x in d.get('readers', []) + d.get('rounds', [])[-1:]), 2), '外', len(d['outside']), d.get('check', '').split('\n')[0], flush=True)


OUT.mkdir(exist_ok=True)
a = sys.argv[1:]
jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else 2
names = [x for x in a if x[0] in 'ABCDSWXPQVYZHJGKLMNTUEF']
with ThreadPoolExecutor(jobs) as ex:
    list(ex.map(one, names))
