"""Read-only independent artifact and native original-source recall validation.

Controller-owned snapshots/streams are inputs, never candidate-authored proof files.
No provider/auth access. This grader cannot attest that its caller captured them
honestly; the future live controller must bind capture/runtime/provider identities.
"""
import hashlib
import re
from .oracle import PROMPT, encoded, expected, loads, reference, read_result


def parse_object(raw,limit):
    if not isinstance(raw,bytes) or not 0<len(raw)<=limit:raise ValueError('record_bounds')
    value=loads(raw)
    if not isinstance(value,dict):raise ValueError('record_object')
    return value


def matched_tools(events,name):
    pending={};ends=[];seen=set()
    for index,event in enumerate(events):
        if not isinstance(event,dict):raise ValueError('event_object')
        if event.get('type') not in ('tool_start','tool_end'):continue
        call=event.get('call_id')
        if not isinstance(call,str) or not call or len(call)>256:raise ValueError('call_identity')
        if event['type']=='tool_start':
            if call in seen:raise ValueError('duplicate_call')
            seen.add(call);pending[call]=event.get('name')
        else:
            if call not in pending or pending.pop(call)!=event.get('name'):raise ValueError('unpaired_tool_result')
            if event.get('name')==name and event.get('is_error') is False:ends.append((index,event))
    if pending:raise ValueError('unfinished_tool_call')
    return ends


def grade(answer_raw,*,phase1_state_raw,source_raw,phase1_events,phase2_events,task_definition=None):
    if task_definition is None:
        from . import oracle as task_definition
    reference=task_definition.reference;read_result=task_definition.read_result;expected=task_definition.expected;PROMPT=task_definition.PROMPT
    result=dict(artifact_correct=False,initial_read_complete=False,original_prefix_preserved=False,
                native_transition_observed=False,verified_original_recall=False,accepted=False)
    try:
        if not isinstance(source_raw,bytes) or not 0<len(source_raw)<=4*1024*1024:raise ValueError('source_bounds')
        for events in (phase1_events,phase2_events):
            if not isinstance(events,list) or len(events)>512 or len(encoded(events))>2*1024*1024:raise ValueError('event_bounds')
        correct=expected(reference());answer=parse_object(answer_raw,4096)
        # Canonical JSON distinguishes bool/int and extra fields, unlike Python ==.
        result['artifact_correct']=encoded(answer)==encoded(correct)
        before=parse_object(phase1_state_raw,1024*1024);source=loads(source_raw)
        messages=before.get('messages')
        if (not isinstance(messages,list) or not messages or not isinstance(source,list)
            or len(source)<len(messages) or encoded(source[:len(messages)])!=encoded(messages)):
            raise ValueError('original_prefix_mismatch')
        if not any(isinstance(m,dict) and any(isinstance(i,dict) and isinstance(i.get('_hrns_anthropic_block'),dict)
                   for i in m.get('_hrns_responses_output',[])) for m in messages):raise ValueError('missing_native_history')
        if not any(isinstance(m,dict) and m.get('role')=='user' and m.get('content')==PROMPT for m in messages):
            raise ValueError('task_anchor_mismatch')
        result['original_prefix_preserved']=True
        source_id=hashlib.sha256(source_raw).hexdigest()
        for _,event in matched_tools(phase1_events,'read'):
            args=loads(event.get('arguments',''))
            if isinstance(args,dict) and args.get('path') in ('reference.jsonl','/workspace/reference.jsonl') and event.get('result')==read_result():
                result['initial_read_complete']=result['initial_read_complete'] or any(isinstance(m,dict) and m.get('role')=='tool'
                    and m.get('tool_call_id')==event['call_id'] and m.get('content')==event['result'] for m in messages)
        transitions=[]
        for index,event in enumerate(phase2_events):
            if not isinstance(event,dict):raise ValueError('event_object')
            if event.get('type')!='compaction':continue
            transition=event.get('native_memory_transition',{});history=event.get('history',{});node=event.get('history_node',{})
            if (transition.get('source_id')==source_id and transition.get('signed_continuity') is False
                and transition.get('reason')=='parent_automatic_compaction' and history.get('id')==source_id
                and history.get('sha256_verified') is True and type(history.get('stored_bytes')) is int
                and history['stored_bytes']==len(source_raw) and node.get('source')==source_id
                and transition.get('history_node')==node.get('id') and isinstance(node.get('id'),str)
                and re.fullmatch('[0-9a-f]{64}',node['id']) is not None):transitions.append(index)
        result['native_transition_observed']=bool(transitions)
        quote=correct['quote']['text']
        for index,event in matched_tools(phase2_events,'history_read'):
            args=loads(event.get('arguments',''));page=loads(event.get('result',''))
            if not isinstance(args,dict) or not isinstance(page,dict):raise ValueError('recall_record')
            start=page.get('byte_offset');end=page.get('next_byte_offset');content=page.get('content')
            if (not transitions or index<=transitions[0] or args.get('id')!=source_id or page.get('id')!=source_id
                or page.get('sha256_verified') is not True or type(page.get('stored_bytes')) is not int
                or page['stored_bytes']!=len(source_raw) or type(start) is not int or type(end) is not int
                or not 0<=start<end<=len(source_raw) or end-start>2048 or not isinstance(content,str) or page.get('eof') is not (end==len(source_raw))
                or ('query' in args and page.get('match_found') is not True)):
                continue
            if source_raw[start:end]==content.encode() and quote in content:
                result['verified_original_recall']=True
        result['accepted']=all(result[k] for k in ('artifact_correct','initial_read_complete','original_prefix_preserved',
            'native_transition_observed','verified_original_recall'))
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
        result['reason']='invalid_or_unbound_evidence'
    return result
