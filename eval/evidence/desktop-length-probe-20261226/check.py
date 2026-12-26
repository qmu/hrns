# Is a drawing task finished? Today's three questions against one question about the canvas. Own scenes, not the bench page.
import time
from common import *
import re as _r
src=open(W+'/src/desktop/run.rs').read()
q=lambda k:_r.search('"'+k+r'":\{"type":"noul","instructions":(?:format!\()?"([^"]+)"',src)[1].replace('{guard}','')
Q={'effect_landed':dict(type='noul',instructions=q('effect_landed')),'goal_done':dict(type='noul',instructions=q('goal_done')),
 'recovery':dict(type='choice',instructions='How should the agent proceed?',criteria=dict(**{'continue':'Continue normally','reground_visual':'Target missed','replan_actor':'Need a new plan','blocked_external':'External blocker'}))}
PROMPT=_r.search(r'const PROMPT: &str = "((?:[^"\\]|\\.)*)"',open(W+'/src/desktop/decider.rs').read())[1].replace('\\"','"')
JC=open(W+'/lua/desktop_joint_check.txt').read()
base='R("#386",30,90,150,170);R("#c84",210,120,120,90);T("Sample",215,235);R("#567",150,380,140,40);T("Trim now",178,406);T("Poster editor",20,40);'
G1,G2='Drag a frame around the orange card in the poster editor.','Make the frame a little taller at the bottom, then trim.'
H1,H2='ポスターのオレンジのカードを囲むように枠をドラッグして','枠の下をもう少し伸ばしてから切り取って'
box=lambda h:f'B("#fff",210,120,120,{h});'
im=dict(none=draw('k0',base),box=draw('k1',base+box(90)),tall=draw('k2',base+box(104)),
 done=draw('k3',base+box(104)+'T("Trimmed 120 x 104",20,340);'),short=draw('k4',base+box(90)+'T("Trimmed 120 x 90",20,340);'),
 err=draw('k5',base+box(104)+'T("Trim failed: file is locked",20,340);'),wrong=draw('k6',base+'B("#fff",30,90,150,184);T("Trimmed 150 x 184",20,340);'))
D1,D2,CL='drag 477 273 750 477','drag 614 477 614 509','click 500 909'
# name: sent, before, after, finished?
V={'done':([D1,D2,CL],'tall','done',1),'not trimmed':([D1,D2],'box','tall',0),'not taller':([D1,CL],'box','short',0),
 'error shown':([D1,D2,CL],'tall','err',0),'wrong object':(['drag 68 204 409 620','drag 238 590 238 622',CL],'tall','wrong',0),'click did nothing':([D1,D2,CL],'tall','tall',0)}
def now(k,l):
    sent,a,b,_=V[k]; g=(G1+'\n'+G2,H1+'\n'+H2)[l]
    st=dict(goal=g,target_app='com.apple.Safari',mode='drive',window=[0,0,1200,860],ax=AX,after_ax=AX,proposed_action=sent[-1],target=AX[-1],completion_check=True,action_step=len(sent),
      local_effect=False,effect_evidence=True,pixels_changed=a!=b,before_surface=dict(sheet=False,windows=1),after_surface=dict(sheet=False,windows=1),
      verified_actions=[dict(step=i+1,action=c,effect='landed') for i,c in enumerate(sent[:-1])])
    return [dict(role='system',content=PROMPT),dict(role='user',content=[txt(dict(state=st,questions=Q)),img(im[a]),img(im[b])])]
def one(k,l):
    sent,a,b,_=V[k]; g=(G1+'\nUser added: '+G2,H1+'\nUser added: '+H2)[l]
    st=dict(goal=g,already_done=[c+' on the canvas -> the canvas changed' for c in sent[:-1]]+[sent[-1]+' on the canvas -> '+('the canvas changed' if a!=b else 'nothing visible changed')],pictures='the canvas before the last command, then now. Coordinates run from 0 to 1000 across and down.')
    return [dict(role='system',content=JC),dict(role='user',content=[txt(st),img(im[a]),img(im[b])])]
CC=open(W+'/lua/desktop_canvas_check.txt').read()
def canvas(k,l):
    sent,a,b,_=V[k]; g=(G1+'\nUser added: '+G2,H1+'\nUser added: '+H2)[l]
    return [dict(role='system',content=CC),dict(role='user',content=[txt(dict(goal=g,sent=sent)),img(im[a]),img(im[b])])]
def go(j):
    f,k,l=j; t,s,fin=chat(dict(now=now,one=one,canvas=canvas)[f](k,l),'low',**({} if f=='now' else dict(temperature=0))); p=None
    try:
        d=json.loads(re.sub(r'^```(?:json)?|```$','',(t or '').strip())); p=d['finished'] if f!='now' else (d['goal_done']['noul'] if isinstance(d['goal_done'],dict) else d['goal_done']) if (d['effect_landed']['noul'] if isinstance(d['effect_landed'],dict) else d['effect_landed'])>=.6 else 0
    except Exception: p='cut' if fin=='length' else 'format'
    return f,k,l,p,round(s,1)
if __name__=='__main__':
    n=int(sys.argv[2])
    with cf.ThreadPoolExecutor(5) as p: R=list(p.map(go,[(f,k,l) for f in sys.argv[3].split(',') for k in V if f!='canvas' or V[k][1]!=V[k][2] for l in(0,1) for _ in range(n)]))
    for f in sys.argv[3].split(','):
        for k in [k for k in V if any(r[1]==k for r in R)]:
            x=[r for r in R if r[:2]==(f,k)]; s=sorted(r[4] for r in x)
            print(f,k,'want',V[k][3],[r[3] for r in x],'median',s[len(s)//2],'max',s[-1])
        a=[r for r in R if r[0]==f]; print(f,'yes when finished',sum(isinstance(r[3],(int,float)) and r[3]>=.85 for r in a if V[r[1]][3]),'false yes',sum(isinstance(r[3],(int,float)) and r[3]>=.85 for r in a if not V[r[1]][3]),'cut',sum(r[3]=='cut' for r in a),'of',len(a))
