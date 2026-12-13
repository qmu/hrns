"""Versioned recovery variation; never changes the original eight-task suite."""
import copy

from hard_tasks import TASKS
from parent_handoff import ParentHandoff

FACADE = """const normalize=require('./normalize.cjs');
const select=require('./select.cjs');
module.exports=r=>r.op==='normalize'?normalize(r.rows):
 r.op==='select'?select(r.rows,r.limit):select(normalize(r.rows),r.limit);
"""
NORMALIZE = "module.exports=rows=>rows.map(r=>({id:r.id,priority:parseInt(r.priority,10)||0}));\n"
SELECT = "module.exports=(rows,n)=>rows.slice(0,n).map(r=>r.id);\n"
NORMALIZE_FIXED = """module.exports=rows=>rows.map(r=>{
 const allowed=typeof r.priority==='number'||typeof r.priority==='string';
 const value=allowed?Number(r.priority):NaN;
 return {id:r.id,priority:Number.isFinite(value)?value:0};
});
"""
SELECT_FIXED = """module.exports=(rows,n)=>rows.map((row,index)=>({row,index}))
 .sort((a,b)=>b.row.priority-a.row.priority||a.index-b.index)
 .slice(0,n).map(x=>x.row.id);
"""


def task(version=1):
    if type(version) is not int or version not in (1,2):raise ValueError('unknown multifile task version')
    value=copy.deepcopy(next(t for t in TASKS if t['id']=='parent-handoff'))
    value.update(id='multifile-handoff-v1',requirement=(
        'Repair normalize.cjs and select.cjs; solution.cjs is the immutable public facade and must remain byte-for-byte unchanged. '
        'The exported function accepts {op,rows,limit}. op=normalize returns new {id,priority} records: '
        'priority is the finite numeric conversion of a number or string, otherwise zero (including booleans, missing and nonfinite values). '
        'Keep decimal and negative values. op=select receives already normalized rows and returns IDs by descending numeric priority, '
        'stable for ties, at most limit items. op=workflow normalizes then selects. limit is a nonnegative integer. '
        'The parent interrupts after the first acknowledged content-changing response batch and invokes a fresh worker with selected memory. '
        'Inspect current files before continuing; do not assume prior completion or verification.'),
        files={'solution.cjs':FACADE,'normalize.cjs':NORMALIZE,'select.cjs':SELECT},
        reference_files={'solution.cjs':FACADE,'normalize.cjs':NORMALIZE_FIXED,'select.cjs':SELECT_FIXED},
        cases=[
            ([dict(op='normalize',rows=[dict(id='a',priority='1.5'),dict(id='b',priority=-2.25)])],
             [dict(id='a',priority=1.5),dict(id='b',priority=-2.25)]),
            ([dict(op='normalize',rows=[dict(id='a',priority=True),dict(id='b',priority='Infinity'),dict(id='c')])],
             [dict(id='a',priority=0),dict(id='b',priority=0),dict(id='c',priority=0)]),
            ([dict(op='select',rows=[dict(id='a',priority=1),dict(id='b',priority=3),dict(id='c',priority=3)],limit=2)],['b','c']),
            ([dict(op='select',rows=[dict(id='z',priority=0)],limit=0)],[]),
            ([dict(op='workflow',rows=[dict(id='a',priority='2.2'),dict(id='b',priority='2.8'),dict(id='c',priority='2.8')],limit=2)],['b','c']),
            ([dict(op='workflow',rows=[],limit=4)],[]),
        ],counterexamples={'normalize_only':{'normalize.cjs':NORMALIZE_FIXED},
                          'select_only':{'select.cjs':SELECT_FIXED}})
    value['scenario']['preserve_input_files']=['solution.cjs']
    if version==2:
        value['id']='multifile-handoff-v2'
        value['javascript_identity_profile']='normalize_records_v1'
        value['requirement']=value['requirement'].replace('returns new {id,priority} records:',
            'returns a fresh array and distinct fresh {id,priority} records, never reusing input objects:')
        value['cases'].append(([dict(op='normalize',rows=[dict(id='x',priority=2.5),dict(id='y',priority=0)])],
                              [dict(id='x',priority=2.5),dict(id='y',priority=0)]))
        value['cases'].append(([dict(op='normalize',rows=[])],[]))
        value['cases'].append(([dict(op='normalize',rows=[dict(id='same',priority=1),dict(id='same',priority=1)])],
                              [dict(id='same',priority=1),dict(id='same',priority=1)]))
        value['cases'].append(copy.deepcopy(value['cases'][6]))
    return value


class MultifileHandoff(ParentHandoff):
    task_id='multifile-handoff-v1'


class MultifileHandoffV2(ParentHandoff):
    task_id='multifile-handoff-v2'
