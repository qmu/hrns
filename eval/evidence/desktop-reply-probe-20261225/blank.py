# The same mid-sum moments when the calculator's display is missing, stale or in its real form.
import collections,concurrent.futures as cf
from calc import *
V={'missing':[], 'stale':['0'], 'marks':['\u200e60\u200e-\u200e15']}
def ask(j):
    v,gi=j; w,h=states(G[gi])['mid']; w['windows'][2]['static_text']=V[v]
    if v!='marks': h=[(s,(r.split(' -> ')[0]+' -> nothing visible changed') if s else r) for s,r in h]
    t,sec,f=chat(messages(w,h),'low'); return v,gi,first_error(t,w) if f=='stop' else f,round(sec,1),t
n=collections.Counter();b=collections.Counter()
with cf.ThreadPoolExecutor(2) as p:
    for r in p.map(ask,[(v,g) for v in V for g in(0,1) for _ in range(5)]): print(r,flush=True); n[r[0]]+=1; b[r[0]]+=bool(r[2])
for k in n: print(k,'unusable',b[k],'of',n[k])
