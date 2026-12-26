import json,re,os,subprocess,base64,sys,random,collections,concurrent.futures as cf
from api import chat
W=sys.argv[1]; S=open(W+'/lua/desktop_canvas_plan.txt').read()
C='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
def draw(name,js,w=440,h=440):
    H=os.path.abspath('cv/'+name)
    if not os.path.exists(H+'.png'):
        open(H+'.html','w').write(f'<!doctype html><meta charset=utf-8><style>body{{margin:0}}</style><canvas width={w} height={h}></canvas><script>const c=document.querySelector("canvas").getContext("2d");const R=(f,...r)=>{{c.fillStyle=f;c.fillRect(...r)}},T=(t,x,y,s=18,f="#fff")=>{{c.fillStyle=f;c.font="bold "+s+"px system-ui";c.fillText(t,x,y)}},B=(f,...r)=>{{c.strokeStyle=f;c.lineWidth=3;c.strokeRect(...r)}};R("#245",0,0,{w},{h});{js}</script>')
        subprocess.run([C,'--headless=new','--disable-gpu','--user-data-dir='+H+'-prof',f'--window-size={w},{h}','--screenshot='+H+'.png','file://'+H+'.html'],capture_output=True,timeout=60)
    return 'data:image/png;base64,'+base64.b64encode(open(H+'.png','rb').read()).decode()
def txt(t): return dict(type='text',text=json.dumps(t,ensure_ascii=False))
def img(u): return dict(type='image_url',image_url=dict(url=u))
AX=[dict(id=f'#{i+1}',role='AXButton',label=l,enabled=True,press=True,set=False,focus=False,focused=False) for i,l in enumerate(['','','','Share','New Tab','Tab Overview','','show sidebar','Tab Group picker','Page Menu','','Back','Forward','Reload','Smart Search','Translate','Reader'])]+[dict(id='#18',role='AXImage',label='Canvas',enabled=True,press=False,set=False,focus=True,focused=False)]
