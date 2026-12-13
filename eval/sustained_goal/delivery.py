"""Buffered Responses event delivery. No response text or reasoning is invented."""
import copy
import json


def events(response):
    if response.get('status') != 'completed' or not isinstance(response.get('output'),list):
        raise ValueError('completed response required for delivery')
    rows = [dict(type='response.created',response=dict(response,status='in_progress',output=[]))]
    for index,item in enumerate(response['output']):
        kind=item.get('type')
        if kind not in ['reasoning','message','function_call']:
            raise ValueError('unsupported output item')
        start=copy.deepcopy(item)
        if kind=='message': start['content']=[]
        if kind=='function_call': start['arguments']=''
        rows.append(dict(type='response.output_item.added',output_index=index,item=start))
        if kind=='function_call':
            rows.append(dict(type='response.function_call_arguments.delta',output_index=index,item_id=item['id'],delta=item['arguments']))
            rows.append(dict(type='response.function_call_arguments.done',output_index=index,item_id=item['id'],arguments=item['arguments']))
        elif kind=='message':
            for content_index,part in enumerate(item['content']):
                kind_part=part.get('type')
                if kind_part not in ['output_text','refusal']: raise ValueError('unsupported message part')
                field='text' if kind_part=='output_text' else 'refusal'
                fields=dict(output_index=index,item_id=item['id'],content_index=content_index)
                rows.extend([dict(type='response.content_part.added',**fields,part=dict(part,**{field:''})),
                    dict(type='response.'+kind_part+'.delta',**fields,delta=part[field]),
                    dict(type='response.'+kind_part+'.done',**fields,**{field:part[field]}),
                    dict(type='response.content_part.done',**fields,part=part)])
        rows.append(dict(type='response.output_item.done',output_index=index,item=item))
    rows.append(dict(type='response.completed',response=response))
    return b''.join(('event: '+r['type']+'\ndata: '+json.dumps(r,ensure_ascii=False)+'\n\n').encode() for r in rows)


def completed(payload):
    result=None
    for frame in payload.decode().replace('\r\n','\n').split('\n\n'):
        lines=[line[5:].lstrip() for line in frame.splitlines() if line.startswith('data:')]
        if not lines: continue
        event=json.loads('\n'.join(lines))
        if event.get('type')=='response.completed':
            if result is not None: raise ValueError('multiple completed responses')
            result=event['response']
    if result is None or result.get('status')!='completed': raise ValueError('no completed response')
    return result
