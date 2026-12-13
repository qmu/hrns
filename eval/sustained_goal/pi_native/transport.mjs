// Evaluation adapter only. Commands execute in the existing Rust service, never
// in a Node child or host shell. No retries and no inherited environment on wire.
import fs from 'node:fs';
import path from 'node:path';
import net from 'node:net';

const LIMIT = 1024 * 1024;
const quote = value => "'" + value.replaceAll("'", "'\\''") + "'";
const within = (root, value) => value === root || value.startsWith(root + path.sep);

export function loadConfig(file) {
  const info = fs.lstatSync(file);
  if (!info.isFile() || info.nlink !== 1 || info.uid !== process.getuid() || (info.mode & 0o077) !== 0 || info.size > 8192) {
    throw new Error('private registered executor config required');
  }
  const config = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (!['output_limit,socket,wall_seconds,workspace','backend,output_limit,socket,wall_seconds,workspace'].includes(Object.keys(config).sort().join(','))
      || (config.backend !== undefined && !['linux_native_v1','macos_parent_fixture_v1'].includes(config.backend))
      || !Number.isInteger(config.wall_seconds) || config.wall_seconds < 1 || config.wall_seconds > 45
      || !Number.isInteger(config.output_limit) || config.output_limit < 1 || config.output_limit > 65536
      || typeof config.socket !== 'string' || typeof config.workspace !== 'string'
      || !path.isAbsolute(config.socket) || !path.isAbsolute(config.workspace)) {
    throw new Error('bounded native executor configuration required');
  }
  const workspace = fs.realpathSync(config.workspace);
  // Bun on macOS cannot realpath a Unix socket. Resolve its parent and
  // reject a symlink leaf instead of following it.
  const socket = path.join(fs.realpathSync(path.dirname(config.socket)), path.basename(config.socket));
  const socketInfo = fs.lstatSync(socket);
  const parent = fs.statSync(path.dirname(socket));
  if (!fs.statSync(workspace).isDirectory() || within(workspace, fs.realpathSync(file))
      || within(workspace, socket) || !socketInfo.isSocket() || socketInfo.uid !== process.getuid()
      || parent.uid !== process.getuid() || (parent.mode & 0o077) !== 0) {
    throw new Error('exclusive external native socket required');
  }
  return Object.freeze({...config, workspace, socket});
}

export function nativeRequest(config, command, cwd, {signal, timeout} = {}) {
  if (typeof command !== 'string' || !command.length || Buffer.byteLength(command) > 65536 || command.includes('\0')) {
    return Promise.reject(new Error('bounded command required'));
  }
  let absolute;
  try { absolute = fs.realpathSync(cwd); } catch { return Promise.reject(new Error('workspace cwd required')); }
  if (!within(config.workspace, absolute)) return Promise.reject(new Error('cwd outside registered workspace'));
  if (timeout !== undefined && (!Number.isInteger(timeout) || timeout < 1)) return Promise.reject(new Error('integer timeout seconds required'));
  const seconds = Math.min(timeout ?? config.wall_seconds, config.wall_seconds);
  const relative = path.relative(config.workspace, absolute);
  const script = relative ? `cd -- ${quote(relative)}\n${command}` : command;
  const argv = config.backend === 'macos_parent_fixture_v1' ? ['/bin/sh', '-c', script] : ['/bin/busybox', 'sh', '-c', script];
  const body = Buffer.from(JSON.stringify({argv, timeout_secs: seconds, output_limit: config.output_limit}));
  if (body.length > LIMIT) return Promise.reject(new Error('native request bound exceeded'));
  if (signal?.aborted) return Promise.reject(new Error('aborted'));
  return new Promise((resolve, reject) => {
    const socket = net.createConnection(config.socket);
    let bytes = Buffer.alloc(0), size, done = false;
    const finish = (error, value) => {
      if (done) return;
      done = true; clearTimeout(timer); signal?.removeEventListener('abort', abort); socket.destroy();
      if (error) reject(error); else resolve(value);
    };
    const fail = () => finish(new Error('native executor transport failed; cleanup unconfirmed; no retry'));
    const abort = () => finish(new Error('aborted'));
    const timer = setTimeout(fail, (seconds + 45) * 1000);
    signal?.addEventListener('abort', abort, {once: true});
    socket.on('connect', () => {
      const prefix = Buffer.alloc(4); prefix.writeUInt32BE(body.length);
      socket.write(Buffer.concat([prefix, body])); // Keep write side open: disconnect means cancellation.
    });
    socket.on('data', chunk => {
      if (bytes.length + chunk.length > LIMIT + 4) return fail();
      bytes = Buffer.concat([bytes, chunk]);
      if (bytes.length >= 4 && size === undefined) {
        size = bytes.readUInt32BE(0);
        if (!size || size > LIMIT) return fail();
      }
      if (size !== undefined && bytes.length > size + 4) fail();
    });
    socket.on('error', fail);
    socket.on('end', () => {
      if (done) return;
      if (size === undefined || bytes.length !== size + 4) return fail();
      let value;
      try { value = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes.subarray(4))); } catch { return fail(); }
      if (value.error != null || value.cleanup_confirmed !== true
          || typeof value.stdout !== 'string' || typeof value.stderr !== 'string'
          || typeof value.timed_out !== 'boolean' || typeof value.truncated !== 'boolean'
          || !(Number.isSafeInteger(value.exit_code) || value.exit_code === null && value.timed_out)
          || Buffer.byteLength(value.stdout) > config.output_limit * 3
          || Buffer.byteLength(value.stderr) > config.output_limit * 3) {
        return finish(new Error('invalid native receipt or unconfirmed cleanup; no retry'));
      }
      for (const channel of ['stdout', 'stderr']) {
        const buffer = Buffer.from(value[channel]);
        if (buffer.length > config.output_limit) {
          let end = config.output_limit;
          while (end > 0 && (buffer[end] & 0xc0) === 0x80) end--;
          value[channel] = buffer.subarray(0, end).toString('utf8'); value.truncated = true;
        }
      }
      finish(null, value);
    });
    socket.on('close', () => { if (!done) fail(); });
    if (signal?.aborted) abort();
  });
}

export function createNativeBashOperations(config) {
  return {
    async exec(command, cwd, {onData, signal, timeout} = {}) {
      // Pi supplies its shell environment here. It is deliberately not forwarded.
      const receipt = await nativeRequest(config, command, cwd, {signal, timeout});
      onData?.(Buffer.from(receipt.stdout)); onData?.(Buffer.from(receipt.stderr));
      if (receipt.timed_out) throw new Error(`timeout:${Math.min(timeout ?? config.wall_seconds, config.wall_seconds)}`);
      if (receipt.truncated) throw new Error('Native output truncated; command returned but evidence is incomplete.');
      return {exitCode: receipt.exit_code};
    },
  };
}
