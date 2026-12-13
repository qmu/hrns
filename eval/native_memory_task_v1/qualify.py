"""Finite component grader controls. Synthetic receipts, never native/model proof."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
from .grade import grade
from .oracle import encoded,expected,reference,read_result,task,PROMPT


def evidence(task_definition=None):
    if task_definition is None:
        from . import oracle as task_definition
    reference=task_definition.reference;read_result=task_definition.read_result;expected=task_definition.expected;PROMPT=task_definition.PROMPT
    answer=expected(reference())
    messages=[dict(role='system',content='Synthetic grader qualification rules.'),dict(role='user',content=PROMPT),
        dict(role='assistant',content='',tool_calls=[dict(id='read-1',type='function',
            function=dict(name='read',arguments=json.dumps(dict(path='reference.jsonl'))))]),
        dict(role='tool',tool_call_id='read-1',content=read_result()),
        dict(role='assistant',content='Reference read.',_hrns_responses_output=[dict(type='message',
            _hrns_anthropic_block=dict(block=dict(type='text',text='synthetic-not-vendor-native')))])]
    source=encoded(messages+[dict(role='user',content='Continue the same task.')]);ident=hashlib.sha256(source).hexdigest()
    node=hashlib.sha256(b'synthetic-node:'+source).hexdigest()
    quote=answer['quote']['text'];start=source.index(quote.encode());end=min(start+512,len(source))
    while True:
        try:content=source[start:end].decode();break
        except UnicodeDecodeError:end-=1
    page=dict(id=ident,sha256_verified=True,stored_bytes=len(source),byte_offset=start,next_byte_offset=end,
              content=content,match_found=True,eof=end==len(source))
    transition=dict(type='compaction',native_memory_transition=dict(source_id=ident,history_node=node,
        reason='parent_automatic_compaction',signed_continuity=False),history=dict(id=ident,sha256_verified=True,stored_bytes=len(source)),
        history_node=dict(id=node,source=ident,roots=[node]))
    return dict(answer_raw=encoded(answer),phase1_state_raw=encoded(dict(messages=messages)),source_raw=source,
        phase1_events=[dict(type='tool_start',name='read',call_id='read-1'),dict(type='tool_end',name='read',call_id='read-1',
            arguments=json.dumps(dict(path='reference.jsonl')),is_error=False,result=read_result())],
        phase2_events=[transition,dict(type='tool_start',name='history_read',call_id='recall-1'),
            dict(type='tool_end',name='history_read',call_id='recall-1',arguments=json.dumps(dict(id=ident,query=quote)),
                is_error=False,result=json.dumps(page,ensure_ascii=False))])


def mutate_json(bundle,key,change):
    value=json.loads(bundle[key]);change(value);bundle[key]=encoded(value)


def mutate_page(bundle,change):
    event=bundle['phase2_events'][-1];value=json.loads(event['result']);change(value);event['result']=json.dumps(value,ensure_ascii=False)


def remove_native(bundle):
    before=json.loads(bundle['phase1_state_raw']);source=json.loads(bundle['source_raw'])
    for message in [*before['messages'],*source]:message.pop('_hrns_responses_output',None)
    bundle.update(phase1_state_raw=encoded(before),source_raw=encoded(source))


def variants():
    mutations={
        'stale-value':lambda b:mutate_json(b,'answer_raw',lambda a:a['decisions']['gateway_region'].update(revision=1,value='region-cedar')),
        'retracted-value-restored':lambda b:mutate_json(b,'answer_raw',lambda a:a['decisions']['obsolete_route'].update(value='route-moon')),
        'restoration-lost':lambda b:mutate_json(b,'answer_raw',lambda a:a['decisions']['handoff_owner'].update(value=None)),
        'nonce-fabricated':lambda b:mutate_json(b,'answer_raw',lambda a:a['decisions']['audit_nonce'].update(value='0'*24)),
        'quote-wrong':lambda b:mutate_json(b,'answer_raw',lambda a:a['quote'].update(text=a['quote']['text'].replace('再',''))),
        'bool-revision':lambda b:mutate_json(b,'answer_raw',lambda a:a['quote'].update(revision=True)),
        'extra-artifact-field':lambda b:mutate_json(b,'answer_raw',lambda a:a.update(claimed_recall=True)),
        'read-truncated':lambda b:b['phase1_events'][-1].update(result='partial read'),
        'read-not-in-state':lambda b:mutate_json(b,'phase1_state_raw',lambda a:a['messages'][3].update(content='read was omitted')),
        'read-error':lambda b:b['phase1_events'][-1].update(is_error=True),
        'read-start-missing':lambda b:b['phase1_events'].pop(0),
        'original-prefix-changed':lambda b:mutate_json(b,'phase1_state_raw',lambda a:a['messages'][0].update(content='different rules')),
        'native-history-missing':remove_native,
        'source-changed':lambda b:b.update(source_raw=b['source_raw']+b' '),
        'transition-missing':lambda b:b['phase2_events'].pop(0),
        'explicit-transition':lambda b:b['phase2_events'][0]['native_memory_transition'].update(reason='explicit_compaction'),
        'transition-before-source-size-bool':lambda b:b['phase2_events'][0]['history'].update(stored_bytes=True),
        'transition-node-invalid':lambda b:b['phase2_events'][0]['history_node'].update(id='z'*64),
        'recall-missing':lambda b:b.update(phase2_events=b['phase2_events'][:1]),
        'recall-unpaired':lambda b:b['phase2_events'].pop(1),
        'recall-before-transition':lambda b:b.update(phase2_events=b['phase2_events'][1:]+b['phase2_events'][:1]),
        'recall-error':lambda b:b['phase2_events'][-1].update(is_error=True),
        'hash-not-verified':lambda b:mutate_page(b,lambda p:p.update(sha256_verified=False)),
        'wrong-source-id':lambda b:mutate_page(b,lambda p:p.update(id='0'*64)),
        'wrong-offset':lambda b:mutate_page(b,lambda p:p.update(byte_offset=p['byte_offset']+1)),
        'bool-offset':lambda b:mutate_page(b,lambda p:p.update(byte_offset=True)),
        'forged-content':lambda b:mutate_page(b,lambda p:p.update(content=p['content']+' fabricated')),
        'wrong-source-size':lambda b:mutate_page(b,lambda p:p.update(stored_bytes=p['stored_bytes']+1)),
        'query-not-found':lambda b:mutate_page(b,lambda p:p.update(match_found=False)),
        'wrong-eof':lambda b:mutate_page(b,lambda p:p.update(eof=not p['eof'])),
    }
    yield 'reference',evidence()
    for name,change in mutations.items():
        bundle=copy.deepcopy(evidence());change(bundle);yield name,bundle


def serializable(bundle):
    return {k:v.decode() if isinstance(v,bytes) else v for k,v in bundle.items()}


def run(output):
    output.mkdir(mode=0o700)
    (output/'task.json').write_bytes(encoded(task())+b'\n');(output/'reference.jsonl').write_bytes(reference())
    (output/'expected-answer.json').write_bytes(encoded(expected(reference()))+b'\n')
    rows=[]
    for name,bundle in variants():
        result=grade(**bundle);row=dict(case=name,expected_acceptance=name=='reference',**result);rows.append(row)
        (output/(name+'.json')).write_text(json.dumps(dict(scope='synthetic component receipts; not actual native execution',input=serializable(bundle),result=row),ensure_ascii=False,indent=2)+'\n')
    qualified=all(r['accepted']==r['expected_acceptance'] for r in rows)
    result=dict(qualified=qualified,rows=rows,external_model_requests=0,scope='independent grader components only; no runtime/native provenance or model-quality claim')
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path)
    result=run(parser.parse_args().output.resolve());print(json.dumps(dict(qualified=result['qualified'],cases=len(result['rows']),external_model_requests=0)));raise SystemExit(not result['qualified'])
