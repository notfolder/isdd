import json,re,shutil,subprocess,sys,os
from pathlib import Path
H=Path('/Users/notfolder/Documents/isdd/measure/spec_review'); B=Path('/Volumes/SSD-CI/isdd-review-eval'); S=Path(os.environ['S'])
sys.path.insert(0,str(H))
tot={}
for n,b in(('H1','base_feed'),('H3','base_feed'),('H4','base_feed'),('J1','base_feed'),('J2','base_feed'),('G1','base_graph'),('G2','base_graph'),('G3','base_graph')):
    w=S/'replay'/n; shutil.rmtree(w,ignore_errors=True); shutil.copytree(B/b,w)
    (w/'review').mkdir()
    d=json.load(open(H/f'out/{n}.json')); (w/'review/dup.md').write_text(d['files']['dup.md'])
    for f in('doc_review.py','topic_review.py','topic_fix.py'): shutil.copy(H/f,w/'scripts/isdd')
    o=subprocess.run([sys.executable,'scripts/isdd/topic_fix.py','findings'],cwd=w,capture_output=True,text=True); print(n,o.stdout.strip(),o.stderr[-300:])
    # 提案どおりに、写した言葉の全部を「（指し方）のとおり」に置き換える。残す行は提案に書いてある行
    code='''
import sys; sys.path.insert(0,'scripts/isdd')
import topic_fix as F,re,json
from topic_review import judged
hows={}
for _,v,ls,rule,how in judged(): hows.setdefault((v,tuple(sorted(ls))),how)
t=F.text(); out=[]; f=F.found()
for i,(v,ls,rule) in enumerate(f,1):
    m=re.search(r'残す[:：]\\s*([RD])(\\d+)',hows[v,tuple(sorted(ls))]); k=(m[1],int(m[2])) if m else None
    if v!='1 か所にする' or k not in ls: continue
    for r in sorted(ls):
        if r!=k: out.append(f"| F{i:03} | {F.name(r)} | {ls[r]} | {F.pointers(k,t)[0]} のとおり | {F.name(k)} | |")
open('review/fix.md','w').write('\\n'.join(out))
e,iss,c=F.review()
json.dump({'n':len(out),'iss':iss},open('review/iss.json','w'),ensure_ascii=False)
'''
    r=subprocess.run([sys.executable,'-c',code],cwd=w,capture_output=True,text=True)
    if r.returncode: print(r.stderr[-800:]); continue
    J=json.load(open(w/'review/iss.json')); lost={int(a[1:4]) for a,m in J['iss'] if '消える言葉' in m}
    fixed={int(x[3:6]) for x in open(w/'review/fix.md')}
    g=[json.load(open(H/f'grade/{n}-{i}.json'))['rows'] for i in(1,2,3)]
    grp='Haiku graph' if n[0]=='G' else 'Opus feed' if n[0]=='J' else 'Haiku feed'
    kinds={}
    for a,m in J['iss']:
        kk=m.split(':')[0][:28]; kinds[kk]=kinds.get(kk,0)+1
    print('  直す行',J['n'],kinds)
    for i in g[0]:
        ok=sum(x[i]['ok'] for x in g)>=2
        if int(i) in fixed:
            c=tot.setdefault((grp,'正しい' if ok else '誤り'),[0,0]); c[0]+=1; c[1]+=int(i) in lost
            if not ok and int(i) not in lost: print('   止まらない誤り',n,i)
print({f'{a} {b}':f'{y}/{x} 止まる' for (a,b),(x,y) in tot.items()})
