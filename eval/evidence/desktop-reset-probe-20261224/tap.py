# Runs the bench unchanged and keeps a copy of each picture sent to the planner.
import sys,json,base64,http.client,runpy,itertools,os
out=sys.argv[1]; script=sys.argv[2]; sys.argv=sys.argv[2:]; n=itertools.count(); real=http.client.HTTPSConnection.request
def request(self,method,url,body=None,headers={},**k):
    try:
        d=json.loads(body); text=json.dumps(d,ensure_ascii=False)
        if ('crop' in text or 'トリミング' in text) and 'data:image' in text:
            i=next(n); p=[]
            for m in d['messages']:
                if isinstance(m['content'],list):
                    for c in m['content']:
                        if c['type']=='image_url':
                            h,b=c['image_url']['url'].split(',',1); open(f'{out}/{i:03}-{len(p)}.'+('jpg' if 'jpeg' in h else 'png'),'wb').write(base64.b64decode(b)); p.append(1)
                        else: open(f'{out}/{i:03}.txt','a').write(c['text']+'\n')
                else: open(f'{out}/{i:03}.txt','a').write(m['content']+'\n---\n')
    except Exception as e: print('tap',type(e).__name__,file=sys.stderr)
    return real(self,method,url,body,headers,**k)
http.client.HTTPSConnection.request=request
sys.path.insert(0,os.path.dirname(script)); runpy.run_path(script,run_name='__main__')
