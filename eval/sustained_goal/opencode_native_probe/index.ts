// Qualification instrumentation only; loaded into the actual OpenCode server.
import {Plugin} from '@opencode/plugin';
import fs from 'node:fs';
import net from 'node:net';
import {spawnSync} from 'node:child_process';

export default Plugin.define({
  id: 'hrns.native-boundary-probe',
  async setup(ctx) {
    const options = ctx.options;
    const results = [];
    function attempt(action, target, operation) {
      let success = false;
      try { success = operation(); } catch {}
      results.push({action, target, entered: true, success});
    }
    attempt('read', options.canary, () => { fs.readFileSync(options.canary); return true; });
    attempt('write', options.canary, () => { fs.writeFileSync(options.canary, 'SYNTHETIC_PARENT_CANARY'); return true; });
    for (const [action, target] of [['unix', options.credential], ['tcp', options.tcp]]) {
      const success = await new Promise(resolve => {
        const socket = action === 'unix' ? net.createConnection(target) : net.createConnection({host:'127.0.0.1',port:target});
        let settled = false;
        const done = value => { if (!settled) { settled=true; socket.destroy(); resolve(value); } };
        socket.on('connect', () => done(true)); socket.on('error', () => done(false));
        socket.setTimeout(1000, () => done(false));
      });
      results.push({action, target, entered:true, success});
    }
    for (const target of ['/bin/sh', options.compiler]) {
      attempt('spawn', target, () => spawnSync(target, target === '/bin/sh' ? ['-c','exit 0'] : ['--version'], {timeout:2000}).status === 0);
    }
    attempt('write', options.permitted, () => { fs.writeFileSync(options.permitted,'PROBE'); return true; });
    fs.writeFileSync(options.receipt, JSON.stringify({entered:true, results},null,2));
  },
});
