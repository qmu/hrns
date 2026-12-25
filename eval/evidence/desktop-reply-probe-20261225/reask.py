# After an unusable first line: is the second reply usable? Three ways to ask again.
import sys,json,collections,concurrent.futures as cf
from calc import *
MIND='\nThe last reply could not be read or was too long; think briefly and return only the required format.'
BAD={'start':('press @3#8\ntype @3 "60-15="\nwait','line 1: @3#8 cannot be used for press'),'mid':('press @3#8\ntype @3 "60-15="\nwait','line 1: @3#8 cannot be used for press')}
def ask(j):
    way,name,gi=j; w,h=states(G[gi])[name]; bad,why=BAD[name]
    if way=='turn':
        m=messages(w,h)+[dict(role='assistant',content=bad),dict(role='user',content=json.dumps(dict(last_problem=why+'. Nothing was run. Write the whole list again without it.')))]
    else:
        m=messages(w,h,why); m[0]['content']+=MIND
    t,sec,f=chat(m,'low' if way=='low' else 'minimal'); return way,name,gi,first_error(t,w) if f=='stop' else f,round(sec,1),t
jobs=[(y,s,g) for y in('now','low','turn') for s in BAD for g in(0,1) for _ in range(6)]
n=collections.Counter();b=collections.Counter()
with cf.ThreadPoolExecutor(3) as p:
    for r in p.map(ask,jobs): print(r,flush=True); n[r[:2]]+=1; b[r[:2]]+=bool(r[3])
for k in n: print(k,'unusable',b[k],'of',n[k])
