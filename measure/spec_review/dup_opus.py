"""2 回目（E2）と同じスクリプトと指示を、モデルだけ claude-opus-5-5 に変えて 1 回流す。原因を調べるためで、合否に数えない。結果は out/F1.json"""
import json, shutil, subprocess, sys, uuid
sys.argv = ['run.py']
import run
real = subprocess.run
def swap(cmd, *a, **k):
    if cmd[0] == 'claude':
        cmd = [x.replace('claude-haiku-5-5', 'claude-opus-5-5') for x in cmd]
    return real(cmd, *a, **k)
run.subprocess.run = swap
wd = run.B / 'w' / uuid.uuid4().hex
shutil.copytree(run.B / 'base_caa', wd)
shutil.copy(run.H / 'doc_review.py', wd / 'scripts/isdd/doc_review.py')
shutil.copy(run.H / 'trial/dup_review_E2.py', wd / 'scripts/isdd/dup_review.py')
tool = lambda c: real([sys.executable, 'scripts/isdd/dup_review.py', c], cwd=wd, capture_output=True, text=True).stdout
d = {'name': 'F1', 'wd': str(wd), 'candidates': tool('pairs')}
d['review'] = run.ask(wd, (run.H / 'trial/dup1_prompt_E2.md').read_text(), run.OUT / 'F1.jsonl', None, run.TOOLS + ',Bash(python3 scripts/isdd/dup_review.py:*)', 60)
d['check'], d['answer'], d['review']['result'] = tool('check'), d['review']['result'], tool('list')
d['files'] = {n: (wd / 'review' / n).read_text() for n in ('pairs.md', 'dup.md') if (wd / 'review' / n).exists()}
d['outside'] = [t for t in d['review']['tools'] if any(x in t for x in ('/Users/', 'spec_review', '../')) and str(wd) not in t]
(run.OUT / 'F1.json').write_text(json.dumps(d, ensure_ascii=False, indent=1))
print('誤り' if d['review']['is_error'] else 'ok', d['review']['sec'], '秒 外', len(d['outside']), d['candidates'], d['check'], d['answer'][:300])
