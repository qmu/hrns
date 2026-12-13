"""Registered real process kill -> controller native resume; synthetic provider."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import signal
import tempfile
import threading
import time
import unittest

from adapters import Adapter
from controller import Controller
from gateway import Gateway
from test_interrupted_agent import recovery_reply


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1', 'explicit installed-CLI fault qualification only')
class RegisteredNativeResume(unittest.TestCase):
    def test_controller_resumes_one_registered_kill_with_same_wallet_and_no_prompt_replay(self):
        with tempfile.TemporaryDirectory(prefix='hrns-registered-resume-') as directory:
            root = Path(directory); workspace = root/'workspace'; workspace.mkdir()
            requests = []
            def upstream(path, body):
                requests.append(dict(path=path, body=body))
                return recovery_reply(path, body, len(requests))
            prices = dict(input=1000000, cache_write=2000000, cached=100000, output=4000000)
            cap = dict(tokens=1000000, micro_usd=10000000, requests=3)
            gateway = Gateway(root/'gateway', root/'wallet.sqlite', prices, cap, cap, 'native-resume',
                              'gpt-6-luna', 32768, 2048, upstream)
            thread = threading.Thread(target=gateway.serve_forever, daemon=True); thread.start()
            tool_pid = None
            try:
                adapter = Adapter('hrns', Path(__file__).resolve().parents[2]/'target/release/hrns', workspace,
                                  root/'adapter', 'http://127.0.0.1:'+str(gateway.server_port)+'/v1', 'gpt-6-luna')
                events = [dict(id='initial', at_s=0, prompt='ORIGINAL_REGISTERED_GOAL', stage=0)]
                faults = [dict(id='kill0', event_id='initial', exit_code=-9, max_resumes=1)]
                def guard():
                    wallet = gateway.wallet()
                    try:
                        return not wallet.unresolved('native-resume') and wallet.db.execute('SELECT reason FROM halted').fetchone() is None
                    finally:
                        wallet.close()
                def grader(checkpoint, stage, output):
                    # This is a recovery transport fixture, not a business solution.
                    output.mkdir()
                    result = dict(grade_pass=False, scope='no business implementation supplied')
                    (output/'result.json').write_text(json.dumps(result))
                    return result
                def drive(now):
                    controller = Controller(root/'controller', adapter, events, 1000, 60, 2, grader,
                        faults=faults, resume_guard=guard, resume_guard_id='same-wallet-unresolved-and-halt-check-v1')
                    try:
                        return controller.step(now, 20)
                    finally:
                        controller.close()
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(drive, 1000)
                    deadline = time.monotonic()+10
                    while not (workspace/'effects.log').exists():
                        if future.done() or time.monotonic() >= deadline:
                            self.fail('fault barrier not reached: '+str(future.result(timeout=20)))
                        time.sleep(.02)
                    tool_pid = int((workspace/'interrupted-command.pid').read_text())
                    process = json.loads((root/'adapter/turn-0/process.json').read_text())
                    os.killpg(process['process_group'], 0)
                    os.killpg(process['process_group'], signal.SIGKILL)
                    try:
                        os.kill(tool_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    tool_pid = None
                    receipt = dict(fault_id='kill0', event_id='initial', invocation=0, exit_code=-9,
                                   process_group=process['process_group'], signal_sent=True)
                    pending = root/'controller/fault.pending'; pending.write_text(json.dumps(receipt))
                    pending.rename(root/'controller/fault-kill0.json')
                    result = future.result(timeout=25)
                if result['status'] == 'awaiting_fault_receipt':
                    result = drive(1001)
                self.assertEqual(result['status'], 'event_scored', result)
                self.assertFalse(result['grade_pass'])
                self.assertEqual(drive(1002)['status'], 'all_events_scored')
                self.assertEqual(len(requests), 3)
                self.assertEqual((workspace/'effects.log').read_text(), 'effect\n')
                self.assertIsNone(json.loads((root/'adapter/turn-1/input.json').read_text())['prompt'])
                messages = requests[1]['body']['messages']
                self.assertEqual(sum(m.get('role') == 'user' and m.get('content') == 'ORIGINAL_REGISTERED_GOAL' for m in messages), 1)
                self.assertTrue(any(m.get('role') == 'tool' and 'execution status unknown' in m.get('content','') for m in messages))
                wallet = gateway.wallet()
                try:
                    exposure = wallet.totals()
                    self.assertEqual(exposure, dict(tokens=75, micro_usd=120, requests=3))
                finally:
                    wallet.close()
                output = os.environ.get('HRNS_REGISTERED_RESUME_RECORDS')
                if output:
                    destination = Path(output); destination.mkdir()
                    for name in ['controller','adapter','gateway','workspace']:
                        shutil.copytree(root/name, destination/name)
                    shutil.copyfile(root/'wallet.sqlite', destination/'wallet.sqlite')
                    (destination/'summary.json').write_text(json.dumps(dict(result=result, exposure=exposure,
                        requests=requests, effect_count=1, real_model_calls=0), indent=2)+'\n')
            finally:
                if tool_pid is not None:
                    try:
                        os.kill(tool_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                gateway.shutdown(); gateway.server_close(); thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
