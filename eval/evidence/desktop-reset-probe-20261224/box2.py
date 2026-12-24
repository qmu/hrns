# Same letterboxed 1024x576 raster the product makes, cut to the drawing surface.
from box import *
def two(seed,stage):
    r=random.Random(seed); cw,ch=r.choice([(400,400),(620,400),(380,520)]); s=max(cw/1024,ch/576); o=((1024-cw/s)/2,(576-ch/s)/2)
    t=[r.randrange(20,cw-190),r.randrange(20,ch-250),r.randrange(90,160),r.randrange(80,130)]
    f=lambda x,y,w,h:[o[0]+x/s,o[1]+y/s,w/s,h/s]
    R=[(f(0,0,cw,ch),(230,240,220)),(f(0,ch-90,cw,90),(120,170,110)),(f(*t),(200,40,40))]
    if stage:
        x,y,w,h=t
        for e in ([x-3,y-3,w+6,3],[x-3,y+h,w+6,3],[x-3,y,3,h],[x+w,y,3,h],[x+w-3,y+h/2-7,9,14]): R.append((f(*e),(20,20,60)))
    return dict(t=t,s=s,o=o,im=png(1024,576,R),rect=[round(v) for v in f(0,0,cw,ch)],cw=cw,ch=ch)
NOTE='Coordinates run from 0 to 1000 across the full width and from 0 to 1000 down the full height of the attached image. The image shows only the drawing surface.'
def go(j):
    stage,seed=j; sc=two(seed,stage)
    q=(Q if not stage else 'The dark box around the red rectangle is your selection. Its handle is on the right edge. Make the selection a bit wider by dragging that handle to the right. ')+NOTE+' Reply only: drag x1 y1 x2 y2'
    t,sec,f=chat([dict(role='user',content=[dict(type='text',text=q),dict(type='image_url',image_url=dict(url=sc['im']))])],'low')
    n=re.search(r'drag\s+(-?\d+)[ ,]+(-?\d+)[ ,]+(-?\d+)[ ,]+(-?\d+)',t or '')
    if not n: return stage,None,sec,(t or f)[:60]
    a=[(v*(1024,576)[i%2]/1000-sc['o'][i%2])*sc['s'] for i,v in enumerate(map(int,n.groups()))]
    x,y,w,h=sc['t']
    if not stage: return stage,round(iou(a,sc['t']),2),sec,''
    return stage,(round(a[0]-(x+w)),round(a[1]-(y+h/2)),round(a[2]-a[0])),sec,''
with cf.ThreadPoolExecutor(5) as p: R=list(p.map(go,[(s,i) for s in (0,1) for i in range(12)]))
for s in (0,1):
    x=[r for r in R if r[0]==s]; print(['box IoU','handle miss x, miss y, widened'][s],[r[1] for r in x],'sec',round(st.median(r[2] for r in x),1),[r[3] for r in x if r[1] is None])
