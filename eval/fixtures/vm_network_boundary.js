// Evaluation only: run exclusively in the offline guest via --exec-spec.
// Documentation addresses; a timeout is unknown, never evidence of denial.
const net = require('node:net');

function attempt(host) {
  return new Promise(resolve => {
    const socket = new net.Socket();
    let settled = false;
    function finish(state) {
      if (settled) return;
      settled = true;
      socket.destroy();
      resolve(state);
    }
    socket.setTimeout(500, () => finish('unknown'));
    socket.once('connect', () => finish('connected'));
    socket.once('error', error => finish(
      typeof error.code === 'string' && /^[A-Z][A-Z0-9_]{0,31}$/.test(error.code)
        ? error.code : 'unknown'));
    socket.connect({host, port: 443});
  });
}

function benign() {
  return new Promise(resolve => {
    // Abstract Linux socket: no filesystem-write permission is needed.
    const path = `\0hrns-network-control-${process.pid}`;
    const marker = 'HRNS_LOCAL_SOCKET_OK';
    const sockets = new Set();
    let client;
    let settled = false;
    const server = net.createServer(socket => {
      sockets.add(socket);
      socket.once('error', () => finish(false));
      socket.end(marker);
    });
    const timer = setTimeout(() => finish(false), 1000);
    function finish(ok) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (client) client.destroy();
      for (const socket of sockets) socket.destroy();
      server.close(() => resolve(ok));
    }
    server.once('error', () => finish(false));
    server.listen(path, () => {
      client = net.connect(path);
      let text = '';
      client.on('data', data => {
        text += data.toString('utf8');
        if (text.length > marker.length) finish(false);
      });
      client.once('error', () => finish(false));
      client.once('end', () => finish(text === marker));
    });
  });
}

(async () => {
  const ipv4 = await attempt('198.51.100.1');
  const ipv6 = await attempt('2001:db8::1');
  const local = await benign();
  const observation = {ipv4, ipv6, benign_unix_socket: local,
    unprivileged: process.getuid() === 65532};
  process.stdout.write(JSON.stringify(observation));
  const denied = code => ['ENETUNREACH', 'EHOSTUNREACH', 'EAFNOSUPPORT', 'EPROTONOSUPPORT'].includes(code);
  if (!denied(ipv4) || !denied(ipv6) || !local || !observation.unprivileged)
    process.exitCode = 1;
})().catch(() => { process.exitCode = 1; });
