import json,sys,concurrent.futures as cf
from api import chat
S=open(sys.argv[1]+'/lua/desktop_joint_plan.txt').read()
B=lambda i,l,**k:dict(id=i,role=k.pop('role','AXButton'),label=l,enabled=True,can=['press'],**k)
def st(goal,done): return dict(goal=goal,already_done=done,windows=[dict(app=1,name='Safari',window='Parcels',static_text=['Shipped on','2027-03-14'],controls=[B(1,'Parcels'),B(2,'Late only',selected=True,role='AXCheckBox'),B(3,'Parcel K'),B(4,'Parcel L')],sheet=False,dialog=False)])
G=['Open the Parcels tab...\nUser added: then turn on Late only...\nUser added: open the first parcel...\nUser added: and tell me when it was shipped.',
'荷物タブを開いて…\nUser added: 次に遅延のみをオンにして…\nUser added: 一番上の荷物を開いて…\nUser added: その発送日を教えて']
def go(g):
    s=st(g,['press "Parcels" in app 1 -> CheckBox "Late only" selected=false','press "Late only" in app 1 -> Button "Parcel K"','press "Parcel K" in app 1 -> Shipped on | 2027-03-14'])
    return chat([dict(role='system',content=S),dict(role='user',content=json.dumps(s,ensure_ascii=False))],'low')[0]
with cf.ThreadPoolExecutor(4) as p:
    for r in p.map(go,G*4): print(repr(r))
