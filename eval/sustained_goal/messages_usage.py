"""Offline native Messages token accounting for a standard local-tool profile.
Never rewrites wire content, authorizes a provider route, or supplies credentials.
"""
import json
LIMIT=16*1024*1024
MAX=(1<<63)-1
COUNTERS={'input_tokens','output_tokens','cache_read_input_tokens','cache_creation_input_tokens'}
META={'cache_creation','server_tool_use','service_tier','inference_geo','cache_miss_reason','output_tokens_details'}

def integer(value):
 if type(value) is not int or not 0<=value<=MAX:raise ValueError('invalid Messages token count')
 return value

def unique(items):
 out={}
 for k,v in items:
  if k in out:raise ValueError('duplicate Messages JSON field')
  out[k]=v
 return out

def invalid_constant(_):raise ValueError('nonfinite Messages JSON')
def decode(value):return json.loads(value,object_pairs_hook=unique,parse_constant=invalid_constant)
def metadata(usage):
 if usage.get('service_tier','standard')!='standard':raise ValueError('Messages service tier price not registered')
 if usage.get('inference_geo') not in [None,'global']:raise ValueError('Messages region price not registered')
 server=usage.get('server_tool_use')
 if server is not None:
  if not isinstance(server,dict) or set(server)-{'web_search_requests','web_fetch_requests'} or any(integer(v)!=0 for v in server.values()):raise ValueError('Messages server-tool fees not registered')

def merge(usage,update,partial=False):
 if not isinstance(update,dict) or set(update)-COUNTERS-META:raise ValueError('unregistered Messages usage fields')
 for key,value in update.items():
  if partial and value is None and key!='output_tokens':continue
  if key in COUNTERS:
   integer(value)
   if key in usage and value<usage[key]:raise ValueError('Messages usage counter regressed')
  if key=='cache_creation' and value is not None:
   if not isinstance(value,dict) or set(value)!={'ephemeral_5m_input_tokens','ephemeral_1h_input_tokens'}:raise ValueError('Messages cache lifetime unavailable')
   for count in value.values():integer(count)
  usage[key]=value
 metadata(usage)

def counts(usage):
 uncached=integer(usage.get('input_tokens'));output=integer(usage.get('output_tokens'))
 cached=integer(usage.get('cache_read_input_tokens'));written=integer(usage.get('cache_creation_input_tokens'))
 split=usage.get('cache_creation');short=long=0
 if split is not None:
  if not isinstance(split,dict) or set(split)!={'ephemeral_5m_input_tokens','ephemeral_1h_input_tokens'}:raise ValueError('Messages cache lifetime unavailable')
  short=integer(split['ephemeral_5m_input_tokens']);long=integer(split['ephemeral_1h_input_tokens'])
 if short+long!=written:raise ValueError('Messages cache lifetime counts inconsistent or unavailable')
 metadata(usage)
 details=usage.get('output_tokens_details')
 if details is not None:
  if not isinstance(details,dict) or set(details)!={'thinking_tokens'} or integer(details['thinking_tokens'])>output:raise ValueError('Messages output breakdown inconsistent')
 result=dict(input=uncached,cached=cached,cache_write_5m=short,cache_write_1h=long,output=output)
 if sum(result.values())>MAX:raise ValueError('Messages usage sum exceeds bound')
 return result

def identity(message,expected_model):
 if not isinstance(message,dict) or 'error' in message or message.get('type')!='message' or message.get('role')!='assistant' or not isinstance(message.get('id'),str) or not message['id'] or not isinstance(message.get('model'),str) or not message['model']:raise ValueError('invalid Messages identity')
 if expected_model is not None and message['model']!=expected_model:raise ValueError('Messages model differs from registration')

def normalized_messages_usage(content_type,payload,expected_model=None):
 if type(payload) is not bytes or len(payload)>LIMIT:raise ValueError('Messages response byte bound')
 media=content_type.split(';',1)[0].strip().lower();raw=payload.decode('utf-8');usage={}
 if media=='application/json':
  message=decode(raw);identity(message,expected_model)
  if not isinstance(message.get('stop_reason'),str) or not message['stop_reason']:raise ValueError('unfinished Messages response')
  blocks=message.get('content')
  if not isinstance(blocks,list) or len(blocks)>1024 or any(not isinstance(b,dict) or b.get('type') not in ['text','tool_use','thinking','redacted_thinking'] for b in blocks) or 'error' in message:raise ValueError('unregistered Messages response content')
  merge(usage,message.get('usage'));return counts(usage)
 if media!='text/event-stream':raise ValueError('unsupported Messages response media')
 raw=raw.replace('\r\n','\n')
 if not raw.endswith('\n\n'):raise ValueError('unterminated Messages SSE frame')
 started=stopped=final_usage=False;active={};seen=set();reason=None
 for frame in raw.split('\n\n'):
  data=[];event=[]
  for line in frame.splitlines():
   if line.startswith('data:'):data.append(line[5:].lstrip())
   elif line.startswith('event:'):event.append(line[6:].strip())
   elif line and not line.startswith(':'):raise ValueError('unsupported Messages SSE field')
  if not data:
   if event:raise ValueError('Messages SSE event missing data')
   continue
  item=decode('\n'.join(data));kind=item.get('type') if isinstance(item,dict) else None
  if len(event)!=1 or event[0]!=kind:raise ValueError('Messages SSE event/type mismatch')
  if kind=='error' or 'error' in item:raise ValueError('Messages error event')
  if kind=='ping':
   if set(item)!={'type'}:raise ValueError('unregistered Messages ping fields')
   continue
  if stopped:raise ValueError('Messages data after stop')
  if kind=='message_start':
   if started:raise ValueError('duplicate Messages start')
   message=item.get('message');identity(message,expected_model)
   if message.get('stop_reason') is not None:raise ValueError('Messages start already stopped')
   if message.get('content')!=[]:raise ValueError('Messages start content must be empty')
   merge(usage,message.get('usage'));started=True;continue
  if not started:raise ValueError('Messages event before start')
  if reason is not None and kind not in ['message_delta','message_stop']:raise ValueError('Messages content after terminal reason')
  if kind=='content_block_start':
   index=integer(item.get('index'));block=item.get('content_block',{})
   if not isinstance(block,dict):raise ValueError('invalid Messages block')
   if index>1023 or index in seen or block.get('type') not in ['text','tool_use','thinking','redacted_thinking']:raise ValueError('unregistered or duplicate Messages block')
   seen.add(index);active[index]=block['type']
  elif kind=='content_block_delta':
   index=integer(item.get('index'));value=item.get('delta')
   if not isinstance(value,dict):raise ValueError('invalid Messages block delta')
   delta=value.get('type')
   allowed={'text':{'text_delta'},'tool_use':{'input_json_delta'},'thinking':{'thinking_delta','signature_delta'}}
   if index not in active or delta not in allowed.get(active[index],set()):raise ValueError('invalid Messages block delta')
  elif kind=='content_block_stop':
   index=integer(item.get('index'))
   if index not in active:raise ValueError('Messages block stop without start')
   del active[index]
  elif kind=='message_delta':
   if active:raise ValueError('Messages usage before block completion')
   update=item.get('usage')
   if not isinstance(update,dict) or 'output_tokens' not in update:raise ValueError('Messages final output usage missing')
   merge(usage,update,True);final_usage=True
   delta=item.get('delta')
   if not isinstance(delta,dict):raise ValueError('invalid Messages top-level delta')
   value=delta.get('stop_reason')
   if value is not None:
    if not isinstance(value,str) or not value or reason is not None and value!=reason:raise ValueError('conflicting Messages stop reason')
    reason=value
  elif kind=='message_stop':
   if active or not final_usage or reason is None:raise ValueError('Messages stop lacks final evidence')
   stopped=True
  else:raise ValueError('unregistered Messages event')
 if not started or not stopped:raise ValueError('incomplete Messages stream')
 return counts(usage)
