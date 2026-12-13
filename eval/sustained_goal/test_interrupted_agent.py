"""Kill real hrns after a tool side effect, then use its native --continue.

Scripted provider behavior verifies persistence and non-replay only. It does not
measure a real model's decisions, task completion, or multi-day durability.
"""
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
from gateway import Gateway


def recovery_reply(path, body, index):
    if index == 1:
        # Write one observable effect, then stay inside the tool.
        message = dict(role='assistant', content=None, tool_calls=[dict(id='interrupt_exec', type='function',
            function=dict(name='exec', arguments=json.dumps(dict(argv=['/bin/sh', '-c',
                'printf "%s\\n" "$$" > interrupted-command.pid; printf "effect\\n" >> effects.log; exec /bin/sleep 30']))))])
        reason = 'tool_calls'
    elif index == 2:
        message = dict(role='assistant', content=None, tool_calls=[dict(id='inspect_effect', type='function',
            function=dict(name='read', arguments=json.dumps(dict(path='effects.log'))))])
        reason = 'tool_calls'
    else:
        message = dict(role='assistant', content='Inspected the one retained effect.')
        reason = 'stop'
    response = dict(id='fixture-recovery-'+str(index), object='chat.completion', created=int(time.time()),
        model='gpt-6-luna', choices=[dict(index=0, message=message, finish_reason=reason)],
        usage=dict(prompt_tokens=20, completion_tokens=5, total_tokens=25))
    return 200, 'application/json', json.dumps(response).encode()


@unittest.skipUnless(os.environ.get('HRNS_SUSTAINED_NATIVE') == '1', 'explicit installed-CLI fault qualification only')
class InterruptedAgent(unittest.TestCase):
    def test_pending_effect_is_unknown_and_native_resume_inspects_without_automatic_replay(self):
        with tempfile.TemporaryDirectory(prefix='hrns-interrupted-agent-') as directory:
            root = Path(directory); workspace = root/'workspace'; workspace.mkdir()
            requests = []
            def upstream(path, body):
                requests.append(dict(path=path, body=body))
                return recovery_reply(path, body, len(requests))
            prices = dict(input=1000000, cache_write=2000000, cached=100000, output=4000000)
            cap = dict(tokens=1000000, micro_usd=10000000, requests=3)
            gateway = Gateway(root/'gateway', root/'wallet.sqlite', prices, cap, cap, 'interruption',
                              'gpt-6-luna', 32768, 2048, upstream)
            server_thread = threading.Thread(target=gateway.serve_forever, daemon=True); server_thread.start()
            tool_pid = None
            try:
                binary = Path(__file__).resolve().parents[2]/'target/release/hrns'
                endpoint = 'http://127.0.0.1:'+str(gateway.server_port)+'/v1'
                adapter = Adapter('hrns', binary, workspace, root/'adapter', endpoint, 'gpt-6-luna')
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(adapter.invoke, 'PERSIST_THIS_GOAL_AND_ACCOUNT_FOR_EFFECTS', 20)
                    deadline = time.monotonic()+10
                    while not (workspace/'effects.log').exists():
                        if future.done() or time.monotonic() >= deadline:
                            self.fail('fault barrier not reached: '+str(future.result(timeout=20)))
                        time.sleep(.02)
                    tool_pid = int((workspace/'interrupted-command.pid').read_text())
                    process = json.loads((root/'adapter/turn-0/process.json').read_text())
                    os.killpg(process['process_group'], 0)  # authoritative live handle before fault
                    os.killpg(process['process_group'], signal.SIGKILL)
                    interrupted = future.result(timeout=10)
                self.assertEqual(interrupted['exit_code'], -signal.SIGKILL)
                self.assertEqual((workspace/'effects.log').read_text(), 'effect\n')
                # Reconcile only the test-owned sleeping command, if it survived
                # the CLI group. Do not let it finish later or affect other runs.
                try:
                    os.kill(tool_pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                tool_pid = None  # Never signal a released PID again during final cleanup.
                resumed = Adapter('hrns', binary, workspace, root/'adapter', endpoint, 'gpt-6-luna')
                result = resumed.invoke(None, timeout=20)
                self.assertEqual(result['exit_code'], 0, (result, (root/'adapter/turn-1/stderr').read_text()))
                self.assertEqual(len(requests), 3)
                continuation = requests[1]['body']['messages']
                self.assertTrue(any(row.get('role') == 'user' and row.get('content') == 'PERSIST_THIS_GOAL_AND_ACCOUNT_FOR_EFFECTS'
                                    for row in continuation))
                unknown = [row for row in continuation if row.get('role') == 'tool' and row.get('tool_call_id') == 'interrupt_exec']
                self.assertEqual(len(unknown), 1)
                self.assertIn('execution status unknown', unknown[0]['content'])
                observed = [row for row in requests[2]['body']['messages'] if row.get('role') == 'tool'
                            and row.get('tool_call_id') == 'inspect_effect']
                self.assertEqual(len(observed), 1)
                self.assertIn('effect', observed[0]['content'])
                self.assertEqual((workspace/'effects.log').read_text(), 'effect\n')
                wallet = gateway.wallet()
                try:
                    exposure = wallet.totals()
                    self.assertEqual(exposure, dict(tokens=75, micro_usd=120, requests=3))
                finally:
                    wallet.close()
                report = dict(kind='native_agent_interruption_fixture_v1', interrupted=interrupted, resumed=result,
                              exposure=exposure, requests=requests, effect_count=1,
                              scope='scripted provider; native pending-tool uncertainty/non-replay only')
                destination = os.environ.get('HRNS_SUSTAINED_INTERRUPTION_RECORDS')
                if destination:
                    target = Path(destination); target.mkdir()
                    (target/'report.json').write_text(json.dumps(report, indent=2)+'\n')
                    shutil.copytree(root/'adapter', target/'adapter')
                    shutil.copytree(root/'gateway', target/'gateway')
                    shutil.copytree(workspace, target/'workspace')
                    shutil.copyfile(root/'wallet.sqlite', target/'wallet.sqlite')
            finally:
                if tool_pid is not None:
                    try:
                        os.kill(tool_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                gateway.shutdown(); gateway.server_close(); server_thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
