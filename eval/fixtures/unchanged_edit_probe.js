const fs=require('fs'),cp=require('child_process'),assert=require('assert');
const call=(id,name,args)=>({role:'assistant',tool_calls:[{id,type:'function',function:{name,arguments:JSON.stringify(args)}}]});
const outcomes=[];
for(const repair of [false,true]){
 const base='/tmp/'+(repair?'repair':'noop'),root=base+'/workspace';fs.mkdirSync(root,{recursive:true});
 fs.writeFileSync(root+'/source.txt','before\n');const before=fs.statSync(root+'/source.txt',{bigint:true});
 const messages=[call('noop','edit',{path:'source.txt',old:'before',new:'before'})];
 if(repair)messages.push(call('repair','edit',{path:'source.txt',old:'before',new:'after'}));
 messages.push(call('finish','finish',{status:repair?'completed':'partial',reason_code:'controlled',summary:'Controlled edit observation.',handoff:'No behavior test claim.',changed_paths:repair?['source.txt']:[]}));
 fs.writeFileSync(base+'/fixture.json',JSON.stringify(messages));
 fs.writeFileSync(base+'/task.json',JSON.stringify({version:1,id:'edit-check',invocation_id:repair?'repair':'noop',objective:'Inspect bounded edit behavior.',capabilities:{write:true,exec:false}}));
 const run=cp.spawnSync('/hrns',['--root',root,'--task',base+'/task.json','--fixture',base+'/fixture.json','-p'],{encoding:'utf8',timeout:15000});
 assert.strictEqual(run.status,0,run.stderr);const result=JSON.parse(run.stdout);
 assert.strictEqual(result.status,repair?'completed':'partial');
 assert.strictEqual(fs.readFileSync(root+'/source.txt','utf8'),repair?'after\n':'before\n');
 if(repair){assert.strictEqual(result.effects.length,1);assert.strictEqual(result.effects[0].changed,true)}
 else{assert.deepStrictEqual(result.effects,[]);assert.strictEqual(fs.statSync(root+'/source.txt',{bigint:true}).mtimeNs,before.mtimeNs)}
 outcomes.push({repair,result,source_unchanged:!repair,passed:true});
}
console.log(JSON.stringify({passed:true,outcomes}));