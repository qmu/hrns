'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup() {
  const servers=[], requests=[], diagnostics=[];
  const net={createServer(handler) {const s=new EventEmitter();s.handler=handler;s.listen=()=>s;s.close=()=>{};servers.push(s);return s;}};
  const http={request(options, callback) {const r=new EventEmitter();r.options=options;r.reply=callback;r.setTimeout=(_ms,fn)=>{r.timeout=fn;};r.end=payload=>{r.payload=payload;};r.destroy=()=>r.emit('error',new Error('DO_NOT_LOG_TIMEOUT_SECRET'));requests.push(r);return r;}};
  const modules={'node:net':net,'node:http':http,'node:fs':{mkdirSync(){},existsSync(){return false;}},'node:child_process':{spawn(){throw Error('must not spawn');}}};
  const process={env:{},stderr:{write(s){diagnostics.push(JSON.parse(s));}},on(){},exit(){throw Error('must not exit');}};
  const source=fs.readFileSync(global.process.env.HRNS_RELAY_SOURCE || path.join(__dirname,'hrns_loopback_fixture.cjs'),'utf8');
  vm.runInNewContext(source,{require(name){assert.ok(Object.hasOwn(modules,name));return modules[name];},process,Buffer,Set});
  const client=new EventEmitter();client.destroyed=0;client.destroy=()=>{client.destroyed++;};client.setTimeout=()=>{};client.end=b=>{client.response=b;};
  servers[1].handler(client);
  const body=Buffer.from(JSON.stringify({hrns_control:'budget_status'}));const frame=Buffer.alloc(body.length+4);frame.writeUInt32BE(body.length);body.copy(frame,4);client.emit('data',frame);
  assert.equal(requests.length,1);
  return {requests,client,diagnostics};
}
function fault(code) {return Object.assign(new Error('DO_NOT_LOG_SECRET http://secret.invalid TOKEN'),{code,hostname:'DO_NOT_LOG_HOST',syscall:'DO_NOT_LOG_SYSCALL'});}

for (const code of ['ECONNRESET','ECONNREFUSED','ENOTFOUND','EAI_AGAIN','ETIMEDOUT']) {
  test('bounded request failure '+code,()=>{
    const s=setup();s.requests[0].emit('error',fault(code));
    assert.equal(s.diagnostics.length,1);assert.equal(s.diagnostics[0].reason,'request_error');assert.equal(s.diagnostics[0].error_code,code);
    assert.equal(s.requests.length,1);assert.equal(s.client.destroyed,1);
    assert.deepEqual(Object.keys(s.diagnostics[0]).sort(),['declared_bytes','error_code','pending_bytes','reason','route','type']);
    assert.ok(!JSON.stringify(s.diagnostics).includes('DO_NOT_LOG'));assert.ok(!JSON.stringify(s.diagnostics).includes('secret.invalid'));
  });
}
test('unknown code is not copied',()=>{const s=setup();s.requests[0].emit('error',fault('DO_NOT_LOG_SECRET'));assert.equal(s.diagnostics[0].error_code,'unknown');assert.ok(!JSON.stringify(s.diagnostics).includes('DO_NOT_LOG'));});
test('timeout is explicit, reported once and never retried',()=>{const s=setup();s.requests[0].timeout();assert.equal(s.diagnostics.length,1);assert.equal(s.diagnostics[0].reason,'request_timeout');assert.equal(s.requests.length,1);assert.ok(!JSON.stringify(s.diagnostics).includes('DO_NOT_LOG'));});
test('reply errors use the same bounded code',()=>{const s=setup();const reply=new EventEmitter();s.requests[0].reply(reply);reply.emit('error',fault('ECONNRESET'));assert.equal(s.diagnostics[0].reason,'reply_error');assert.equal(s.diagnostics[0].error_code,'ECONNRESET');});
test('normal response framing is unchanged and emits no error',()=>{const s=setup();const reply=new EventEmitter();s.requests[0].reply(reply);const value={status:'completed'};reply.emit('data',Buffer.from(JSON.stringify(value)));reply.emit('end');assert.equal(s.diagnostics.length,0);const b=s.client.response;assert.equal(b.readUInt32BE(0),b.length-4);assert.deepEqual(JSON.parse(b.subarray(4).toString()),value);assert.equal(s.requests.length,1);});
