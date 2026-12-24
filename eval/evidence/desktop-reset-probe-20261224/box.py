import json,zlib,struct,base64,random,re,statistics as st,concurrent.futures as cf
from api import chat
def png(w,h,rects):
    rows=[bytearray(b'\0'+b'\x00\x00\x00'*w) for _ in range(h)]
    for (x,y,a,b),c in rects:
        x,y,a,b=map(round,(x,y,a,b))
        for r in rows[max(0,y):min(h,y+b)]: r[1+3*x:1+3*(x+a)]=bytes(c)*a
    raw=zlib.compress(b''.join(rows)); ch=lambda t,d:struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
    return 'data:image/png;base64,'+base64.b64encode(b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+ch(b'IDAT',raw)+ch(b'IEND',b'')).decode()
def scene(seed,W,H):
    # window W x H points holding one drawing surface; same letterbox rule as the product
    r=random.Random(seed); s=max(W/1024,H/576); cw,ch=W/s,H/s; ox,oy=(1024-cw)/2,(576-ch)/2
    cx,cy,cs=30+r.randrange(60),90,400
    t=[r.randrange(20,220),r.randrange(20,250),r.randrange(90,160),r.randrange(80,130)]
    f=lambda x,y,w,h:[ox+x/s,oy+y/s,w/s,h/s]
    full=png(1024,576,[(f(0,0,W,H),(245,245,245)),(f(0,0,W,60),(210,210,215)),(f(cx,cy,cs,cs),(230,240,220)),(f(cx,cy+300,cs,100),(120,170,110)),(f(cx+t[0],cy+t[1],t[2],t[3]),(200,40,40))])
    crop=png(cs,cs,[((0,0,cs,cs),(230,240,220)),((0,300,cs,100),(120,170,110)),(t,(200,40,40))])
    return dict(t=t,s=s,o=(ox,oy),c=(cx,cy),cs=cs,full=full,crop=crop,rect=[round(v) for v in f(cx,cy,cs,cs)])
Q='Draw a selection box exactly around the red rectangle by dragging from its top left corner to its bottom right corner. '
def ask(kind,sc):
    if kind=='full px': q=Q+f'Coordinates are pixels of the attached 1024x576 image. The drawing surface is at [left,top,width,height] = {sc["rect"]}.'; im=sc['full']
    if kind=='full 1000': q=Q+'Coordinates run from 0 to 1000 across the width and from 0 to 1000 down the height of the attached image.'; im=sc['full']
    if kind=='crop px': q=Q+'Coordinates are pixels of the attached 400x400 image, which shows only the drawing surface.'; im=sc['crop']
    if kind=='crop 1000': q=Q+'Coordinates run from 0 to 1000 across the width and down the height of the attached image.'; im=sc['crop']
    m=[dict(role='user',content=[dict(type='text',text=q+' Reply only: drag x1 y1 x2 y2'),dict(type='image_url',image_url=dict(url=im))])]
    t,sec,f=chat(m,'low'); n=re.search(r'drag\s+(-?\d+)[ ,]+(-?\d+)[ ,]+(-?\d+)[ ,]+(-?\d+)',t or '')
    if not n: return None,sec,(t or f)[:100]
    a=list(map(int,n.groups())); o=[]
    for i,v in enumerate(a):
        k=i%2
        if kind=='full px': v=(v-sc['o'][k])*sc['s']-sc['c'][k]
        if kind=='full 1000': v=(v*(1024,576)[k]/1000-sc['o'][k])*sc['s']-sc['c'][k]
        if kind=='crop 1000': v=v*sc['cs']/1000
        o.append(v)
    return o,sec,t
def iou(o,t):
    a=(min(o[0],o[2]),min(o[1],o[3]),max(o[0],o[2]),max(o[1],o[3])); b=(t[0],t[1],t[0]+t[2],t[1]+t[3])
    i=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1])); return i/((a[2]-a[0])*(a[3]-a[1])+t[2]*t[3]-i or 1)
if __name__=='__main__':
    J=[(k,w,scene(100+i,*w)) for k in('full px','full 1000','crop px','crop 1000') for w in((900,640),(560,680)) for i in range(6)]
    with cf.ThreadPoolExecutor(4) as p: R=list(p.map(lambda j:(j[0],j[1],j[2],ask(j[0],j[2])),J))
    for k in dict.fromkeys(j[0] for j in J):
        for w in dict.fromkeys(j[1] for j in J):
            x=[(s,a) for kk,ww,s,a in R if (kk,ww)==(k,w)]; g=[(s,a) for s,a in x if a[0]]
            print(k,w,'IoU',[round(iou(a[0],s['t']),2) for s,a in g],'shift left/top/right/bottom',[round(st.mean(a[0][i]-(s['t'][i%2]+(s['t'][i] if i>1 else 0)) for s,a in g)) for i in range(4)] if g else '','sec',round(st.median(a[1] for s,a in x),1),'bad',[a[2] for s,a in x if not a[0]])
