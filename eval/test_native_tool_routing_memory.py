"""Actual CLI routed source history, artifact recovery and stale excerpt controls."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_terminal import BIN


PLUGIN = r"""
local h=hrns
h.register_tool_router{targets={'read','write'}}
local invalidated=INVALIDATE
local archived=ARCHIVE
local model=h.model
local summary_checked=false
h.model=function(state,request,recover)
  local input=request.messages[2].content
  if invalidated then
    assert(not input:find('Previously read named source',1,true),'stale named source retained')
  else
    assert(input:find('Previously read named source',1,true),'routed named source missing')
    assert(input:find('ROUTED_MEMORY_MARKER',1,true),'routed source marker missing')
  end
  summary_checked=true
  return model(state,request,recover)
end
function h.run()
  local state=h.new_state('main','System context.')
  table.insert(state.messages,{role='user',content='Edit lua/target.lua.'})
  local originals={}
  local function action(id,name,args)
    local call={id=id,type='function',['function']={name='tool_call',arguments=h.encode({name=name,arguments=args})}}
    local message={role='assistant',tool_calls={call}}
    table.insert(state.messages,message)
    local original=h.encode(call)
    local content,failed=h.execute(call,state)
    assert(not failed,content)
    assert(h.encode(call)==original,'execution mutated protocol')
    originals[#originals+1]={call=call,original=original}
    table.insert(state.messages,{role='tool',tool_call_id=id,content=content})
  end
  action('source','read',{path='lua/target.lua'})
  if invalidated then action('changed','write',{path='lua/target.lua',content='local CHANGED_MEMORY = true\nreturn CHANGED_MEMORY\n'}) end
  if archived then
    action('other1','read',{path='other.txt'})
    action('other2','read',{path='other.txt'})
  end
  table.insert(state.messages,{role='assistant',content=string.rep('irrelevant notes ',1000)})
  if archived then
    assert(h.archive_old_tool_results(state),'no archive created')
    local key=assert(state.archived_tool_calls.source,'routed source artifact missing')
    assert(host.load(key).content:find('ROUTED_MEMORY_MARKER',1,true),'source artifact lost original bytes')
  end
  for _,saved in ipairs(originals) do assert(h.encode(saved.call)==saved.original,'archive mutated protocol call') end
  h.compact(state)
  assert(summary_checked,'summary input was not checked')
  if not invalidated then assert(state.messages[2].content:find('ROUTED_MEMORY_MARKER',1,true),'source missing after compaction') end
  return 'ROUTED_MEMORY_CONTROL_PASSED'
end
"""


class ToolRoutingMemoryTests(unittest.TestCase):
    def check_case(self, *, archive=False, invalidate=False):
        with tempfile.TemporaryDirectory(prefix='hrns-route-memory-', dir=os.environ.get('HRNS_ROUTING_TMPDIR','/tmp')) as tmp:
            root=Path(tmp)/'workspace';root.mkdir();(root/'lua').mkdir()
            (root/'lua/target.lua').write_text('local ROUTED_MEMORY_MARKER = true\n' + 'local x = 1\n'*120 + 'return ROUTED_MEMORY_MARKER\n')
            (root/'other.txt').write_text('x'*1800)
            plugin=root/'probe.lua'
            plugin.write_text(PLUGIN.replace('INVALIDATE',str(invalidate).lower()).replace('ARCHIVE',str(archive).lower()))
            config=root/'config.json';config.write_text(json.dumps({'context_bytes':8192,'tool_output_bytes':2048}))
            fixture=root/'fixture.json';fixture.write_text(json.dumps([{'role':'assistant','content':'Continue from verified observations.'}]))
            env={'PATH':os.environ.get('PATH',''),'HOME':tmp,'TMPDIR':tmp}
            result=subprocess.run([str(BIN),'--root',str(root),'--preset','full','--config',str(config),
                '--plugin',str(plugin),'--fixture',str(fixture),'-p','compact'],env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)
            self.assertIn('ROUTED_MEMORY_CONTROL_PASSED',result.stdout)

    def test_routed_read_is_retained_in_compaction(self):
        self.check_case()

    def test_archived_routed_source_is_recovered(self):
        self.check_case(archive=True)

    def test_routed_write_invalidates_prior_named_source(self):
        self.check_case(invalidate=True)


if __name__=='__main__':
    unittest.main()
