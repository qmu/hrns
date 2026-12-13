"""Read-only attribution of retained pilot responses; never infer missing tokens."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'eval/evidence/four-client-coding-pilot-20261114'
def analyze():
 rows=[]
 for cell in sorted(SOURCE.glob('[0-9][0-9]-*')):
  _,task,arm=cell.name.split('-',2)
  for call in sorted(cell.glob('native-call-*'),key=lambda p:int(p.name.rsplit('-',1)[1])):
   req=call/'request.json';res=call/'response.json'
   if not res.exists():continue
   response=json.loads(res.read_text());usage=response.get('usage') or {}
   tools=usage.get('attribution',{}).get('request_fields',{}).get('tools',{})
   request=json.loads(req.read_text());definitions=request.get('tools',[])
   rows.append(dict(cell=cell.name,arm=arm,task=task,call=int(call.name.rsplit('-',1)[1]),
    input_tokens=usage.get('input_tokens'),output_tokens=usage.get('output_tokens'),
    cached_input_tokens=usage.get('input_tokens_details',{}).get('cached_tokens'),
    tool_input_tokens=tools.get('input_tokens'),tool_cached_tokens=tools.get('cached_tokens'),
    tool_count=len(definitions),tools_canonical_bytes=len(json.dumps(definitions,separators=(',',':'),ensure_ascii=False).encode()),
    request_sha256=hashlib.sha256(req.read_bytes()).hexdigest(),response_sha256=hashlib.sha256(res.read_bytes()).hexdigest()))
 summary=[]
 for arm in sorted({r['arm'] for r in rows}):
  group=[r for r in rows if r['arm']==arm]
  def total(key):return sum(r[key] for r in group) if all(type(r[key]) is int for r in group) else None
  s=dict(arm=arm,calls=len(group),**{k:total(k) for k in ('input_tokens','output_tokens','cached_input_tokens','tool_input_tokens','tool_cached_tokens')})
  s['tool_fraction_of_input']=s['tool_input_tokens']/s['input_tokens'] if s['input_tokens'] and s['tool_input_tokens'] is not None else None
  summary.append(s)
 return dict(scope='retrospective provider attribution; original outcomes unchanged; cached counts are subsets, never added',rows=rows,summary=summary)
if __name__=='__main__':print(json.dumps(analyze(),indent=2))
