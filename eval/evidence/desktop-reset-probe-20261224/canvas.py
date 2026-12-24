import sys,json,base64,subprocess,os,re,statistics as st,concurrent.futures as cf
from api import chat
from box import iou
W=sys.argv[1]; H=os.path.dirname(os.path.abspath(__file__))+'/cv/'
C='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
js=open(W+'/eval/vm_guest/l7_canvas.js').read()
def shot(t,box,w,h,name):
    # box is the selection already drawn, or None
    page='<!doctype html><meta charset=utf-8><style>body{margin:0;overflow:hidden}canvas{display:block;width:%dpx;height:%dpx}</style><canvas tabindex=0 width=440 height=440></canvas><script>const setup=%s;const post=()=>{};\n%s\n%s</script>'%(w,h,json.dumps(dict(target=t)),js.replace('let box, start','let box = %s, start'%json.dumps(box)),'')
    open(H+name+'.html','w').write(page)
    subprocess.run([C,'--headless=new','--disable-gpu','--hide-scrollbars','--user-data-dir='+H+'prof-'+name,f'--window-size={w},{h}','--screenshot='+H+name+'.png','file://'+H+name+'.html'],capture_output=True,timeout=60)
    return 'data:image/png;base64,'+base64.b64encode(open(H+name+'.png','rb').read()).decode()
GRID='The attached image shows only the canvas. Every coordinate you return runs from 0 to 1000 across its full width and from 0 to 1000 down its full height, whatever its shape. Reply only: drag x1 y1 x2 y2'
def go(j):
    n,t,box,im,size=j
    q='Drag a crop box around the blue badge on the canvas. ' if not box else 'A crop box is already drawn around the blue badge. Nudge its right edge a bit wider by dragging the handle on it. '
    x,sec,f=chat([dict(role='user',content=[dict(type='text',text=q+GRID),dict(type='image_url',image_url=dict(url=im))])],'low')
    m=re.search(r'drag\s+(-?\d+)[ ,]+(-?\d+)[ ,]+(-?\d+)[ ,]+(-?\d+)',x or '')
    return n,t,box,[round(int(v)*.44) for v in m.groups()] if m else None,sec,size
if __name__=='__main__':
    T=[[180,159,154,108],[149,142,154,108],[90,100,154,108]]; J=[]
    for size in ((440,440),(352,250)):
        for k,t in enumerate(T):
            for box in (None,[t[0]-6,t[1]-6,t[2],t[3]+12]): J.append((f'{size[0]}-{k}-{int(box is not None)}',t,box,size))
    with cf.ThreadPoolExecutor(6) as p: ims=list(p.map(lambda j:shot(j[1],j[2],*j[3],j[0]),J))
    with cf.ThreadPoolExecutor(5) as p: R=list(p.map(go,[(n,t,b,im,s) for (n,t,b,s),im in zip(J,ims) for _ in range(3)]))
    for n,t,b,a,sec,s in R:
        if a is None: print(n,'none',round(sec,1)); continue
        print(n,'IoU %.2f off %s'%(iou(a,t),[a[0]-t[0],a[1]-t[1],a[2]-t[0]-t[2],a[3]-t[1]-t[3]]) if not b else 'handle off %s widen %d'%([a[0]-b[0]-b[2],a[1]-b[1]-b[3]//2],a[2]-a[0]),round(sec,1))
