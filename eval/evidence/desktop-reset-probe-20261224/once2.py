import json,sys,concurrent.futures as cf
src=open(sys.argv[2]).read().split("OLD=")[0]
exec(src)
OLD='Do not repeat something under "already_done".'
RULE='Every step under "already_done" has really happened and its result is what you see now. A request to do something once is met by one such step, even if the same button is still there, so never repeat it unless the goal needs more.'
N=S.replace(OLD,RULE)
FIN=N+'\nWhen the listed commands complete the goal, end the list with done in the same reply.'
def sys_user(p,s): return [dict(role='system',content=p),dict(role='user',content=json.dumps(s,ensure_ascii=False))]
def last(p,s):
    t={k:v for k,v in s.items() if k not in('goal','already_done')}; t['goal']=s['goal']; t['already_done']=s['already_done']; return sys_user(p,t)
def turns(p,s):
    # history as the model's own earlier turns
    m=[dict(role='system',content=p),dict(role='user',content='Goal: '+s['goal'])]
    for e in s['already_done']:
        a,r=e.split(' -> ',1); lab=a.split('"')[1]
        i=next(c['id'] for c in s['windows'][0]['controls'] if c['label']==lab)
        m+=[dict(role='assistant',content=f'press @1#{i}'),dict(role='user',content=f'Done. {a}. Now shown: {r}')]
    m[-1]['content']+='\n'+json.dumps(s,ensure_ascii=False); return m
V={'rule+last':lambda s:last(N,s),'turns':lambda s:turns(S,s),'turns+rule':lambda s:turns(N,s)}
# extra: first plans, to see whether "done" is appended at the start
def go(j):
    v,(n,s,ok)=j; t,sec,f=chat(V[v](s),'low'); return v,n,(t or '').strip().split('\n')[0].startswith(ok),(t or str(f))[:90],round(sec,1)
J=[(v,c) for v in V for c in C for _ in range(5)]
with cf.ThreadPoolExecutor(4) as p: R=list(p.map(go,J))
for v in V:
    for n,_,_ in C:
        x=[r for r in R if r[0]==v and r[1]==n]; print(v,n,sum(r[2] for r in x),'/5',[r[3] for r in x if not r[2]][:3])
F=[(c[0],dict(c[1],already_done=[]),c[2]) for c in C if c[2]=='done']
with cf.ThreadPoolExecutor(4) as p: Q=list(p.map(lambda c:(c[0],chat(sys_user(FIN,c[1]),'low')[0]),F*3))
for q in Q: print('first plan',q)
