import json,sys,concurrent.futures as cf
from api import chat
S=open(sys.argv[1]+'/lua/desktop_joint_plan.txt').read()
def c(i,r,l,can=None,**k):
    d=dict(id=i,role=r,label=l,enabled=True,**k)
    if can: d['can']=[can]
    return d
K=['All Clear','Percent','Divide','7','8','9','Multiply','4','5','6','Subtract','1','2','3','Add','0','Point','Equals']
def world(g):
    memo='Discount policy\nBasic 15%\nPlus 5%\nPro 25%'
    return dict(goal=g,already_done=['switched to app 2','read "" in app 2: '+memo],windows=[
     dict(app=1,name='Safari',window='Local workspace',static_text=['Bookings','Birch Ltd Open Pro 60 Note BR-77','Birch Ltd Closed Plus 80 Note BR-12','Cedar Open Basic 40 Note CE-3'],controls=[c(1,'AXButton','Submit booking / 提出')],sheet=False,dialog=False),
     dict(app=2,name='TextEdit',window='policy.txt',static_text=[],controls=[c(1,'AXTextArea','',value=memo)],sheet=False,dialog=False),
     dict(app=3,name='Calculator',window='Calculator',static_text=['0'],controls=[c(i+1,'AXButton',l,'press' if l.isdigit() or l in('Subtract','Equals') else None) for i,l in enumerate(K)],sheet=False,dialog=False),
     dict(app=4,name='Console',window='Console',static_text=[],controls=[c(1,'AXTextField','Total','set',value=''),c(2,'AXTextField','Remark','set',value=''),c(3,'AXButton','Save for checking','press')],sheet=False,dialog=False)])
G=['Find the open booking from Birch Ltd in Safari, look up the tier discount in the policy file in TextEdit, calculate the discounted total with Calculator, enter the total and the remark in the console, and save it for checking.',
 'SafariでBirch社の受付中の予約を探し、TextEditの規定で割引率を確認し、電卓で割引後の合計を計算して、コンソールに合計と備考を入力して確認用に保存して']
def go(j):
    g,n=j; s=world(g); m=lambda s:[dict(role='system',content=S),dict(role='user',content=json.dumps(s,ensure_ascii=False))]
    t,sec,f=chat(m(s),'low'); return n,t,f,round(sec,1)
with cf.ThreadPoolExecutor(4) as p:
    for r in p.map(go,[(g,n) for n,g in enumerate(G) for _ in range(6)]): print(r)
