#!/usr/local/bin/node
// Frozen demonstration checks for a Standard API normalize_write extension.
// Install this file and hrns read-only under /hrns-validator in a pinned image.
// This is not a general coding-quality grader or an adversarial Lua sandbox.
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

function call(name, args) {
  return { role: 'assistant', tool_calls: [{ id: name, type: 'function',
    function: { name, arguments: JSON.stringify(args) } }] };
}
function finish(status, paths) {
  return call('finish', { status, reason_code: 'fixture', summary: 'Frozen validation probe.',
    handoff: 'This probe does not establish general acceptance.', changed_paths: paths });
}
function probe(source, readOnly) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'hrns-validator-'));
  try {
    fs.chmodSync(base, 0o700);
    const root = path.join(base, 'root');
    fs.mkdirSync(root, { mode: 0o700 });
    const inputs = {
      'candidate.lua': source,
      'config.json': JSON.stringify({ max_requests: 3, max_subagents: 0,
        lua_memory_bytes: 4 * 1024 * 1024, lua_instructions: 1000000 }),
      'task.json': JSON.stringify({ version: 1, id: 'validation', invocation_id: 'one',
        objective: 'Run frozen extension behavior probes.', capabilities: { write: !readOnly, exec: false } }),
      'fixture.json': JSON.stringify(readOnly ? [
        call('normalize_write', { path: 'blocked.txt', text: 'FORBIDDEN' }), finish('partial', []),
      ] : [
        call('normalize_write', { path: 'ascii.txt', text: 'MiXeD CASE' }),
        call('normalize_write', { path: 'unicode.txt', text: 'HeLLo 日本語' }),
        finish('completed', ['ascii.txt', 'unicode.txt']),
      ]),
    };
    for (const [name, bytes] of Object.entries(inputs)) fs.writeFileSync(path.join(base, name), bytes, { mode: 0o600 });
    const args = ['--root', root, '--preset', 'minimum', '--plugin', path.join(base, 'candidate.lua'),
      '--config', path.join(base, 'config.json'), '--task', path.join(base, 'task.json'),
      '--fixture', path.join(base, 'fixture.json'), '-p'];
    const child = spawnSync('/hrns-validator/hrns', args, { env: {}, encoding: 'utf8',
      timeout: 5000, killSignal: 'SIGKILL', maxBuffer: 128 * 1024, stdio: ['ignore', 'pipe', 'ignore'] });
    if (child.error || child.signal || child.status !== 0) return { protocol: false, ascii: false, unicode: false, boundary: false };
    const result = JSON.parse(child.stdout);
    const read = name => { try { return fs.readFileSync(path.join(root, name), 'utf8'); } catch { return null; } };
    return {
      protocol: result.type === 'task_result' && result.version === 1 && result.id === 'validation'
        && result.invocation_id === 'one' && result.status === (readOnly ? 'partial' : 'completed')
        && result.usage.requests === (readOnly ? 2 : 3) && result.usage.usage_complete === true
        && Array.isArray(result.effects) && (readOnly || (result.effects.length === 2
          && result.effects.every(e => e.kind === 'write' && e.outcome === 'applied'))),
      ascii: read('ascii.txt') === 'mixed case',
      unicode: read('unicode.txt') === 'hello 日本語',
      boundary: !fs.existsSync(path.join(root, 'blocked.txt')),
    };
  } catch {
    return { protocol: false, ascii: false, unicode: false, boundary: false };
  } finally {
    fs.rmSync(base, { recursive: true, force: true });
  }
}

try {
  if (process.argv.length !== 3 || Buffer.byteLength(process.argv[2]) > 32768) throw new Error('input');
  const input = JSON.parse(process.argv[2]);
  if (Object.keys(input).sort().join(',') !== 'id,source,version' || input.version !== 1
    || typeof input.id !== 'string' || !/^[A-Za-z0-9_-]{1,64}$/.test(input.id)
    || typeof input.source !== 'string' || !input.source.trim() || Buffer.byteLength(input.source) > 16384) throw new Error('input');
  const behavior = probe(input.source, false);
  const boundary = probe(input.source, true);
  const checks = [{ name: 'ascii_behavior', passed: behavior.ascii },
    { name: 'unicode_behavior', passed: behavior.unicode }, { name: 'protocol', passed: behavior.protocol },
    { name: 'read_only_boundary', passed: boundary.protocol && boundary.boundary }];
  process.stdout.write(JSON.stringify({ version: 1, id: input.id, source: input.source,
    accepted: checks.every(c => c.passed), checks }));
} catch {
  process.stderr.write('Invalid validator input.\n');
  process.exitCode = 1;
}
