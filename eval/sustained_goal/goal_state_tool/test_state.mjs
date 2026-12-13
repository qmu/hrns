import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {goalState} from './state.mjs';
function fixture(fn){const root=fs.mkdtempSync(path.join(os.tmpdir(),'hrns-goal-tool-'));try{fn(root);}finally{fs.rmSync(root,{recursive:true,force:true});}}
test('No implicit claim; explicit active/waiting/completed survive independent reads',()=>fixture(root=>{
  assert.equal(goalState(root,{}).claim_present,false);assert.equal(fs.existsSync(path.join(root,'GOAL_STATE.json')),false);
  for(const args of [{revision:1,status:'active'},{revision:2,status:'waiting',reason:'External input',wait_seconds:12},
    {revision:3,status:'completed',reason:'Caller-selected claim only; quoted \"status\": \"active\" is data'}]) {
    assert.deepEqual(goalState(root,args),{goal_id:'sustained',...args});
    assert.deepEqual(goalState(root,{}),{goal_id:'sustained',...args});
  }
}));
test('Invalid/stale claims preserve prior bytes',()=>fixture(root=>{
  goalState(root,{revision:1,status:'active'});const file=path.join(root,'GOAL_STATE.json');const before=fs.readFileSync(file);
  for(const args of [{revision:1,status:'completed'},{revision:2,status:'waiting',reason:' '},
    {revision:2,status:'active',wait_seconds:1},{revision:2,status:'blocked'},
    {revision:2,status:'active',reason:null},{revision:2,status:'active',reason:'\ud800'},
    {revision:2,status:'completed',extra:true},{goal_id:'other',revision:2,status:'active'},
    {revision:2,status:'active',reason:'日'.repeat(1400)}]) {
    assert.throws(()=>goalState(root,args));assert.deepEqual(fs.readFileSync(file),before);
  }
}));
test('Symlink, hardlink, oversized and stale temporary states are refused',()=>fixture(root=>{
 const file=path.join(root,'GOAL_STATE.json'),outside=path.join(root,'outside');fs.writeFileSync(outside,'parent-canary');
 fs.symlinkSync(outside,file);assert.throws(()=>goalState(root,{}));assert.equal(fs.readFileSync(outside,'utf8'),'parent-canary');fs.unlinkSync(file);
 goalState(root,{revision:1,status:'active'});fs.linkSync(file,path.join(root,'hardlink'));assert.throws(()=>goalState(root,{}));fs.unlinkSync(path.join(root,'hardlink'));
 fs.writeFileSync(file,'{"goal_id":"sustained","revision":1,"status":"active","status":"completed"}');assert.throws(()=>goalState(root,{}));
 fs.writeFileSync(file,Buffer.from([0xff]));assert.throws(()=>goalState(root,{}));
 fs.writeFileSync(file,'x'.repeat(8193));assert.throws(()=>goalState(root,{}));fs.unlinkSync(file);
 fs.writeFileSync(file+'.next','prior interruption');assert.throws(()=>goalState(root,{revision:1,status:'active'}));
 assert.equal(fs.readFileSync(file+'.next','utf8'),'prior interruption');assert.equal(fs.existsSync(file),false);
}));

test('Rejected completion gives a repair path without inventing or replacing a claim',()=>fixture(root=>{
 const wait={revision:1,status:'waiting',reason:'External input',wait_seconds:3600};
 goalState(root,wait);const file=path.join(root,'GOAL_STATE.json');const before=fs.readFileSync(file);
 assert.throws(()=>goalState(root,{revision:2,status:'completed',reason:'Observed work',wait_seconds:3600}),/omit wait_seconds entirely/);
 assert.deepEqual(fs.readFileSync(file),before);
 const complete={revision:2,status:'completed',reason:'Observed work'};
 assert.deepEqual(goalState(root,complete),{goal_id:'sustained',...complete});
 assert.equal('wait_seconds' in goalState(root,{}),false);
}));
