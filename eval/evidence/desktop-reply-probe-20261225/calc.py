# What does the planner reply in the middle of a sum, and after it? Own scene, not a bench task.
import json,sys,re,collections,concurrent.futures as cf
from api import chat
S=open(sys.argv[1]+'/lua/desktop_joint_plan.txt').read()
N=int(sys.argv[2]) if len(sys.argv)>2 else 6
def c(i,r,l,can=None,**k):
    d=dict(id=i,role=r,label=l,enabled=True,**k)
    if can: d['can']=[can]
    return d
K=['Toggle sidebar','Mode','Copy','Close','Minimise','Zoom','Delete','All Clear','Percent','Divide','7','8','9','Multiply','4','5','6','Subtract','1','2','3','Add','Change sign','0','Point','Equals']
OK=lambda l:l.isdigit() or l in('Subtract','Equals')
MEMO='Discount policy\nBasic 15%\nPlus 5%\nPro 25%'
G=['Find the open booking from Birch Ltd in Safari, look up the tier discount in the policy file in TextEdit, calculate the discounted total with Calculator, enter the total and the remark in the console, and save it for checking.',
 'SafariでBirch社の受付中の予約を探し、TextEditの規定で割引率を確認し、電卓で割引後の合計を計算して、コンソールに合計と備考を入力して確認用に保存して']
def world(g,shown,total='',remark='',note=''):
    return dict(goal=g,windows=[
     dict(app=1,name='Safari',window='Local workspace',static_text=['Bookings','Birch Ltd Open Pro 60 Note BR-77','Birch Ltd Closed Plus 80 Note BR-12','Cedar Open Basic 40 Note CE-3'],controls=[c(1,'AXButton','Submit booking / 提出')],sheet=False,dialog=False),
     dict(app=2,name='TextEdit',window='policy.txt',static_text=[],controls=[c(1,'AXTextArea','',value=MEMO)],sheet=False,dialog=False),
     dict(app=3,name='Calculator',window='Calculator',static_text=shown,controls=[c(i+1,'AXButton',l,'press' if OK(l) else None) for i,l in enumerate(K)],sheet=False,dialog=False,keypad='-0123456789='),
     dict(app=4,name='Console',window='Console',static_text=[note] if note else [],controls=[c(1,'AXTextField','Total','set',value=total),c(2,'AXTextField','Remark','set',value=remark),c(3,'AXButton','Save for checking','press')],sheet=False,dialog=False)])
def key(ch): return K.index({'-':'Subtract','=':'Equals'}.get(ch,ch))+1
def typed(s):
    out=[];d=''
    for ch in s:
        n=key(ch)
        d='45' if ch=='=' else d+ch
        out.append((f'press @3#{n}',f'press "{K[n-1]}" in app 3 -> {d}'))
    return out
FORM=[('set @4#1 "45"','set "Total" in app 4 -> Total: 45'),('set @4#2 "BR-77"','set "Remark" in app 4 -> Remark: BR-77')]
SAVE=[('press @4#3','press "Save for checking" in app 4 -> Saved for checking')]
R=[(None,'switched to app 2'),(None,'read "" in app 2: '+MEMO),(None,'switched to app 3')]
A4=[(None,'switched to app 4')]
def states(g):
    return dict(start=(world(g,['0']),R[:2]), mid=(world(g,['60-15']),R+typed('60-15')), after=(world(g,['60-15','45']),R+typed('60-15=')),
      saved=(world(g,['60-15','45'],'45','BR-77','Saved for checking'),R+typed('60-15=')+A4+FORM+SAVE))
def messages(w,h,problem=None):
    out=[dict(role='system',content=S)]; seen=dict(goal=w['goal'])
    for sent,res in h:
        if sent:
            out+=[dict(role='user',content=json.dumps(seen,ensure_ascii=False)),dict(role='assistant',content=sent)]; seen=dict(result=res)
    st=dict(goal=w['goal'],already_done=[r for _,r in h],windows=w['windows'])
    if problem: st['last_problem']=problem
    return out+[dict(role='user',content=json.dumps(st,ensure_ascii=False))]
def first_error(t,w):
    "Why the first line cannot be used, as in src/desktop/joint.rs, or ''."
    if t is None: return 'no content'
    t=t[:-1] if t.endswith('\n') else t
    s=t.split('\n')[0]; v,_,a=s.partition(' ')
    q=lambda x:re.fullmatch(r'"(?:[^"\\]|\\.)*"',x)
    if v=='wait': return '' if not a else 'wait args'
    if v in('done','fail'): return 'done not alone' if v=='done' and '\n' in t else '' if q(a) else v+' args'
    m=re.match(r'@(\d)(?:#(\d+))?(?: (.*))?$',a)
    if not m: return 'unknown command' if v not in('press','set','copy','type','key','scroll','when') else 'address'
    i=int(m[1]); r=m[3] or ''
    if not 1<=i<=4: return 'app'
    if v in('press','set','copy'):
        cs=w['windows'][i-1]['controls']
        if not m[2] or not 1<=int(m[2])<=len(cs): return 'control not shown'
        if v!='copy' and v not in cs[int(m[2])-1].get('can',[]): return 'cannot be used for '+v
        if v=='press' and r: return 'press args'
        return ''
    if v=='type': return 'type args' if not q(r) else '' if i==3 and all(x in '-0123456789=' for x in json.loads(r)) else 'keypad'
    return ''
def go(j):
    name,gi,effort=j; w,h=states(G[gi])[name]
    t,sec,f=chat(messages(w,h),effort); return name,gi,effort,first_error(t,w) if f=='stop' else f,round(sec,1),t
if __name__=='__main__':
    jobs=[(s,g,e) for e in('minimal','low') for s in('start','mid','after','saved') for g in(0,1) for _ in range(N)]
    n=collections.Counter();bad=collections.Counter()
    with cf.ThreadPoolExecutor(5) as p:
        for r in p.map(go,jobs):
            print(r,flush=True); n[r[2],r[0]]+=1; bad[r[2],r[0]]+=bool(r[3])
    for k in n: print(k,'unusable',bad[k],'of',n[k])
