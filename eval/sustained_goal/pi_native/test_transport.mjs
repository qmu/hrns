import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import {loadConfig, nativeRequest, createNativeBashOperations} from './transport.mjs';

const receipt = extra => ({stdout: 'fixture', stderr: '', exit_code: 0, timed_out: false, truncated: false, cleanup_confirmed: true, ...extra});
async function fixture(handler, action) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'hrns-pi-transport-')));
  const workspace = path.join(root, 'workspace'); fs.mkdirSync(workspace);
  const socket = path.join(root, 'exec.sock'); const requests = [];
  const server = net.createServer(connection => {
    let data = Buffer.alloc(0);
    connection.on('error', () => {});
    connection.on('data', chunk => {
      data = Buffer.concat([data, chunk]);
      if (data.length >= 4 && data.length === 4 + data.readUInt32BE(0)) {
        requests.push(JSON.parse(data.subarray(4).toString()));
        handler(connection, requests.at(-1));
      }
    });
  });
  await new Promise(resolve => server.listen(socket, resolve));
  const file = path.join(root, 'config.json');
  fs.writeFileSync(file, JSON.stringify({socket, workspace, wall_seconds: 45, output_limit: 8192}), {mode: 0o600});
  try { await action(loadConfig(file), requests, root, file); }
  finally { await new Promise(resolve => server.close(resolve)); fs.rmSync(root, {recursive: true, force: true}); }
}
function reply(connection, value) {
  const body = Buffer.from(JSON.stringify(value)); const header = Buffer.alloc(4); header.writeUInt32BE(body.length);
  connection.end(Buffer.concat([header, body]));
}

test('registered cwd, caps and no inherited env on the wire', async () => {
  await fixture((c) => reply(c, receipt()), async (config, requests, root) => {
    const cwd = path.join(config.workspace, "child's dir"); fs.mkdirSync(cwd);
    const chunks = [];
    const result = await createNativeBashOperations(config).exec('printf ok', cwd, {
      env: {SECRET: 'PARENT_CANARY'}, timeout: 999, onData: chunk => chunks.push(chunk.toString()),
    });
    assert.equal(result.exitCode, 0); assert.equal(chunks.join(''), 'fixture');
    assert.deepEqual(Object.keys(requests[0]).sort(), ['argv', 'output_limit', 'timeout_secs']);
    assert.equal(requests[0].timeout_secs, 45);
    assert.equal(requests[0].argv[3], "cd -- 'child'\\''s dir'\nprintf ok");
    assert.ok(!JSON.stringify(requests[0]).includes('PARENT_CANARY'));
    await assert.rejects(nativeRequest(config, 'touch bad', root), /outside/);
    const aborted = new AbortController(); aborted.abort();
    await assert.rejects(nativeRequest(config, 'touch bad', config.workspace, {signal: aborted.signal}), /aborted/);
    assert.equal(requests.length, 1);
  });
});

test('missing cleanup and truncated output never become a successful tool result', async () => {
  for (const bad of [receipt({cleanup_confirmed: false}), receipt({truncated: true}), receipt({stdout: '雪'.repeat(4097)}), receipt({timed_out: true, exit_code: null})]) {
    await fixture(c => reply(c, bad), async (config, requests) => {
      await assert.rejects(createNativeBashOperations(config).exec('fixture', config.workspace, {onData() {}}));
      assert.equal(requests.length, 1);
    });
  }
});

test('partial response, invalid UTF-8 and oversized length fail without retries', async () => {
  const invalid = Buffer.from(JSON.stringify(receipt())); invalid[invalid.indexOf('fixture')] = 0xff;
  const prefix = Buffer.alloc(4); prefix.writeUInt32BE(invalid.length);
  for (const malformed of [Buffer.from([0,0,0,10,123]), Buffer.from([0,32,0,0]), Buffer.concat([prefix, invalid])]) {
    await fixture(c => c.end(malformed), async (config, requests) => {
      await assert.rejects(nativeRequest(config, 'fixture', config.workspace), /unconfirmed/);
      assert.equal(requests.length, 1);
    });
  }
});

test('config cannot be writable by another user or live in candidate workspace', async () => {
  await fixture(c => reply(c, receipt()), async (config, requests, root, file) => {
    fs.chmodSync(file, 0o644); assert.throws(() => loadConfig(file), /private/);
    fs.chmodSync(file, 0o600);
    const inside = path.join(config.workspace, 'config.json'); fs.copyFileSync(file, inside); fs.chmodSync(inside, 0o600);
    assert.throws(() => loadConfig(inside), /external/); assert.equal(requests.length, 0);
  });
});

test('abort after dispatch rejects without a second attempt or a success receipt', async () => {
  const controller = new AbortController();
  await fixture(() => controller.abort(), async (config, requests) => {
    await assert.rejects(nativeRequest(config, 'fixture', config.workspace, {signal: controller.signal}), /aborted/);
    assert.equal(requests.length, 1);
  });
});

test('socket symlink leaf is refused while canonical parent remains supported', async () => {
  await fixture(c => reply(c, receipt()), async (config, requests, root, file) => {
    const alias = path.join(root, 'alias.sock'); fs.symlinkSync(config.socket, alias);
    fs.writeFileSync(file, JSON.stringify({...config, socket: alias}));
    assert.throws(() => loadConfig(file), /external/);
    assert.equal(requests.length, 0);
  });
});

test('macOS fixture requires explicit backend; unknown backends never dispatch', async()=>{
 await fixture(c=>reply(c,receipt()),async(config,requests,root,file)=>{
  fs.writeFileSync(file,JSON.stringify({...config,backend:'unknown'}));
  assert.throws(()=>loadConfig(file),/bounded/);assert.equal(requests.length,0);
  fs.writeFileSync(file,JSON.stringify({...config,backend:'macos_parent_fixture_v1'}));
  await nativeRequest(loadConfig(file),'printf ok',config.workspace);
  assert.deepEqual(requests[0].argv,['/bin/sh','-c','printf ok']);
 });
});
