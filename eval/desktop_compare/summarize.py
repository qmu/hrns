import json,glob,sys
p=s=0
for f in sorted(glob.glob(sys.argv[1]+'/run-*.json')):
    j=json.load(open(f)); ok=j.get('success') is True; p+=ok; s+=j.get('state_success') is True
    st=j.get('steps') or []; i=j.get('interrupt_ns'); d=j.get('done_ns')
    print(j['scenario'],j['locale'][:2],'PASS' if ok else 'fail','state',j.get('state_success'),'|',str(j.get('reason'))[:60],'|',str(j.get('detail') or '')[:50],'| viol',j.get('violations'),'| steps',len(st),{x.get('plan_kind') for x in st},
      '| stop_ms',round((d-i)/1e6) if i and d else ('sent' if i else None),'| after_stop',sum((x.get('dispatch_ns') or 0)>=i for x in st) if i else None,'| reask',[(x['reask_reasons'],x.get('reask_problem')) for x in st if x.get('reask_count')])
print('pass',p,'state',s)
