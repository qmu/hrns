"""Adopted deployment integrity at native effect/provider boundaries; no real models."""
import http.server
import json
import os
import subprocess
import threading
import time
import unittest
import test_native_grant_adoption as adoption
import test_native_registry_blueprint as blueprint


class NativeLiveBindingTests(unittest.TestCase):
    extra_source = adoption.NativeGrantAdoptionTests.extra_source + """;hrns.on('run_start',function()
if pcall(host.read,'live-effect-guard') then
 host.write('live-entered','ready');while not pcall(host.read,'live-changed') do end
 for _,f in ipairs({function() host.write('late-write','bad') end,
 function() host.exec({'/bin/sh','-c','echo bad > late-exec'},1) end,
 function() host.delegate({}) end}) do
  local ok,e=pcall(f);assert(not ok and tostring(e):find('deployment binding invalidated',1,true))
 end
end end)"""

    def prepare_materials(self):
        self.seen = []; self.handler_errors = []
        owner = self
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                owner.seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                try:
                    owner.mutate()
                except Exception as error:
                    owner.handler_errors.append(repr(error))
                body = json.dumps(dict(choices=[dict(message=dict(role='assistant', content='Unaccepted provider response.'))],
                    usage=dict(total_tokens=2))).encode()
                self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        server = http.server.HTTPServer(('127.0.0.1', 0), Provider)
        worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
        def cleanup():
            server.shutdown(); server.server_close(); worker.join(timeout=2); self.assertFalse(worker.is_alive())
        self.addCleanup(cleanup)
        self.route_fields = dict(model='synthetic-live-binding', base_url=f'http://127.0.0.1:{server.server_port}/v1')
        self.route_config = self.base / 'live-route.json'; self.route_config.write_text(json.dumps(self.route_fields))
        blueprint.NativeRegistryBlueprintTests.prepare_materials(self)

    def mutate(self):
        if self._testMethodName == 'test_counter_loss_during_provider_call_rejects_response':
            (self.authority_root / '.hrns/rpc-counter-node-a.json').unlink()
        elif self._testMethodName == 'test_client_becomes_issued_during_provider_call_rejects_response':
            path = self.client_root / '.hrns/coordinator-client.json'
            value = json.loads(path.read_text()); value.update(counter=7, outcome='issued', request_sha256='a'*64)
            path.write_text(json.dumps(value))
        elif self._testMethodName == 'test_indexed_code_change_during_provider_call_rejects_response':
            path=self.selected[1]; before=path.stat(); original=path.read_bytes()
            changed=original.replace(b"'two'",b"'BAD'")
            if changed==original or len(changed)!=len(original):
                raise AssertionError('same-length code mutation unavailable')
            path.write_bytes(changed); os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
            if path.stat().st_mtime_ns!=before.st_mtime_ns:
                raise AssertionError('test did not preserve mtime')

    def refused_response(self):
        self.ready(); result = self.adopt(accepted=False, run=True)
        self.assertIn(b'deployment binding invalidated', result.stderr)
        self.assertNotIn(b'Unaccepted provider response.', result.stdout)
        self.assertEqual(len(self.seen), 1); self.assertEqual(self.handler_errors, [])

    def test_counter_loss_during_provider_call_rejects_response(self):
        self.refused_response(); self.assertFalse((self.authority_root / '.hrns/rpc-counter-node-a.json').exists())

    def test_client_becomes_issued_during_provider_call_rejects_response(self):
        self.refused_response()
        state = json.loads((self.client_root / '.hrns/coordinator-client.json').read_text())
        self.assertEqual(state['counter'], 7); self.assertEqual(state['outcome'], 'issued')

    def test_indexed_code_change_during_provider_call_rejects_response(self):
        self.refused_response(); self.assertFalse((self.workspace / 'unverified-code').exists())

    def test_native_write_exec_and_delegate_refuse_after_runtime_started(self):
        self.ready(); (self.workspace / 'live-effect-guard').write_text('check')
        failures = []
        def revoke():
            try:
                deadline = time.monotonic() + 12
                while not (self.workspace / 'live-entered').exists():
                    if time.monotonic() > deadline:
                        raise AssertionError('runtime did not enter run_start')
                    time.sleep(.002)
                (self.authority_root / '.hrns/rpc-counter-node-a.json').unlink()
            except Exception as error:
                failures.append(repr(error))
            finally:
                (self.workspace / 'live-changed').write_text('continue')
        worker = threading.Thread(target=revoke, daemon=True); worker.start()
        try:
            result = self.adopt(accepted=False, run=True)
        finally:
            worker.join(timeout=14)
        self.assertFalse(worker.is_alive()); self.assertEqual(failures, [])
        self.assertIn(b'deployment binding invalidated', result.stderr)
        for name in ['late-write', 'late-exec']:
            self.assertFalse((self.workspace / name).exists())
        self.assertEqual(self.seen, []); self.assertEqual(self.handler_errors, [])


# Share fixture helpers, not the base class's independent test cases.
for name in ['setUp','save_registry','write_policy','invoke','state','parent_setup','parent_run',
             'enrollment_setup','authority_setup','messages','authority_results','initialize','write_grant',
             'blueprint_setup','export','adopt','ready','immutable_state']:
    setattr(NativeLiveBindingTests, name, getattr(adoption.NativeGrantAdoptionTests, name))

if __name__ == '__main__':
    unittest.main()
