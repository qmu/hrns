import json,sys,re,concurrent.futures as cf
from api import chat
S=open(sys.argv[1]+'/lua/desktop_joint_plan.txt').read()
B=lambda i,l,**k:dict(id=i,role='AXButton',label=l,enabled=True,can=['press'],**k)
def st(goal,done,text,ctl): return dict(goal=goal,already_done=done,windows=[dict(app=1,name='App',window='Main',static_text=text,controls=ctl,sheet=False,dialog=False)])
# name, state, right first command
C=[('page en',st('Click the button that advances to the following page.',['press "Next" in app 1 -> Page 2/3'],['Page 2/3'],[B(1,'Next'),B(2,'Back')]),'done'),
('page ja',st('次のページへ進むボタンをクリックして',['press "次へ" in app 1 -> Page 2/3'],['Page 2/3'],[B(1,'次へ'),B(2,'戻る')]),'done'),
('volume en',st('Turn the volume up one notch.',['press "Louder" in app 1 -> Volume 4'],['Volume 4'],[B(1,'Quieter'),B(2,'Louder')]),'done'),
('week ja',st('カレンダーを翌週に進めて',['press "翌週" in app 1 -> 1月18日〜1月24日'],['1月18日〜1月24日'],[B(1,'前週'),B(2,'翌週')]),'done'),
('row en',st('Add an empty row to the table.',['press "Add row" in app 1 -> 4 rows'],['4 rows'],[B(1,'Add row'),B(2,'Remove row')]),'done'),
('to page 4',st('Go to page 4 of the report.',['press "Next" in app 1 -> Page 2/6'],['Page 2/6'],[B(1,'Next'),B(2,'Back')]),'press @1#1'),
('two notches ja',st('文字サイズを2段階大きくして',['press "拡大" in app 1 -> 110%'],['110%'],[B(1,'縮小'),B(2,'拡大')]),'press @1#2'),
('nothing yet',st('Turn the volume up one notch.',[],['Volume 3'],[B(1,'Quieter'),B(2,'Louder')]),'press @1#2')]
OLD='Do not repeat something under "already_done".'
assert OLD in S
V={'now':S,'new':S.replace(OLD,'Every step under "already_done" has really happened and its result is what you see now. A request to do something once is met by one such step, even if the same button is still there, so never repeat it unless the goal needs more.')}
def go(j):
    v,(n,s,ok)=j; t,sec,f=chat([dict(role='system',content=V[v]),dict(role='user',content=json.dumps(s,ensure_ascii=False))],'low'); return v,n,(t or '').strip().split('\n')[0].startswith(ok),(t or f)[:90],round(sec,1)
J=[(v,c) for v in V for c in C for _ in range(5)]
with cf.ThreadPoolExecutor(4) as p: R=list(p.map(go,J))
for v in V:
    for n,_,_ in C:
        x=[r for r in R if r[0]==v and r[1]==n]; print(v,n,sum(r[2] for r in x),'/5',[r[3] for r in x if not r[2]][:3])
