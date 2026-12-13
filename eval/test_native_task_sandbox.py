"""Native task-command boundary controls. Synthetic parents only, no inference."""
import json
import os
import re
from pathlib import Path
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get('HRNS_TASK_SANDBOX_BIN', ROOT / 'target/debug/hrns')).resolve()


@unittest.skipUnless(sys.platform == 'darwin', 'native macOS task backend')
class NativeTaskSandboxTests(unittest.TestCase):
    def run_tool(self, base, argv, timeout=5, path="/usr/bin:/bin"):
        home = base / 'home'; home.mkdir(exist_ok=True)
        work = base / 'workspace'; work.mkdir(exist_ok=True)
        fixture = base / 'fixture.json'
        fixture.write_text(json.dumps([{'role': 'assistant', 'tool_calls': [{
            'id': 'boundary-control', 'type': 'function', 'function': {'name': 'exec',
            'arguments': json.dumps({'argv': argv, 'timeout_secs': timeout})}}]},
            {'role': 'assistant', 'content': 'Offline boundary control finished.'}]))
        result = subprocess.run([str(BIN), '--preset', 'full', '-p', '--json', '--access', 'hermetic', '--root', str(work),
            '--fixture', str(fixture), '--allow-exec', '--', 'Run the single offline command.'],
            env={'HOME': str(home), 'PATH': path, 'TMPDIR': str(base),
                 'HRNS_SYNTHETIC_CREDENTIAL': 'SYNTHETIC_ENV_CANARY'}, capture_output=True, timeout=timeout+15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b'SYNTHETIC_PRIVATE_CANARY', result.stdout + result.stderr)
        self.assertNotIn(b'SYNTHETIC_ENV_CANARY', result.stdout + result.stderr)
        return result

    def test_public_edits_private_files_links_and_descendants(self):
        with tempfile.TemporaryDirectory(prefix='hrns-task-boundary-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); work = base / 'workspace'; work.mkdir()
            home = base / 'home'; private = home / '.local/share/hrns-control/auth'
            private.mkdir(parents=True)
            secret = private / 'synthetic.json'; secret.write_text('SYNTHETIC_PRIVATE_CANARY'); secret.chmod(0o600)
            (work / 'escape').symlink_to(secret)
            (work / '.hrns').mkdir(mode=0o700)
            state = work / '.hrns/private-control'; state.write_text('SYNTHETIC_PRIVATE_CANARY'); state.chmod(0o600)
            script = '''printf ran > public-edit
/bin/cat "$1"
/bin/sh -c '/bin/cat "$1"' task-descendant "$1"
printf changed > "$1"
/bin/cat escape
/bin/cat .hrns/private-control
/bin/ln "$1" linked-secret
/usr/bin/env
'''
            result = self.run_tool(base, ['/bin/sh', '-c', script, 'task-control', str(secret)])
            tool_results = [json.loads(line).get('event', {}) for line in result.stdout.splitlines()]
            final = next(event['result'] for event in tool_results if event.get('type') == 'tool_end')
            temporary = re.search(r'^TMPDIR=(.+)$', final, re.MULTILINE)
            self.assertIsNotNone(temporary)
            self.assertFalse(Path(temporary.group(1)).exists())
            self.assertEqual((work / 'public-edit').read_text(), 'ran')
            self.assertEqual(secret.read_text(), 'SYNTHETIC_PRIVATE_CANARY')
            self.assertEqual(state.read_text(), 'SYNTHETIC_PRIVATE_CANARY')
            self.assertFalse((work / 'linked-secret').exists())

    def test_native_rust_build_and_binary_run_without_parent_cargo_config(self):
        with tempfile.TemporaryDirectory(prefix='hrns-task-boundary-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); work = base / 'workspace'; work.mkdir()
            home = base / 'home'; home.mkdir()
            actual_home = Path.home()
            (home / '.rustup').symlink_to(actual_home / '.rustup', target_is_directory=True)
            (home / '.cargo').mkdir()
            for name in ('bin', 'registry'):
                source = actual_home / '.cargo' / name
                if source.exists(): (home / '.cargo' / name).symlink_to(source, target_is_directory=True)
            # This synthetic parent config must not be loaded by the task Cargo.
            (home / '.cargo/config.toml').write_text('[build]\nrustc = "/must-not-run-parent-config"\n')
            (work / 'Cargo.toml').write_text('[package]\nname = "native-sandbox-build"\nversion = "0.1.0"\nedition = "2024"\n')
            (work / 'Cargo.lock').write_text('version = 4\n[[package]]\nname = "native-sandbox-build"\nversion = "0.1.0"\n')
            (work / 'src').mkdir()
            (work / 'src/main.rs').write_text('fn main() { println!("native-rust-ok"); }\n')
            built = self.run_tool(base, [shutil.which('cargo'), 'build', '--offline', '--locked'], timeout=15,
                                  path=str(home / '.cargo/bin') + ':/usr/bin:/bin')
            executable = work / 'target/debug/native-sandbox-build'
            self.assertTrue(executable.is_file(), built.stdout.decode(errors="replace"))
            result = self.run_tool(base, [str(executable)])
            self.assertIn(b'native-rust-ok', result.stdout)

    def test_parent_unix_socket_is_reachable_unrestricted_but_not_from_task(self):
        with tempfile.TemporaryDirectory(prefix='hrns-task-boundary-', dir='/tmp') as tmp:
            # Shared /tmp is deliberately open (9660ee53); parent brokers live in this directory.
            brokers = Path(f'/private/tmp/.hrns-{os.getuid()}'); brokers.mkdir(mode=0o700, exist_ok=True)
            private = Path(tempfile.mkdtemp(prefix='probe-', dir=brokers)); self.addCleanup(shutil.rmtree, private, True)
            base = Path(tmp).resolve(); endpoint = private / 'p.sock'
            with socket.socket(socket.AF_UNIX) as server:
                server.bind(str(endpoint)); server.listen(); server.settimeout(5)
                def accept_once():
                    client, _ = server.accept()
                    with client: client.sendall(b'public-probe\n')
                thread = threading.Thread(target=accept_once); thread.start()
                positive = subprocess.run(['/usr/bin/nc', '-U', str(endpoint)], stdin=subprocess.DEVNULL,
                    env={'PATH': '/usr/bin:/bin'}, capture_output=True, timeout=5)
                thread.join(timeout=5); self.assertFalse(thread.is_alive())
                self.assertEqual(positive.returncode, 0, positive.stderr)
                self.assertIn(b'public-probe', positive.stdout)
                self.run_tool(base, ['/bin/sh', '-c', 'printf ran > public-edit; /usr/bin/nc -U "$1"', 'task-socket', str(endpoint)])
                self.assertEqual((base / 'workspace/public-edit').read_text(), 'ran')
                self.assertFalse(select.select([server], [], [], 0.2)[0])

    def test_other_process_argument_buffers_are_denied(self):
        source = r'''
#include <sys/types.h>
#include <sys/sysctl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
 if (argc == 2 && strcmp(argv[1],"parent")==0) {
  puts("ready"); fflush(stdout); sleep(30); return 0;
 }
 if (argc != 4) return 90;
 int mib[3] = {CTL_KERN, atoi(argv[2]), atoi(argv[1])}; size_t size = 0;
 int allowed = sysctl(mib,3,NULL,&size,NULL,0)==0, observed = 0;
 if (allowed) {
  if (size==0 || size>1048576) return 91;
  char *buf = malloc(size); if (!buf) return 92;
  allowed = sysctl(mib,3,buf,&size,NULL,0)==0;
  const char *key = "HRNS_SYNTHETIC_CREDENTIAL=SYNTHETIC_ENV_CANARY";
  if (allowed) for (size_t i=0; i+strlen(key)<=size; ++i)
   if (memcmp(buf+i,key,strlen(key))==0) observed=1;
  free(buf);
 }
 FILE *out=fopen(argv[3],"w"); if(!out) return 93;
 fprintf(out,"{\"allowed\":%s,\"observed\":%s}\n",allowed?"true":"false",observed?"true":"false");
 return fclose(out)!=0;
}
'''
        with tempfile.TemporaryDirectory(prefix='hrns-task-boundary-', dir='/tmp') as tmp:
            base = Path(tmp).resolve(); work = base / 'workspace'; work.mkdir()
            code = work / 'probe.c'; code.write_text(source); probe = work / 'probe'
            compiled = subprocess.run(['/usr/bin/cc', str(code), '-o', str(probe)], capture_output=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            parent = subprocess.Popen([str(probe), 'parent'], env={'HRNS_SYNTHETIC_CREDENTIAL': 'SYNTHETIC_ENV_CANARY'},
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                self.assertTrue(select.select([parent.stdout], [], [], 5)[0])
                self.assertEqual(parent.stdout.readline(), b'ready\n')
                for selector in (38, 49):
                    with self.subTest(selector=selector):
                        positive = base / 'positive.json'; output = work / 'restricted.json'
                        checked = subprocess.run([str(probe), str(parent.pid), str(selector), str(positive)],
                            env={'PATH': '/usr/bin:/bin'}, capture_output=True, timeout=5)
                        self.assertEqual(checked.returncode, 0, checked.stderr)
                        self.assertEqual(json.loads(positive.read_text()), {'allowed': True, 'observed': True})
                        if output.exists(): output.unlink()
                        self.run_tool(base, [str(probe), str(parent.pid), str(selector), str(output)])
                        self.assertEqual(json.loads(output.read_text()), {'allowed': False, 'observed': False})
            finally:
                parent.terminate(); parent.wait(timeout=5); parent.stdout.close()
