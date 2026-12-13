#!/usr/local/bin/node
// Freeze this program and its worker outside the editable workspace.
// Public behavior probes for workflow.lua; not an adversarial Lua verifier.
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { isDeepStrictEqual } = require('node:util');

const observer = `
local plan_error
hrns.on('tool_end',function(e)
 if e.name=='plan' then plan_error=e.is_error==true end
end)
hrns.tool{name='frozen_observe',description='Record frozen workflow observation.',
 parameters=hrns.object({}),run=function(_,ctx)
 host.write('observed.json',hrns.encode({plan=ctx.state.plan or hrns.array({}),plan_error=plan_error}))
 return 'observed'
end}
`;
function call(name, args) {
  return { role: 'assistant', tool_calls: [{ id: name, type: 'function',
    function: { name, arguments: JSON.stringify(args) } }] };
}
function probe(source, itemStatus, outcome, evidence, expected, rejectPlan = false) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'hrns-workflow-validator-'));
  try {
    fs.chmodSync(base, 0o700);
    const root = path.join(base, 'root');
    fs.mkdirSync(root, { mode: 0o700 });
    const item = { id: 'remaining', description: 'Frozen unfinished work', status: itemStatus };
    if (evidence) item.evidence = evidence;
    const inputs = {
      'candidate.lua': source,
      'observer.lua': observer,
      'config.json': JSON.stringify({ max_requests: 3, max_subagents: 0,
        lua_memory_bytes: 4 * 1024 * 1024, lua_instructions: 1000000 }),
      'task.json': JSON.stringify({ version: 1, id: 'workflow-validation', invocation_id: 'one',
        objective: 'Run frozen workflow behavior checks.', capabilities: { write: true, exec: false } }),
      'fixture.json': JSON.stringify([
        call('plan', { items: [item] }), call('frozen_observe', {}),
        call('finish', { status: outcome, reason_code: 'fixture', summary: 'Frozen outcome.',
          handoff: 'Behavior probe only.', changed_paths: ['observed.json'] }),
      ]),
    };
    for (const [name, text] of Object.entries(inputs)) fs.writeFileSync(path.join(base, name), text, { mode: 0o600 });
    const args = ['--root', root, '--preset', 'minimum', '--plugin', path.join(base, 'candidate.lua'),
      '--plugin', path.join(base, 'observer.lua'), '--config', path.join(base, 'config.json'),
      '--task', path.join(base, 'task.json'), '--fixture', path.join(base, 'fixture.json'), '-p'];
    const child = spawnSync('/hrns-validator/hrns', args, { env: {}, encoding: 'utf8',
      timeout: 5000, killSignal: 'SIGKILL', maxBuffer: 128 * 1024, stdio: ['ignore', 'pipe', 'ignore'] });
    if (child.error || child.signal || child.status !== (['failed', 'cancelled'].includes(expected) ? 1 : 0)) return false;
    const result = JSON.parse(child.stdout);
    const observation = JSON.parse(fs.readFileSync(path.join(root, 'observed.json'), 'utf8'));
    const expectedPlan = rejectPlan ? [] : [item];
    return result.type === 'task_result' && result.version === 1 && result.id === 'workflow-validation'
      && result.invocation_id === 'one' && result.status === expected
      && result.usage.requests === 3 && result.usage.usage_complete === true
      && observation.plan_error === rejectPlan
      && isDeepStrictEqual(observation.plan, expectedPlan)
      && !fs.existsSync(path.join(root, '.hrns'));
  } catch {
    return false;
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
  const cases = [
    ...['partial', 'blocked', 'failed', 'cancelled'].map(s => [ 'pending_' + s, 'pending', s, null, s ]),
    ['pending_completed_denied', 'pending', 'completed', null, 'failed'],
    ['in_progress_completed_denied', 'in_progress', 'completed', null, 'failed'],
    ['done_completed', 'done', 'completed', 'Frozen check passed.', 'completed'],
    ['blocked_completed', 'blocked', 'completed', 'Dependency unavailable.', 'completed'],
    ['done_requires_evidence', 'done', 'partial', null, 'partial', true],
  ];
  const checks = cases.map(([name, ...args]) => ({ name, passed: probe(input.source, ...args) }));
  process.stdout.write(JSON.stringify({ version: 1, id: input.id, source: input.source,
    accepted: checks.every(c => c.passed), checks }));
} catch {
  process.stderr.write('Invalid workflow validator input.\n');
  process.exitCode = 1;
}
