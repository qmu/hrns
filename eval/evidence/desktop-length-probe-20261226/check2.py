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
# Second set, written after the prompt was fixed. Each scene has its own goal.
rail='R("#456",40,200,360,12);'
sl=lambda x,s:f'T("Brightness",40,170);{rail}R("#fa3",{x},186,40,40);T("{s}",330,170);'
ink=lambda n:'R("#eee",20,20,400,300);T("Sketch",30,350);R("#567",300,370,110,40);T("Clear",330,397);'+['','B("#d22",90,90,120,120);','B("#d22",90,90,120,120);B("#22d",250,90,120,120);','B("#d22",90,90,120,120);B("#d22",250,90,120,120);'][n]
im={k:draw('s_'+k,v) for k,v in dict(b0=sl(60,'5%'),b1=sl(360,'100%'),b2=sl(180,'40%'),i0=ink(0),i1=ink(1),i2=ink(2),i3=ink(3)).items()}
GS=dict(bright=('Turn the brightness slider all the way up.','明るさのつまみを一番右まで動かして'),
 two=('Draw a square on the left half of the sketch.\nDraw another square to the right of it.','スケッチの左半分に四角を描いて\nその右にもう一つ四角を描いて'),
 clear=('Draw a square on the left half, then clear the sketch.','左半分に四角を描いてから、全部消して'))
L,Rr='drag 204 204 477 477','drag 568 204 840 477'
V={'full':(['drag 182 468 864 468'],'b0','b1',1,'bright'),'halfway':(['drag 182 468 455 468'],'b0','b2',0,'bright'),'no effect':(['drag 182 468 864 468'],'b0','b0',0,'bright'),
 'both':([L,Rr],'i1','i3',1,'two'),'only first':([L],'i0','i1',0,'two'),'cleared':([L,'click 806 886'],'i1','i0',1,'clear'),'not cleared':([L],'i0','i1',0,'clear'),'clear missed':([L,'click 806 700'],'i1','i1',0,'clear')}
CC=open(W+'/lua/desktop_canvas_check.txt').read()
def canvas(k,l):
    sent,a,b,_,g=V[k]; g=GS[g][l].replace('\n','\nUser added: ')
    return [dict(role='system',content=CC),dict(role='user',content=[txt(dict(goal=g,sent=sent)),img(im[a]),img(im[b])])]
def go(j):
    f,k,l=j; t,s,fin=chat(canvas(k,l),'low',**({} if f=='now' else dict(temperature=0))); p=None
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
