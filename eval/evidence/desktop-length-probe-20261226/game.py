# One move of a 4x4 number game: is a move at least effort as usable as one at low effort, and how long does each take?
from common import *
def slide(b,d):
    g=[b[i*4:i*4+4] for i in range(4)]
    if d in('up','down'): g=[list(x) for x in zip(*g)]
    o=[]
    for r in g:
        r=[x for x in (r if d in('left','up') else r[::-1]) if x]; n=[]
        while r:
            if len(r)>1 and r[0]==r[1]: n.append(r[0]*2); r=r[2:]
            else: n.append(r.pop(0))
        n+=[0]*(4-len(n)); o.append(n if d in('left','up') else n[::-1])
    if d in('up','down'): o=[list(x) for x in zip(*o)]
    return [x for r in o for x in r]
random.seed(7); B=[]
for k in range(6):
    b=[0]*16
    for i in random.sample(range(16),2): b[i]=2
    for _ in range(6+7*k):
        m=[d for d in('left','down','right','up') if slide(b,d)!=b]
        if not m: break
        b=slide(b,m[0]); b[random.choice([i for i in range(16) if not b[i]])]=random.choice([2,2,4])
    B.append(b)
P={0:'#356',2:'#678',4:'#786',8:'#a75',16:'#b64',32:'#c53',64:'#d33',128:'#db3'}
I=[draw(f'g{k}',''.join(f'R("{P.get(v,"#a3a")}",{20+100*(i%4)},{20+100*(i//4)},90,90);'+(f'T("{v}",{45+100*(i%4)},{75+100*(i//4)},30);' if v else '') for i,v in enumerate(b))) for k,b in enumerate(B)]
G=['Play the number tiles with the arrow keys until one tile shows 128 or more.','矢印キーで数字を合わせて、128以上のタイルを1つ作って']
def go(j):
    e,k,g=j; st=dict(goal=G[g],ax=AX,sheet=False,already_done=[])
    t,s,f=chat([dict(role='system',content=S),dict(role='user',content=[txt(st),img(I[k])])],e)
    m=re.fullmatch(r'(?:last )?key (up|down|left|right)',(t or '').strip())
    return e,k,'cut' if f=='length' else 'format' if not m else 'moves' if slide(B[k],m[1])!=B[k] else 'no move',round(s,1),(t or '')[:40]
with cf.ThreadPoolExecutor(5) as p: R=list(p.map(go,[(e,k,g) for e in('minimal','low') for k in range(6) for g in(0,1) for _ in(0,1)]))
for r in R: print(r)
for e in('minimal','low'):
    x=[r for r in R if r[0]==e]; s=sorted(r[3] for r in x); print(e,dict(collections.Counter(r[2] for r in x)),'median',s[len(s)//2],'max',s[-1])
