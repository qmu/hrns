"""Explicit configured Codex common-MCP passthrough; never rename native history."""
import copy
from delivery import events
PROFILE='codex-common-mcp-v1'
SUMMARY_PROFILE='codex-common-mcp-summary-v1'
BOUNDED_PROFILE='codex-common-mcp-bounded-v2'
HELPERS={'list_mcp_resources','list_mcp_resource_templates','read_mcp_resource','request_user_input','request_user_input_async'}
NAMES={'mcp__hrns_eval':{'read','write','exec'},'clock':{'curr_time','sleep'}}
FIELDS={'model','input','tools','reasoning','store','stream','include','text','tool_choice','parallel_tool_calls','prompt_cache_key','prompt_cache_options','client_metadata','instructions'}
def validate_request(body,model,reasoning_summary=None,max_output=None):
 if reasoning_summary not in [None,'auto']:raise ValueError('unsupported summary policy')
 if max_output is not None and (type(max_output) is not int or max_output<1):raise ValueError('invalid registered output bound')
 fields=FIELDS | ({'max_output_tokens'} if max_output is not None else set())
 if not isinstance(body,dict) or set(body)-fields:raise ValueError('unregistered Codex fields')
 if max_output is not None and 'max_output_tokens' in body:
  value=body['max_output_tokens']
  if type(value) is not int or not 1<=value<=max_output:raise ValueError('registered output bound exceeded')
 expected={'effort':'low'}
 if reasoning_summary is not None:expected['summary']=reasoning_summary
 if body.get('model')!=model or body.get('reasoning') not in [expected,dict(expected,context='all_turns')]:raise ValueError('registered Codex model/effort differs')
 if body.get('store') is not False or body.get('stream') is not True or body.get('include')!=['reasoning.encrypted_content']:raise ValueError('stateless native Responses required')
 if body.get('text') not in [None,{'verbosity':'low'}] or body.get('tool_choice') not in [None,'auto','none']:raise ValueError('native settings differ')
 tools=body.get('tools',[]);seen=set()
 if not isinstance(tools,list):raise ValueError('tool array required')
 for tool in tools:
  if not isinstance(tool,dict) or tool.get('name') in seen:raise ValueError('duplicate or invalid tool')
  name=tool.get('name');seen.add(name)
  if tool.get('type')=='function':
   if name not in HELPERS or not isinstance(tool.get('parameters'),dict) or set(tool)-{'type','name','description','parameters','strict'}:raise ValueError('unsupported helper')
  elif tool.get('type')=='namespace' and name in NAMES:
   nested=tool.get('tools');names=[]
   if not isinstance(nested,list) or not 1<=len(nested)<=3 or set(tool)-{'type','name','description','tools'}:raise ValueError('invalid namespace')
   for entry in nested:
    if not isinstance(entry,dict) or entry.get('type')!='function' or entry.get('name') not in NAMES[name] or not isinstance(entry.get('parameters'),dict) or set(entry)-{'type','name','description','parameters','strict'}:raise ValueError('unregistered namespace function')
    names.append(entry['name'])
   if len(set(names))!=len(names):raise ValueError('duplicate namespace function')
  else:raise ValueError('unregistered/hosted/native-execution tool')
 items=body.get('input')
 if not isinstance(items,list):raise ValueError('history array required')
 for item in items:
  if not isinstance(item,dict) or item.get('type','message') not in ['message','reasoning','function_call','function_call_output']:raise ValueError('unregistered history kind')
  if item.get('type')=='function_call':
   space=item.get('namespace');name=item.get('name')
   if not (name in NAMES.get(space,set()) if space is not None else name in HELPERS):raise ValueError('unregistered history function')
 # The actual parent profile remains authoritative for all other structural/cache checks.
 return body
class CodexCommonUpstream:
 def __init__(self,transport,model,reasoning_summary=None,max_output=None):
  self.transport,self.model,self.reasoning_summary=transport,model,reasoning_summary
  self.max_output=max_output
 def __call__(self,path,body):
  if path!='/v1/responses':raise ValueError('native Responses only')
  validate_request(body,self.model,self.reasoning_summary,self.max_output)
  if self.max_output is not None and 'max_output_tokens' not in body:raise ValueError('bounded profile requires explicit upstream output limit')
  response=self.transport.complete(copy.deepcopy(body))
  if response.get('model')!=self.model:raise ValueError('native model mismatch')
  return 200,'text/event-stream',events(response)
