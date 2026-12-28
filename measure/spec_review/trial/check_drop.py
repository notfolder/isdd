import json,sys,re,subprocess,os,shutil
T='/private/tmp/claude-501/s/229683884849/scratchpad/dbase';C='.history/20261130-production-environment'
shutil.rmtree(T,ignore_errors=True);shutil.copytree('/Volumes/SSD-CI/isdd-review-eval/base',T,symlinks=True)
for f in ('doc_review.py','stale_review.py'): shutil.copy(f,T+'/scripts/isdd/')
os.makedirs(f'{T}/{C}/review');d=json.load(open('out/D1.json'));open(f'{T}/{C}/review/changes.md','w').write(d['files']['changes.md'])
r=subprocess.run(['python3','scripts/isdd/stale_review.py','candidates',C],cwd=T,capture_output=True,text=True);print(r.stdout,r.stderr)
def rows(t):
    doc='';o=set()
    for l in t.split('\n'):
        if l.startswith('## '): doc=l[3:].split(':')[0]
        m=re.match(r'R\d+ (\d+) 行',l)
        if m:o.add((doc,int(m[1])))
    return o
new=rows(open(f'{T}/{C}/review/candidates.md').read())
print('正解の行',[x in new for x in (('docs/detail_design.md',847),('docs/detail_design.md',614),('docs/requirements.md',389),('docs/requirements.md',384))])
g=json.load(open('grade/D1-1.json'));res={l.split('|')[1].strip():l for l in d['review']['result'].split('\n') if re.match(r'\| \d+ ',l)}
loc=lambda l:(m:=re.search(r'\| (docs/\S+) (\d+) 行',l)) and (m[1],int(m[2]))
bad={loc(res[str(u['row'])]) for u in g['unfounded']};al={loc(l) for l in res.values()}
print('誤りのうち残る',len(bad&new),sorted(bad&new));print('ほかに除かれた「古くなる」',sorted((al-bad)-new));shutil.rmtree(T)
