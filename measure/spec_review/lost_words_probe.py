import json,re,sys
sys.path.insert(0,'.')
B='/Volumes/SSD-CI/isdd-review-eval/'
def toks(s):
    s=re.sub(r'[`*]','',s)
    return set(re.findall(r'[A-Za-z][A-Za-z0-9_.-]+|\d+|[ァ-ヶー]{2,}|[一-龥]{2,}|だけ|または|以外|ただし|すべて|全部',s))
def load(b):
    return {k:open(f'{B}{b}/docs/{n}.md').read().split('\n') for k,n in(('R','requirements'),('D','detail_design'))}
tot={}
for grp,names,b in(('Haiku feed',['H1','H3','H4'],'base_feed'),('Opus feed',['J1','J2'],'base_feed'),('Haiku graph',['G1','G2','G3'],'base_graph')):
    D=load(b); c={}
    for n in names:
        rows={l.split('|')[1].strip():l for l in json.load(open(f'out/{n}.json'))['review']['result'].split('\n') if re.match(r'\| *\d',l)}
        g=[json.load(open(f'grade/{n}-{i}.json'))['rows'] for i in(1,2,3)]
        for i in g[0]:
            l=rows[i]; p=l.split('|'); kind=p[2].strip(); ok=sum(x[i]['ok'] for x in g)>=2
            if kind!='1 か所にする': c[(kind,ok)]=c.get((kind,ok),0)+1; continue
            q=dict((k,w) for k,w in re.findall(r'([RD]\d+)「(.*?)」(?=、[RD]\d+「|）\s*$)',p[4].strip()))
            m=re.search(r'残す[:：]\s*([RD]\d+)',l)
            if not m: c[('残す行なし',ok)]=c.get(('残す行なし',ok),0)+1; continue
            keep=m[1]; base=D[keep[0]][int(keep[1:])-1]; T=toks(base)|{base}
            lost={k:[t for t in toks(w) if t not in base] for k,w in q.items() if k!=keep}
            n_l=sum(map(len,lost.values()))
            for th in(0,1,2,3): 
                key=(f'失う語>{th}',ok); c[key]=c.get(key,0)+(n_l>th)
            c[('全部',ok)]=c.get(('全部',ok),0)+1
    print(grp,{f'{k[0]} {"正" if k[1] else "誤"}':v for k,v in sorted(c.items(),key=str)})
