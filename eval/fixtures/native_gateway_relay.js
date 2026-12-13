// Evaluator-owned relay from an internal-only Docker network to the parent gateway.
// It forwards each connection to one fixed address and rewrites only the Host
// header, because the gateway admits exactly 127.0.0.1:<port>. No credentials.
'use strict';
const net = require('net');
const [, , listen, host, port] = process.argv;
if (!/^\d+$/.test(listen) || !/^\d+$/.test(port) || !host) process.exit(2);
const expected = `Host: 127.0.0.1:${port}`;
const codes = new Set(['ECONNRESET','ECONNREFUSED','ENOTFOUND','EAI_AGAIN','EPIPE','ETIMEDOUT','ENETUNREACH','EHOSTUNREACH','EADDRNOTAVAIL']);
let diagnostics = 0;
net.createServer((client) => {
  let head = Buffer.alloc(0), upstream = null, reported = false;
  function reject(reason, error) {
    if (!reported && diagnostics < 64) {
      diagnostics++;
      process.stdout.write(JSON.stringify({type:'native_gateway_relay_failure',reason,
        buffer_bytes:head.length,error_code:error ? (codes.has(error.code) ? error.code : 'unknown') : null})+'\n');
    }
    reported = true;
    client.destroy();
    if (upstream) upstream.destroy();
  }
  client.on('error', error => reject('client_error', error));
  client.on('end', () => upstream && upstream.end());
  client.on('data', (chunk) => {
    if (upstream) { upstream.write(chunk); return; }
    head = Buffer.concat([head, chunk]);
    const end = head.indexOf('\r\n\r\n');
    // The bound is for headers, not a body coalesced in the same TCP read.
    if (end < 0) {
      if (head.length > 65536) reject('header_bound');
      return;
    }
    if (end + 4 > 65536) { reject('header_bound'); return; }
    const lines = head.subarray(0, end).toString('latin1').split('\r\n');
    const hosts = lines.filter((line) => /^host:/i.test(line)).length;
    if (hosts !== 1) { reject('host_count'); return; }
    const rewritten = lines.map((line) => (/^host:/i.test(line) ? expected : line)).join('\r\n');
    upstream = net.connect(Number(port), host);
    upstream.on('error', error => reject('upstream_error', error));
    let replyBytes = 0;
    upstream.on('data', chunk => { replyBytes += chunk.length; });
    upstream.on('end', () => { if (replyBytes === 0) reject('upstream_eof_without_reply'); });
    upstream.pipe(client);
    upstream.write(Buffer.concat([Buffer.from(rewritten, 'latin1'), head.subarray(end)]));
  });
}).listen(Number(listen), '0.0.0.0');
