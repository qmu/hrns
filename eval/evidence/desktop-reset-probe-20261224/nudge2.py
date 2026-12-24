import sys
exec(open('nudge.py').read().split("def msgs")[0])
S=open(sys.argv[2]+'/lua/desktop_joint_plan.txt').read()
RULE='\nEvery earlier command has really happened, and the picture shows the result. A request to do something once, or a bit, is met by one such command, however small it looks. Never repeat it; go on to the next step of the goal.'
CAN='''scroll @A up|down     scroll the window
drag @A x1 y1 x2 y2   drag on the canvas of app A
click @A x y          click on the canvas of app A
'''
J=S.replace('scroll @A up|down     scroll the window\n',CAN)+' The attached picture shows only the canvas. drag and click use its own grid: 0 to 1000 across the full width and 0 to 1000 down the full height. Give one drag or click, then look again.'
assert CAN in J
G={'ja':('キャンバス上の青いバッジを囲むようにトリミング枠をドラッグして…','右端をもう少し広げてからトリミングを適用して')}
def img(i): return dict(type='image_url',image_url=dict(url=load(i)[2]))
def old(rule,prevpic):
    s,u,_=load('003'); c=[dict(type='text',text=json.dumps(dict(goal=u['goal']),ensure_ascii=False))]
    if prevpic: c.append(img('002'))
    return [dict(role='system',content=s+(RULE if rule else '')),dict(role='user',content=c),dict(role='assistant',content='["replan",0,0,1,1,1,1,0] drag 706 443 811 443'),
      dict(role='user',content=[dict(type='text',text=json.dumps(u,ensure_ascii=False)),img('003')])]
def st(goal,done): return dict(goal=goal,already_done=done,windows=[dict(app=1,name='Safari',window='Local workspace',static_text=[],controls=[dict(id=1,role='AXImage',label='Canvas',enabled=True)],canvas=True,sheet=False,dialog=False)])
g=G['ja'][0]+'\nUser added: '+G['ja'][1]
D1='drag on the canvas in app 1 -> the picture changed'
def joint(stage):
    m=[dict(role='system',content=J)]
    if stage==0: m.append(dict(role='user',content=[dict(type='text',text=json.dumps(st(G['ja'][0],[]),ensure_ascii=False)),img('000')])); return m
    m+=[dict(role='user',content=json.dumps(dict(goal=g),ensure_ascii=False)),dict(role='assistant',content='drag @1 325 305 706 580')]
    if stage==2: m+=[dict(role='user',content=json.dumps(dict(result=D1))),dict(role='assistant',content='drag @1 706 443 811 443')]
    m.append(dict(role='user',content=[dict(type='text',text=json.dumps(st(g,[D1]*stage),ensure_ascii=False)),img(['000','001','003'][stage])])); return m
V={'old turns+rule':lambda:old(1,0),'old turns+rule+prev picture':lambda:old(1,1),'joint draw':lambda:joint(0),'joint widen':lambda:joint(1),'joint apply':lambda:joint(2)}
def go(k): t,sec,f=chat(V[k](),'low'); return k,(t or f).strip().replace('\n',' / ')[:80],round(sec,1)
with cf.ThreadPoolExecutor(5) as p:
    for r in p.map(go,[k for k in V for _ in range(8)]): print(r)
