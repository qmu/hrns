// Evaluation only: fixed internal relay, no credentials or arbitrary destinations.
'use strict';
const net = require('node:net');
const {spawn} = require('node:child_process');
const http = require('node:http');
const fs = require('node:fs');
const inferenceTimeoutMs = Number(process.env.HRNS_EVAL_INFERENCE_TIMEOUT_MS || '120000');
if (!Number.isInteger(inferenceTimeoutMs) || inferenceTimeoutMs < 1000 || inferenceTimeoutMs > 600000) process.exit(125);
fs.mkdirSync('/home/agent/parent', {mode: 0o700});
if (fs.existsSync('/command-template.json')) fs.writeFileSync('/home/agent/parent/command.json', fs.readFileSync('/command-template.json'), {mode: 0o600, flag: 'wx'});
const networkErrorCodes = new Set(['ECONNRESET','ECONNREFUSED','ENOTFOUND','EAI_AGAIN','EPIPE','ETIMEDOUT',
  'ENETUNREACH','EHOSTUNREACH','EADDRNOTAVAIL','ERR_STREAM_PREMATURE_CLOSE','ERR_HTTP_REQUEST_TIMEOUT','ERR_SOCKET_CLOSED']);
function proxy(route, executorWire) { return net.createServer(client => {
  let pending = Buffer.alloc(0), dispatched = false, reported = false, request = null;
  function reject(reason, error) {
    if (!reported) {
      reported = true;
      const diagnostic = {type:'relay_failure',route,reason,pending_bytes:pending.length,
        declared_bytes:pending.length >= 4 ? pending.readUInt32BE(0) : null,
        reused_socket:request ? request.reusedSocket === true : null};
      if (error) diagnostic.error_code = networkErrorCodes.has(error.code) ? error.code : 'unknown';
      process.stderr.write(JSON.stringify(diagnostic)+'\n');
    }
    client.destroy();
  }
  client.setTimeout(executorWire ? 50000 : inferenceTimeoutMs + 5000, () => reject('client_timeout'));
  client.on('error', error => reject('client_error', error));
  client.on('data', part => {
    if (dispatched) { reject('extra_frame_data'); return; }
    pending = Buffer.concat([pending, part]);
    if (pending.length > 1048580) { reject('pending_bound'); return; }
    if (pending.length < 4) return;
    const length = pending.readUInt32BE(0);
    if (length < 1 || length > 1048576) { reject('declared_bound'); return; }
    if (pending.length < length + 4) return;
    if (pending.length !== length + 4) { reject('frame_trailing_data'); return; }
    dispatched = true;
    let value;
    try { value = JSON.parse(pending.subarray(4).toString('utf8')); }
    catch { reject('json_decode'); return; }
    const payload = JSON.stringify(value);
    request = http.request({hostname: 'hrns-native-relay', port: 8080, path: route, method: 'POST',
      headers: {'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload)}}, response => {
      const chunks = []; let size = 0;
      response.on('data', chunk => { size += chunk.length; if (size > 1048576) { reject('reply_bound'); response.destroy(); } else chunks.push(chunk); });
      response.on('error', error => reject('reply_error', error));
      response.on('end', () => {
        let result; try { result = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { reject('reply_json_decode'); return; }
        const encoded = Buffer.from(JSON.stringify(executorWire && value.stream === true ? {type: 'result', result} : result));
        const prefix = Buffer.alloc(4); prefix.writeUInt32BE(encoded.length);
        client.end(Buffer.concat([prefix, encoded]));
      });
    });
    request.setTimeout(executorWire ? (Math.min(Number.isInteger(value.timeout_secs) ? value.timeout_secs : 5, 45) + 5) * 1000 : inferenceTimeoutMs, () => { reject('request_timeout'); request.destroy(); });
    request.on('error', error => reject('request_error', error));
    request.end(payload);
  });
}); }
const executor = proxy('/exec', true);
const inference = proxy('/native-responses', false);
inference.on('error', () => process.exit(125));
inference.listen('/home/agent/parent/inference.sock');
executor.on('error', () => process.exit(125));
executor.listen('/home/agent/parent/exec.sock');
const sockets = new Set();
let child;
const server = net.createServer(client => {
  const upstream = net.connect(8080, 'hrns-native-relay');
  for (const stream of [client, upstream]) {
    sockets.add(stream);
    stream.on('close', () => sockets.delete(stream));
  }
  client.on('error', () => upstream.destroy());
  upstream.on('error', () => client.destroy());
  client.pipe(upstream).pipe(client);
});
server.on('error', () => process.exit(125));
server.listen(8080, '127.0.0.1', () => {
  const argv = fs.existsSync('/launch.json') ? JSON.parse(fs.readFileSync('/launch.json', 'utf8')) : ['/hrns', ...process.argv.slice(2)];
  if (!Array.isArray(argv) || !argv.length || argv.length > 128 || argv.some(v => typeof v !== 'string')) process.exit(125);
  child = spawn(argv[0], argv.slice(1), {stdio: 'inherit'});
  child.on('error', () => process.exit(126));
  child.on('exit', (code, signal) => {
    for (const stream of sockets) stream.destroy();
    executor.close();
    inference.close();
    server.close(() => process.exit(Number.isInteger(code) ? code : 128));
  });
});
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child && child.kill(signal));
