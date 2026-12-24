import sys
exec(open('cplan.py').read().split("def go(k)")[0])
GE='Drag a crop box around the blue badge on the canvas.'
TIGHT=S.replace('In a game,','When asked to enclose something, start and end at its own corners, without a margin. In a game,'); assert TIGHT!=S
def run(j):
    k,g=j; m=ask(g,load('000')[2]); m[0]['content']=dict(now=S,tight=TIGHT)[k]
    t,sec,f=chat(m,'low'); n=list(map(int,re.findall(r'-?\d+',t or '')))[:4]
    if len(n)<4: return k,(t or f)[:50]
    q=[n[0]*.44,n[1]*.44,n[2]*.44,n[3]*.44]; T=[149,142,303,250]   # canvas is 440x440 pt
    return k,[round(a-b) for a,b in zip(q,T)]
J=[(k,g) for k in('now','tight') for g in(G1,GE) for _ in range(8)]
with cf.ThreadPoolExecutor(5) as p:
    for r in p.map(run,J): print(*r)
