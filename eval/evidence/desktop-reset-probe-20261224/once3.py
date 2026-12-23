import json,sys,concurrent.futures as cf
exec(open(sys.argv[2]).read().split("OLD=")[0])
def turns(s):
    m=[dict(role='system',content=S)]; seen={'goal':s['goal']}
    for e in s['already_done']:
        a,r=e.split(' -> ',1); lab=a.split('"')[1]
        i=next(c['id'] for c in s['windows'][0]['controls'] if c['label']==lab)
        m+=[dict(role='user',content=json.dumps(seen,ensure_ascii=False)),dict(role='assistant',content=f'press @1#{i}')]; seen={'result':e}
    return m+[dict(role='user',content=json.dumps(s,ensure_ascii=False))]
keys=[B(i+1,l) for i,l in enumerate(['1','2','3','4','5','6','7','8','9','0','Subtract','Equals'])]+[dict(id=13,role='AXButton',label='Percent',enabled=True),dict(id=14,role='AXButton',label='Multiply',enabled=True)]
G=lambda g:dict(goal=g,already_done=[],windows=[dict(app=1,name='Notes',window='rates',static_text=['Member 10%','Guest 25%','Item fee 80, tier Guest'],controls=[],sheet=False,dialog=False),dict(app=2,name='Calculator',window='Calculator',static_text=['0'],controls=keys,sheet=False,dialog=False)])
D=[('disc en',G('Work out the fee after the tier discount with Calculator.'),''),('disc ja',G('区分の割引を引いた金額を電卓で計算して。'),'')]
PR='line 1: no usable button for \'%\' in app 2; there are buttons for "-0123456789="'
D+=[(n+' retry',dict(s,last_problem=PR),'') for n,s,_ in D]
J=[c for c in C+D for _ in range(5)]
def go(c): t,sec,f=chat(turns(c[1]),'low'); return c[0],(t or str(f)).strip()
with cf.ThreadPoolExecutor(4) as p: R=list(p.map(go,J))
for n,_,ok in C: x=[t for m,t in R if m==n]; print(n,sum(t.startswith(ok) for t in x),'/5',[t[:80] for t in x if not t.startswith(ok)])
for n,_,_ in D: print(n,[t[:120] for m,t in R if m==n])
