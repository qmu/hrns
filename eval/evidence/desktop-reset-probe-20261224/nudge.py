import sys,json,base64,re,concurrent.futures as cf
from api import chat
F=sys.argv[1]
def load(i):
    s,_,u=open(f'{F}/{i}.txt').read().partition('\n---\n'); return s,json.loads(u),'data:image/jpeg;base64,'+base64.b64encode(open(f'{F}/{i}-0.jpg','rb').read()).decode()
def msgs(i,kind):
    s,u,im=load(i); m=[dict(role='system',content=s)]
    if kind=='turns':
        m+=[dict(role='user',content=json.dumps(dict(goal=u['goal']),ensure_ascii=False)),dict(role='assistant',content='["replan",0,0,1,1,1,1,0] drag 706 443 811 443')]
        u=dict(result='The canvas changed as a result. The picture below was taken after it.',**u)
    if kind=='rule': m[0]['content']+='\nEvery entry in "recent" has really happened, and the picture shows its result. Do each step of the goal once, then go on to the next step.'
    return m+[dict(role='user',content=[dict(type='text',text=json.dumps(u,ensure_ascii=False)),dict(type='image_url',image_url=dict(url=im))])]
def go(j):
    k,i=j; t,sec,f=chat(msgs(i,k),'low'); return k,(t or f).strip().split('\n')[0][:90],round(sec,1)
J=[(k,sys.argv[2]) for k in('now','rule','turns') for _ in range(8)]
with cf.ThreadPoolExecutor(5) as p:
    for r in p.map(go,J): print(r)
