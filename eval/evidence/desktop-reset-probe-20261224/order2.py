import sys,re
src=open(sys.argv[2]).read().split("G=[")
exec(src[0]); exec("G=["+src[1].split("def go")[0])
OLD='"can" lists what each control accepts; use no other.'
assert OLD in S
NEW=OLD+' "keypad" lists the only characters type can enter in that window: work the sum out with those keys alone, such as subtracting the discount amount when there is no * or %.'
KEY="0123456789-="
names={**{str(d):str(d) for d in range(10)},'Subtract':'-','Equals':'='}
def msgs(s,k,problem=None):
    if k: s['windows'][2]['keypad']=KEY
    if problem: s['last_problem']=problem
    return [dict(role='system',content=S.replace(OLD,NEW) if k else S),dict(role='user',content=json.dumps(s,ensure_ascii=False))]
def expr(t):
    e=''
    for l in t.split('\n'):
        if m:=re.fullmatch(r'type @3 "(.*)"',l): e+=m[1]
        elif m:=re.fullmatch(r'press @3#(\d+)',l): e+=names.get(K[int(m[1])-1],'?'+K[int(m[1])-1])
    return e
def go(j):
    k,n=j; t,sec,f=chat(msgs(world(G[n]),k),'low'); t=t or ''; return k,n,expr(t)=='60-15=' ,expr(t) or t[:80] or f,round(sec,1)
with cf.ThreadPoolExecutor(4) as p: R=list(p.map(go,[(k,n) for k in (0,1) for n in (0,1) for _ in range(10)]))
for k in (0,1):
    x=[r for r in R if r[0]==k]; print('keypad' if k else 'now',sum(r[2] for r in x),'/',len(x),'median s',sorted(r[4] for r in x)[10],[r[3] for r in x if not r[2]])
