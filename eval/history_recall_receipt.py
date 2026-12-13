"""Prospective, read-only original-page receipt check. No historical grader change.
The controller must capture authentic events/source and establish its transition.
This checks observed bytes, not task correctness, active-graph authority or model ability.
"""
import hashlib,re
from native_memory_task_v1.grade import matched_tools
from native_memory_task_v1.oracle import encoded,loads


def verified(events,source_raw,needle,*,after_index,page_limit=2048):
    result=dict(verified=False,scope='controller_captured_original_page_only')
    try:
        if not isinstance(source_raw,bytes) or not 0<len(source_raw)<=4*1024*1024:raise ValueError('source bound')
        if not isinstance(needle,str) or not 0<len(needle.encode())<=1024:raise ValueError('needle bound')
        if type(page_limit) is not int or not 1<=page_limit<=65536:raise ValueError('page bound')
        if not isinstance(events,list) or len(events)>512 or len(encoded(events))>2*1024*1024:raise ValueError('events bound')
        if type(after_index) is not int or not -1<=after_index<len(events):raise ValueError('transition index')
        source_id=hashlib.sha256(source_raw).hexdigest();source_raw.decode('utf-8')
        # Pair the complete stream before considering any successful receipt.
        paired={name:matched_tools(events,name) for name in ('history_read','history_search')}
        starts={e['call_id']:i for i,e in enumerate(events) if e.get('type')=='tool_start'}
        for name,ends in paired.items():
            for index,event in ends:
                if not after_index<starts[event['call_id']]<index:continue
                args=loads(event.get('arguments',''));value=loads(event.get('result',''))
                if not isinstance(args,dict) or not isinstance(value,dict):continue
                offset=args.get('offset',0)
                if type(offset) is not int or offset<0:continue
                if name=='history_read':
                    if args.get('id')!=source_id or args.get('kind','source')!='source':continue
                    if offset>len(source_raw) or (offset<len(source_raw) and source_raw[offset]&0xc0==0x80):continue
                    pages=[value];byte_offset=offset
                else:
                    scanned=value.get('nodes_scanned');total=value.get('total_nodes');next_offset=value.get('next_offset')
                    if (value.get('historical_data') is not True or type(scanned) is not int or not 0<=scanned<=4
                        or type(total) is not int or not 0<=total<=128 or type(next_offset) is not int
                        or next_offset!=offset+scanned or next_offset>total or value.get('eof') is not (next_offset==total)
                        or not isinstance(value.get('generation'),str) or re.fullmatch('[0-9a-f]{64}',value['generation']) is None
                        or ('generation' in args and args['generation']!=value['generation'])):continue
                    matches=value.get('matches')
                    if not isinstance(matches,list) or len(matches)>scanned:continue
                    pages=[]
                    for match in matches:
                        if not isinstance(match,dict) or not isinstance(match.get('node'),str) or re.fullmatch('[0-9a-f]{64}',match['node']) is None:raise ValueError('node identity')
                        pages.append(match.get('source_page'))
                    byte_offset=0
                query=args.get('query')
                if name=='history_search' and query is None:continue
                if query is not None and (not isinstance(query,str) or not 1<=len(query.encode())<=256):continue
                for page in pages:
                    if not isinstance(page,dict) or page.get('id')!=source_id:continue
                    start=page.get('byte_offset');end=page.get('next_byte_offset');content=page.get('content')
                    if (page.get('sha256_verified') is not True or type(page.get('stored_bytes')) is not int
                        or page['stored_bytes']!=len(source_raw) or type(start) is not int or type(end) is not int
                        or not 0<=start<end<=len(source_raw) or end-start>page_limit or not isinstance(content,str)
                        or page.get('eof') is not (end==len(source_raw))):continue
                    if query is None:
                        if start!=byte_offset:continue
                    elif page.get('match_found') is not True or source_raw.find(query.encode(),byte_offset)!=start:continue
                    if source_raw[start:end]!=content.encode() or needle not in content:continue
                    result.update(verified=True,tool=name,call_id=event['call_id'],source_id=source_id,byte_offset=start,next_byte_offset=end)
                    return result
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
        result['reason']='invalid_or_unbound_receipt'
    return result
