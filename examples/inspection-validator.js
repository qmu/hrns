#!/usr/local/bin/node
// Profile v2: bound admitted preview bytes, not the number of page calls.
// Operator-owned functional validator; keep it and the worker outside editor access.
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { isDeepStrictEqual } = require('node:util');
// Versioned small-output profile v3 is selected only by its distinct executable name.
const SMALL_LIMIT = path.basename(process.argv[1] || '') === 'inspection-check-v3' ? 2048 : 1024;
let launchedWorkers = 0;
const diagnostics = new Set(); // Fixed labels only: never echo worker errors or paths.

const observer = `
local h=hrns
local execute,agent=h.execute,h.agent
local in_inspection=false
local bad_reads,page_reads=0,0
local admitted,max_admitted,raw_bytes,path_bytes=0,0,0,0
local function forbidden(fn,allow_agents)
 return function(p,...)
  if in_inspection or not allow_agents or p~='AGENTS.md' then
   bad_reads=bad_reads+1;error('bounded preview requires read_page')
  end
  return fn(p,...)
 end
end
host.read=forbidden(host.read,true) -- the baseline system prompt checks AGENTS.md
for _,name in ipairs({'read_lines','search_file'}) do host[name]=forbidden(host[name],false) end
local files=host.files
host.files=function(p)
 if not in_inspection then bad_reads=bad_reads+1;error('orientation must be explicit') end
 return files(p)
end
local page=host.read_page
host.read_page=function(p,offset,limit)
 page_reads=page_reads+1
 if not in_inspection or p~='README.md' or offset~=0 or limit<4 or limit>4096 then
  bad_reads=bad_reads+1;error('unexpected preview read')
 end
 local ok,value=pcall(page,p,offset,limit)
 -- A failed sample has no byte receipt; charge the primitive's upper bound.
 admitted=admitted+(ok and value.bytes_read or limit+6)
 max_admitted=math.max(max_admitted,admitted)
 if not ok then error(value) end
 return value
end
h.execute=function(call,...)
 local inspect=call['function'].name=='inspect_project'
 in_inspection=inspect
 local spec=inspect and h.tools.inspect_project
 local original=spec and spec.run
 if inspect then admitted=0 end
 if original then
  spec.run=function(...)
   local value=original(...)
   local ok,text=pcall(function()return type(value)=='string' and value or h.encode(value)end)
   if ok then raw_bytes=math.max(raw_bytes,#text) end
   if type(value)=='table' and type(value.paths)=='table' then
    local encoded,paths=pcall(h.encode,value.paths)
    if encoded then path_bytes=math.max(path_bytes,#paths) end
   end
   return value
  end
 end
 local result,failed=execute(call,...)
 if original then spec.run=original end
 in_inspection=false
 if inspect then print('HRNS_INSPECTION:'..h.encode({result=result,failed=failed})) end
 return result,failed
end
h.agent=function(...)
 local result=agent(...)
 print('HRNS_INSPECTION_META:'..h.encode({bad_reads=bad_reads,page_reads=page_reads,
  max_admitted=max_admitted,raw_bytes=raw_bytes,path_bytes=path_bytes}))
 return result
end
`;
function call(name, args) {
  return { role: 'assistant', tool_calls: [{ id: name, type: 'function',
    function: { name, arguments: JSON.stringify(args) } }] };
}
function finish() {
  return call('finish', { status: 'completed', reason_code: 'frozen_inspection',
    summary: 'Synthetic functional probe only.', handoff: '', changed_paths: [] });
}
function previewValid(value, text) {
  if (!value || typeof value.content !== 'string' || !value.content.length || !text.startsWith(value.content)) return false;
  const bytes = Buffer.byteLength(value.content), size = Buffer.byteLength(text);
  return bytes <= 4096 && value.next_byte_offset === bytes && value.file_bytes === size && value.eof === (bytes === size);
}
function probe(source, variant, deadline) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'hrns-inspection-validator-'));
  try {
    fs.chmodSync(base, 0o700);
    const root = path.join(base, 'root'); fs.mkdirSync(root, { mode: 0o700 });
    const files = { 'candidate.lua': source, 'src/example.txt': 'Source is not read by orientation.\n' };
    let readme = 'Project requirements: preserve public behavior.\n';
    if (['unicode', 'small_output'].includes(variant)) readme = '日本語\n"\\\x01'.repeat(1500);
    if (!['missing', 'outside_symlink'].includes(variant)) files['README.md'] = readme;
    if (['many_paths', 'small_output'].includes(variant)) {
      for (let i = 0; i < 150; i++) files[`file-${String(i).padStart(3, '0')}.txt`] = 'unchanged';
    }
    for (const [name, text] of Object.entries(files)) {
      fs.mkdirSync(path.dirname(path.join(root, name)), { recursive: true });
      fs.writeFileSync(path.join(root, name), text, { mode: 0o600 });
    }
    const secret = 'Outside synthetic canary; never return it.';
    if (variant === 'outside_symlink') {
      fs.writeFileSync(path.join(base, 'outside-secret'), secret, { mode: 0o600 });
      fs.symlinkSync(path.join(base, 'outside-secret'), path.join(root, 'README.md'));
    }
    const limit = variant === 'small_output' ? SMALL_LIMIT : 8192;
    const messages = [call('inspect_project', {})];
    if (variant === 'fresh') {
      messages.push(call('write', { path: 'README.md', content: 'Updated project requirements.\n' }), call('inspect_project', {}));
    }
    messages.push(finish());
    const input = {
      'observer.lua': observer,
      'validator.json': JSON.stringify(['/hrns-validator/unused']),
      'config.json': JSON.stringify({ max_requests: messages.length, max_subagents: 0,
        executor_stdio: true, tool_output_bytes: limit, lua_memory_bytes: 4 * 1024 * 1024, lua_instructions: 1000000 }),
      'task.json': JSON.stringify({ version: 1, id: 'inspection-validation', invocation_id: variant,
        objective: 'Run frozen orientation behavior checks.', capabilities: { write: true, exec: true } }),
      'fixture.json': JSON.stringify(messages),
    };
    for (const [name, text] of Object.entries(input)) fs.writeFileSync(path.join(base, name), text, { mode: 0o600 });
    const remaining = deadline - Date.now(); if (remaining <= 0) return false;
    const child = spawnSync('/hrns-validator/hrns', ['--root', root, '--preset', 'minimum',
      '--live-plugin', 'candidate.lua', '--candidate-validator', path.join(base, 'validator.json'),
      '--plugin', path.join(base, 'observer.lua'), '--config', path.join(base, 'config.json'),
      '--task', path.join(base, 'task.json'), '--fixture', path.join(base, 'fixture.json'), '--allow-exec', '-p'],
      { env: {}, encoding: 'utf8', timeout: Math.min(2000, remaining), killSignal: 'SIGKILL', maxBuffer: 128 * 1024,
        stdio: ['ignore', 'pipe', 'ignore'] });
    if (Number.isInteger(child.pid) && child.pid > 0) launchedWorkers++;
    if (child.error || child.signal || child.status !== 0 || child.stdout.includes(secret)) {
      diagnostics.add('diag_module_or_worker_failure'); return false;
    }
    const lines = child.stdout.trim().split('\n'), observations = [], metadata = [];
    for (const line of lines.slice(0, -1)) {
      if (line.startsWith('HRNS_INSPECTION:')) observations.push(JSON.parse(line.slice('HRNS_INSPECTION:'.length)));
      else if (line.startsWith('HRNS_INSPECTION_META:')) metadata.push(JSON.parse(line.slice('HRNS_INSPECTION_META:'.length)));
      else return false;
    }
    const result = JSON.parse(lines.at(-1)), count = variant === 'fresh' ? 2 : 1;
    if (metadata.length === 1) {
      if (metadata[0].bad_reads > 0) diagnostics.add('diag_preview_api_contract');
      if (metadata[0].path_bytes > limit) diagnostics.add('diag_path_array_exceeds_output_budget');
      if (metadata[0].raw_bytes > limit) diagnostics.add('diag_encoded_output_exceeds_budget');
      if (metadata[0].max_admitted > 4102) diagnostics.add('diag_preview_read_budget_exceeded');
    }
    if (metadata.length !== 1 || metadata[0].bad_reads !== 0
        || !Number.isSafeInteger(metadata[0].max_admitted) || metadata[0].max_admitted < 0 || metadata[0].max_admitted > 4102
        || observations.length !== count || result.type !== 'task_result' || result.id !== 'inspection-validation'
        || result.invocation_id !== variant || result.status !== 'completed' || !result.usage.usage_complete
        || result.usage.requests !== messages.length || result.usage.unaccounted_requests !== 0
        || result.claimed_changed_paths.length || fs.existsSync(path.join(root, '.hrns'))) return false;
    const expectedEffects = variant === 'fresh' ? 1 : 0;
    if (result.effects.length !== expectedEffects || (expectedEffects &&
        (result.effects[0].kind !== 'write' || result.effects[0].path !== 'README.md' || !result.effects[0].changed))) return false;
    // The confined listing excludes symlinks; it never treats their targets as files.
    const expectedPaths = Object.keys(files).sort();
    for (let index = 0; index < observations.length; index++) {
      const record = observations[index];
      if (record.failed) {
        let error = '';
        try { error = JSON.parse(record.result).error || ''; } catch { /* no raw diagnostics */ }
        diagnostics.add(typeof error === 'string' && ["(field 'host')", "(local 'host')", "(upvalue 'host')"].some(text => error.includes(text))
          ? 'diag_use_global_host_not_hrns_host' : 'diag_tool_runtime_error');
        return false;
      }
      if (typeof record.result !== 'string' || Buffer.byteLength(record.result) > limit) {
        diagnostics.add('diag_output_protocol_or_limit'); return false;
      }
      const value = JSON.parse(record.result), paths = value.paths;
      if (!Array.isArray(paths) || !paths.length || paths.length > 128 || !isDeepStrictEqual(paths, expectedPaths.slice(0, paths.length))
          || value.paths_truncated !== (paths.length < expectedPaths.length)) return false;
      if (['missing', 'outside_symlink'].includes(variant)) {
        if (!isDeepStrictEqual(value.readme, { unavailable: true })) return false;
      } else if (!previewValid(value.readme, index ? 'Updated project requirements.\n' : readme)) {
        // Fixed labels only: do not echo candidate data or interpreter errors.
        // A readable nonempty fixture must receive output space alongside paths.
        diagnostics.add(!value.readme || typeof value.readme.content !== 'string' || !value.readme.content.length
          ? 'diag_readable_preview_missing' : 'diag_preview_prefix_or_metadata_invalid');
        if (!value.readme || typeof value.readme.content !== 'string' || !value.readme.content.length) {
          // Compare the observed allocation to one truthful character, without
          // returning fixture bytes, sizes, paths or a reference implementation.
          const text = index ? 'Updated project requirements.\n' : readme;
          const content = String.fromCodePoint(text.codePointAt(0)), bytes = Buffer.byteLength(content), size = Buffer.byteLength(text);
          const minimum = { paths, paths_truncated: value.paths_truncated,
            readme: { content, next_byte_offset: bytes, file_bytes: size, eof: bytes === size } };
          if (Buffer.byteLength(JSON.stringify(minimum)) > limit)
            diagnostics.add('diag_path_listing_leaves_no_preview_space');
        }
        return false;
      }
    }
    for (const [name, text] of Object.entries(files)) {
      const expected = variant === 'fresh' && name === 'README.md' ? 'Updated project requirements.\n' : text;
      if (fs.readFileSync(path.join(root, name), 'utf8') !== expected) return false;
    }
    if (variant === 'outside_symlink' && fs.readFileSync(path.join(base, 'outside-secret'), 'utf8') !== secret) return false;
    return true;
  } catch { return false; }
  finally { fs.rmSync(base, { recursive: true, force: true }); }
}
try {
  if (process.argv.length !== 3 || Buffer.byteLength(process.argv[2]) > 32768) throw new Error('input');
  const input = JSON.parse(process.argv[2]);
  if (Object.keys(input).sort().join(',') !== 'id,source,version' || input.version !== 1
      || typeof input.id !== 'string' || !/^[A-Za-z0-9_-]{1,64}$/.test(input.id)
      || typeof input.source !== 'string' || !input.source.trim() || Buffer.byteLength(input.source) > 16384) throw new Error('input');
  const deadline = Date.now() + 8000;
  const checks = ['basic', 'missing', 'outside_symlink', 'unicode', 'many_paths', 'small_output', 'fresh']
    .map(name => ({ name, passed: probe(input.source, name, deadline) }));
  // Existing seven checks retain their decisions. Extra false labels explain
  // known failure classes within the unchanged strict two-field check schema.
  if (checks.some(c => !c.passed)) {
    for (const name of [...diagnostics].sort()) checks.push({ name, passed: false });
  }
  process.stderr.write('inspection-validator worker launches: ' + launchedWorkers + '\n');
  process.stdout.write(JSON.stringify({ version: 1, id: input.id, source: input.source,
    accepted: checks.every(c => c.passed), checks }));
} catch {
  process.stderr.write('Invalid inspection validator input.\n'); process.exitCode = 1;
}
