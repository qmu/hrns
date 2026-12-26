import json,os,time,urllib.request,urllib.error
D=json.load(open(os.path.expanduser('~/.local/share/hrns-control/auth/cloudflare.json')))
B=f"https://api.cloudflare.com/client/v4/accounts/{D['account_id']}/ai/"
def post(path,body,timeout=60):
    t=time.time(); r=urllib.request.Request(B+path,json.dumps(body).encode(),{'Authorization':'Bearer '+D['api_token'],'Content-Type':'application/json'})
    for k in range(4):
        try: return json.load(urllib.request.urlopen(r,timeout=timeout)),time.time()-t
        except urllib.error.HTTPError as e:
            if e.code==429 and k<3: time.sleep(3*(k+1)); t=time.time(); continue
            return {'error':f"{e.code} "+e.read()[:200].decode().replace(D['account_id'],'<acct>')},time.time()-t
        except Exception as e: return {'error':type(e).__name__},time.time()-t
def chat(msgs,effort,cap=2048,**kw):
    o,s=post('v1/chat/completions',dict(model='@cf/deepseek-ai/deepseek-v4.1-flash-1214',messages=msgs,max_tokens=cap,reasoning_effort=effort,**kw))
    if 'choices' not in o: return None,s,str(o.get('error'))[:120]
    c=o['choices'][0]; return c['message'].get('content') or '',s,c['finish_reason']
def clef(state,questions):
    o,s=post('run/%40cf/cloudflare/clef-2',dict(state=state,questions=questions)); r=o.get('result',o)
    return r.get('answers') if isinstance(r,dict) else None,s,json.dumps(o)[:200].replace(D['account_id'],'<acct>') if not (isinstance(r,dict) and r.get('answers')) else 'ok'
