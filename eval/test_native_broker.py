"""Native Unix broker boundaries; empty synthetic auth, no network requests."""
import json
import hashlib
import os
from pathlib import Path
import select
import signal
import socket
import struct
import subprocess
import tempfile
import time
import unittest
from receipt_io import list_receipt_names


@unittest.skipUnless(os.environ.get("HRNS_NATIVE_OAUTH_BINARY"), "native OAuth binary required")
class NativeBrokerTests(unittest.TestCase):
    def start(self, base, model="fixture", ready=True, recover=False, output_tokens=None,
              max_tokens=None, budget_directory=None, input_token_bound=None, reasoning_summary=None, anthropic_thinking=None):
        auth = base / "auth"
        auth.mkdir(mode=0o700, exist_ok=True)
        command = [
            os.environ["HRNS_NATIVE_OAUTH_BINARY"], "serve", "--auth-dir", str(auth),
            "--run-dir", str(base / "run"), "--model", model, "--max-requests", "1"
        ]
        if budget_directory is not None:
            command.extend(["--budget-dir", str(budget_directory)])
        if recover:
            command.append("--recover-stale-socket")
        if output_tokens is not None:
            command.extend(["--max-output-tokens", str(output_tokens)])
        if max_tokens is not None:
            command.extend(["--max-tokens", str(max_tokens)])
        if input_token_bound is not None:
            command.extend(["--input-token-bound", str(input_token_bound)])
        if reasoning_summary is not None:
            command.extend(["--reasoning-summary", reasoning_summary])
        if anthropic_thinking is not None:
            command.extend(["--anthropic-thinking", anthropic_thinking])
        process = subprocess.Popen(command, env={"PATH": os.defpath}, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.stop, process)
        if ready:
            self.assertTrue(select.select([process.stdout], [], [], 5)[0], "broker did not start")
            self.assertEqual(process.stdout.readline(), b"Native inference broker ready\n")
        return process

    def stop(self, process):
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
                self.fail("native broker did not stop")
        process.stdout.close()
        process.stderr.close()

    def exchange(self, base, body=None, raw=None, size=None):
        if raw is None:
            raw = json.dumps(body).encode()
        with socket.socket(socket.AF_UNIX) as stream:
            stream.settimeout(3)
            stream.connect(str(base / "run/inference.sock"))
            stream.sendall(struct.pack(">I", len(raw) if size is None else size) + raw)
            def exact(count):
                result = b""
                while len(result) < count:
                    part = stream.recv(count - len(result))
                    self.assertTrue(part, "truncated broker frame")
                    result += part
                return result
            count, = struct.unpack(">I", exact(4))
            self.assertLessEqual(count, 1024 * 1024)
            return json.loads(exact(count))

    def body(self):
        return {"model": "fixture", "input": [{"role": "user", "content": "hello"}],
                "reasoning": {"effort": "low"}, "store": False, "stream": True,
                "include": ["reasoning.encrypted_content"], "max_output_tokens": 2048}

    def test_ledger_identity_is_durable_and_replacement_is_not_same_ledger(self):
        with tempfile.TemporaryDirectory(prefix='hn-ledger-',dir='/tmp') as temporary:
            base=Path(temporary);records=[]
            for stage in ['initial','restart','replacement']:
                process=self.start(base)
                status=self.exchange(base,body={'hrns_control':'budget_status'})
                self.assertRegex(status['ledger_id'],r'^[0-9a-f]{64}$')
                self.assertEqual(status['in_flight_requests'],0)
                self.assertEqual(status['observed_settlement_state'],'settled')
                self.assertEqual(status['requests_remaining'],1)
                self.assertEqual(json.loads((base/'run/budget.json').read_text())['requests'],0)
                self.assertEqual(list((base/'auth').iterdir()),[])
                records.append(dict(stage=stage,status=status,pid=process.pid))
                self.stop(process)
                if stage=='restart':(base/'run').rename(base/'retained-ledger')
            self.assertEqual(records[0]['status']['ledger_id'],records[1]['status']['ledger_id'])
            self.assertNotEqual(records[1]['status']['ledger_id'],records[2]['status']['ledger_id'])
            relocated=base/'relocated-socket';relocated.mkdir(mode=0o700)
            process=self.start(relocated,budget_directory=base/'retained-ledger')
            status=self.exchange(relocated,body={'hrns_control':'budget_status'})
            self.assertEqual(status['ledger_id'],records[0]['status']['ledger_id'])
            self.assertEqual(status['requests_remaining'],1)
            records.append(dict(stage='relocated_socket_original_ledger',status=status,pid=process.pid))
            self.stop(process)
            if os.environ.get('HRNS_LEDGER_OBSERVATION_EVIDENCE'):
                out=Path(os.environ['HRNS_LEDGER_OBSERVATION_EVIDENCE']);out.mkdir(parents=True,exist_ok=False)
                (out/'observations.json').write_text(json.dumps(records,indent=2)+'\n')
                for name in ['ledger-identity.json','budget.json']:
                    (out/name).write_bytes((base/'run'/name).read_bytes())

    def test_native_scopes_fence_and_keep_failed_admission_exposure_after_restart(self):
        with tempfile.TemporaryDirectory(prefix='hn-scopes-',dir='/tmp') as temporary:
            base=Path(temporary);records=[]
            process=self.start(base,model='claude-fixture',input_token_bound=64,output_tokens=32,max_tokens=192)
            def query(body):
                response=self.exchange(base,body=body);records.append(dict(request=body,response=response));return response
            def opened():
                return query(dict(hrns_control='scope_open',max_requests=1,max_tokens=96,deadline=int(time.time())+60))
            def operation(scope,command):
                return query(dict(hrns_control=command,ledger_id=scope['ledger_id'],scope_id=scope['scope']['scope_id']))
            initial=query({'hrns_control':'budget_status'});empty=opened()
            closed=operation(empty,'scope_close');self.assertTrue(closed['usage_complete']);self.assertEqual(closed['scope']['requests'],0)
            body=self.body();body.update(model='claude-fixture',max_output_tokens=32)
            def wrapped(scope):return dict(hrns_scope=dict(ledger_id=scope['ledger_id'],scope_id=scope['scope']['scope_id']),request=body)
            self.assertEqual(query(wrapped(empty))['error']['kind'],'policy')
            wrong=wrapped(empty);wrong['hrns_scope']['ledger_id']='0'*64
            self.assertEqual(query(wrong)['error']['kind'],'policy')
            self.assertEqual(list((base/'auth').iterdir()),[])
            self.assertEqual(query({'hrns_control':'budget_status'})['requests_remaining'],1)
            keyfile=base/'auth/anthropic.json';keyfile.write_text('{"api_key":""}');keyfile.chmod(0o600)
            active=opened();self.assertEqual(query(wrapped(active))['error']['kind'],'auth')
            unknown=operation(active,'scope_close');self.assertFalse(unknown['usage_complete']);self.assertEqual(unknown['scope']['state'],'unknown')
            self.assertEqual(unknown['scope']['requests'],1);self.assertEqual(unknown['scope']['tokens'],96)
            self.assertTrue(unknown['global_halted'])
            reservation=json.loads((base/'run/scope-reservation-1.json').read_text());self.assertEqual(reservation['scope_id'],active['scope']['scope_id'])
            self.stop(process)
            process=self.start(base,model='claude-fixture',input_token_bound=64,output_tokens=32,max_tokens=192)
            restored=operation(active,'scope_status');self.assertFalse(restored['usage_complete']);self.assertEqual(restored['scope']['tokens'],96)
            self.assertEqual(query({'hrns_control':'budget_status'})['ledger_id'],initial['ledger_id'])
            self.assertEqual(opened()['error']['kind'],'policy')
            self.stop(process)
            if os.environ.get('HRNS_NATIVE_SCOPES_EVIDENCE'):
                out=Path(os.environ['HRNS_NATIVE_SCOPES_EVIDENCE']);out.mkdir(parents=True,exist_ok=False)
                (out/'queries.json').write_text(json.dumps(records,indent=2)+'\n')
                for name in ['budget.json','ledger-identity.json','inference-scopes.json','scope-reservation-1.json']:
                    (out/name).write_bytes((base/'run'/name).read_bytes())

    def test_explicit_thinking_is_parent_owned_and_binds_actual_unix_history(self):
        def digest(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        for mode in ['adaptive','disabled']:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='hn-think-',dir='/tmp') as temporary:
                base=Path(temporary)
                process=self.start(base,model='claude-fixture',anthropic_thinking=mode)
                body=self.body() | {'model':'claude-fixture'}
                body['_hrns_anthropic_thinking']=mode
                self.assertEqual(self.exchange(base,body=body)['error']['kind'],'policy')
                self.assertEqual(list((base/'auth').iterdir()),[])
                del body['_hrns_anthropic_thinking']
                # An adaptive-bound block is accepted only by the adaptive parent.
                prefix=digest(dict(native_prefix_v=1,system=None,tools=None))
                prefix=digest(dict(prefix=prefix,thinking=dict(type='adaptive')))
                prefix=digest(dict(prefix=prefix,role='user',block=dict(type='text',text='hello')))
                body['input'].append(dict(type='reasoning',summary=[],_hrns_anthropic_block=dict(
                    version=1,model='claude-fixture',prefix_sha256=prefix,
                    block=dict(type='thinking',thinking='',signature='SYNTHETIC_SIGNATURE'))))
                response=self.exchange(base,body=body)
                self.assertEqual(response['error']['kind'],'auth' if mode=='adaptive' else 'policy')
                if mode=='disabled':self.assertEqual(list((base/'auth').iterdir()),[])
                body['input'].pop()
                self.assertEqual(self.exchange(base,body=body)['error']['kind'],'auth')
                self.assertFalse((base/'run/budget.json').exists())
                self.assertEqual(list_receipt_names(base/'run','request'),[])
                self.stop(process)
                self.assertFalse((base/'run/inference.sock').exists())

    def test_registered_bound_missing_direct_auth_never_falls_back_or_reserves(self):
        with tempfile.TemporaryDirectory(prefix="hrns-registered-bound-",dir="/tmp") as temporary:
            base=Path(temporary)
            process=self.start(base,model="claude-fixture",max_tokens=200,output_tokens=32,input_token_bound=64)
            body=self.body() | {"model":"claude-fixture","max_output_tokens":32}
            response=self.exchange(base,body=body)
            self.assertEqual(response['error']['kind'],'auth')
            self.assertFalse(response['error']['retryable'])
            self.assertFalse((base/'run/budget.json').exists())
            self.assertEqual(list_receipt_names(base/'run','request'),[])
            self.assertEqual(list((base/'auth').iterdir()),[base/'auth/lock'])
            self.stop(process)
            self.assertFalse((base/'run/inference.sock').exists())

    def test_anthropic_summary_is_not_silently_ignored_or_charged_as_transport_failure(self):
        with tempfile.TemporaryDirectory(prefix="hrns-anthropic-effort-",dir="/tmp") as temporary:
            base=Path(temporary)
            process=self.start(base,model="claude-fixture",reasoning_summary="auto")
            body=self.body() | {"model":"claude-fixture","reasoning":{"effort":"low","summary":"auto"}}
            response=self.exchange(base,body=body)
            self.assertEqual(response['error']['kind'],'policy')
            self.assertFalse(response['error']['retryable'])
            self.assertFalse((base/'run/budget.json').exists())
            self.assertEqual(list_receipt_names(base/'run','request'),[])
            self.assertEqual(list((base/'auth').iterdir()),[])
            self.stop(process)

    def test_native_history_prefix_guard_and_no_fallback_on_actual_unix_route(self):
        def digest(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        with tempfile.TemporaryDirectory(prefix="hrns-native-history-",dir="/tmp") as temporary:
            base=Path(temporary)
            process=self.start(base,model="claude-fixture",max_tokens=200,output_tokens=32)
            prefix=digest(dict(native_prefix_v=1,system=None,tools=None))
            prefix=digest(dict(prefix=prefix,role="user",block=dict(type="text",text="hello")))
            meta=dict(version=1,model="claude-fixture",prefix_sha256='0'*64,
                      block=dict(type="thinking",thinking="",signature="SYNTHETIC_SIGNATURE"))
            body=self.body() | {"model":"claude-fixture","max_output_tokens":32}
            body['input'].append(dict(type="reasoning",summary=[],_hrns_anthropic_block=meta))
            self.assertEqual(self.exchange(base,body=body)['error']['kind'],'policy')
            self.assertEqual(list((base/'auth').iterdir()),[])
            meta['prefix_sha256']=prefix
            response=self.exchange(base,body=body)
            self.assertEqual(response['error']['kind'],'auth')
            self.assertFalse(response['error']['retryable'])
            self.assertFalse((base/'run/budget.json').exists())
            self.assertEqual(list_receipt_names(base/'run','request'),[])
            self.stop(process)

    def test_invalid_frames_and_policy_do_not_reserve_or_load_credentials(self):
        with tempfile.TemporaryDirectory(prefix="hrns-wire-") as temporary:
            base = Path(temporary)
            process = self.start(base)
            missing_limit = self.body()
            del missing_limit["max_output_tokens"]
            for args in ({"body": missing_limit},
                         {"body": self.body() | {"max_output_tokens": 32769}},
                         {"body": self.body() | {"model": "other"}},
                         {"raw": b'{"model":"fixture","model":"other"}'},
                         {"raw": b"", "size": 1024 * 1024 + 1}):
                self.assertIn("error", self.exchange(base, **args))
            self.assertFalse((base / "run/budget.json").exists())
            self.assertFalse((base / "auth/account.json").exists())
            self.stop(process)
            self.assertFalse((base / "run/inference.sock").exists())

    def test_two_transports_cannot_own_one_durable_budget(self):
        with tempfile.TemporaryDirectory(prefix="hrns-budget-owner-",dir="/tmp") as temporary:
            root=Path(temporary)
            first=root/'first';first.mkdir()
            second=root/'second';second.mkdir()
            budget=root/'durable'
            owner=self.start(first,budget_directory=budget)
            contender=self.start(second,budget_directory=budget,ready=False)
            # Store::open waits up to 30 seconds for an owned lock.
            self.assertNotEqual(contender.wait(timeout=40),0)
            self.assertFalse((second/'run/inference.sock').exists())
            self.assertEqual(self.exchange(first,body=self.body())['error']['kind'],'auth')
            self.stop(owner)
            successor=self.start(second,budget_directory=budget)
            self.assertEqual(self.exchange(second,body=self.body())['error']['kind'],'budget')
            self.stop(successor)

    def test_new_transport_reuses_durable_budget(self):
        with tempfile.TemporaryDirectory(prefix="hrns-durable-budget-", dir="/tmp") as temporary:
            root = Path(temporary)
            first = root / "first"; first.mkdir()
            second = root / "second"; second.mkdir()
            budget = root / "durable"
            process = self.start(first, budget_directory=budget)
            self.assertEqual(self.exchange(first, body=self.body())["error"]["kind"], "auth")
            self.stop(process)
            saved = (budget / "budget.json").read_bytes()
            process = self.start(second, budget_directory=budget)
            self.assertEqual(self.exchange(second, body=self.body())["error"]["kind"], "budget")
            self.assertEqual((budget / "budget.json").read_bytes(), saved)
            self.assertFalse((second / "run/budget.json").exists())
            self.stop(process)

    def test_auth_failure_reserves_and_restart_preserves_budget_and_policy(self):
        with tempfile.TemporaryDirectory(prefix="hrns-wire-") as temporary:
            base = Path(temporary)
            process = self.start(base)
            self.assertEqual(self.exchange(base, body=self.body())["error"]["kind"], "auth")
            budget = json.loads((base / "run/budget.json").read_text())
            self.assertEqual(budget["requests"], 1)
            self.assertTrue(budget["estimated"])
            unknown=self.exchange(base,body={"hrns_control":"budget_status"})
            self.assertEqual(unknown["in_flight_requests"],0)
            self.assertEqual(unknown["observed_settlement_state"],"unknown")
            self.stop(process)
            process = self.start(base)
            self.assertEqual(self.exchange(base, body=self.body())["error"]["kind"], "budget")
            restored=self.exchange(base,body={"hrns_control":"budget_status"})
            self.assertEqual(restored["ledger_id"],unknown["ledger_id"])
            self.assertEqual(restored["observed_settlement_state"],"unknown")
            self.stop(process)
            process = self.start(base, model="changed", ready=False)
            self.assertNotEqual(process.wait(timeout=5), 0)
            self.assertFalse((base / "run/inference.sock").exists())
            self.assertFalse((base / "auth/account.json").exists())

    def test_parent_output_ceiling_rejects_before_budget(self):
        with tempfile.TemporaryDirectory(prefix="hrns-wire-output-") as temporary:
            base = Path(temporary)
            process = self.start(base, output_tokens=1024)
            self.assertEqual(self.exchange(base, body=self.body())["error"]["kind"], "policy")
            self.assertFalse((base / "run/budget.json").exists())
            request = self.body() | {"max_output_tokens": 1024}
            self.assertEqual(self.exchange(base, body=request)["error"]["kind"], "auth")
            budget = json.loads((base / "run/budget.json").read_text())
            self.assertEqual(budget["policy"]["max_output_tokens"], 1024)
            self.stop(process)

    def test_input_reservation_refuses_before_credentials_and_spending(self):
        with tempfile.TemporaryDirectory(prefix="hrns-wire-input-") as temporary:
            base = Path(temporary)
            process = self.start(base, max_tokens=32)
            result = self.exchange(base, body=self.body())
            self.assertEqual(result["error"]["kind"], "budget")
            self.assertFalse((base / "run/budget.json").exists())
            self.assertEqual(list_receipt_names(base/'run','request'),[])
            self.assertFalse((base / "auth/account.json").exists())
            self.stop(process)

    def test_killed_broker_requires_explicit_recovery_and_keeps_budget(self):
        with tempfile.TemporaryDirectory(prefix="hrns-wire-") as temporary:
            base = Path(temporary)
            process = self.start(base)
            self.assertEqual(self.exchange(base, body=self.body())["error"]["kind"], "auth")
            process.kill()
            process.wait(timeout=3)
            path = base / "run/inference.sock"
            self.assertTrue(path.is_socket())
            refused = self.start(base, ready=False)
            self.assertNotEqual(refused.wait(timeout=5), 0)
            self.assertTrue(path.is_socket())
            recovered = self.start(base, recover=True)
            self.assertEqual(self.exchange(base, body=self.body())["error"]["kind"], "budget")
            self.stop(recovered)
            self.assertFalse(path.exists())

    def test_recovery_preserves_live_socket_regular_file_and_symlink(self):
        with tempfile.TemporaryDirectory(prefix="hrns-wire-") as temporary:
            base = Path(temporary)
            run = base / "run"
            run.mkdir(mode=0o700)
            path = run / "inference.sock"
            with socket.socket(socket.AF_UNIX) as listener:
                listener.bind(str(path))
                path.chmod(0o600)
                listener.listen(1)
                before = path.lstat().st_ino
                process = self.start(base, ready=False, recover=True)
                self.assertNotEqual(process.wait(timeout=5), 0)
                self.assertEqual(path.lstat().st_ino, before)
            path.unlink()
            target = base / "sentinel"
            target.write_text("keep")
            for symlink in (False, True):
                if symlink:
                    path.symlink_to(target)
                else:
                    path.write_text("keep")
                before = path.lstat().st_ino
                process = self.start(base, ready=False, recover=True)
                self.assertNotEqual(process.wait(timeout=5), 0)
                self.assertEqual(path.lstat().st_ino, before)
                self.assertEqual(target.read_text(), "keep")
                path.unlink()

    def test_second_broker_cannot_replace_socket_and_partial_client_cancels(self):
        with tempfile.TemporaryDirectory(prefix="hrns-wire-") as temporary:
            base = Path(temporary)
            process = self.start(base)
            path = base / "run/inference.sock"
            before = path.lstat().st_ino
            second = self.start(base, ready=False, recover=True)
            # Observe the production 30-second lock deadline, not the unit-test deadline.
            self.assertNotEqual(second.wait(timeout=40), 0)
            self.assertEqual(path.lstat().st_ino, before)
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(str(path))
                client.sendall(b"\x00")
                self.stop(process)
            self.assertFalse(path.exists())
            self.assertFalse((base / "run/budget.json").exists())


if __name__ == "__main__":
    unittest.main()
