"""Installed Pi print-mode no-input probe, synthetic provider only; no credentials.

Does not change Adapter's deliberately unqualified no-input continuation support.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading

from adapters import Adapter
from test_adapters import Provider


def run(output):
    output.mkdir()  # Never overwrite a previous probe.
    server=Provider()
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix='hrns-pi-continue-') as temporary:
            root=Path(temporary);workspace=root/'workspace';workspace.mkdir()
            adapter=Adapter('pi',Path.home()/'.pi/agent/bin/pi',workspace,root/'private',
                'http://127.0.0.1:'+str(server.server_port)+'/v1','gpt-6-luna',responses_profile=True)
            initial=adapter.invoke('QUALIFICATION_ONLY_PERSIST_GOAL',timeout=20)
            before=len(server.requests)
            if initial['status']!='exited' or initial['exit_code']!=0 or before!=1:
                raise RuntimeError('initial synthetic request did not complete exactly once')
            # Drop only the positional empty message and its -- delimiter.
            command=adapter.command('')[:-2]+['--continue']
            result=subprocess.run(command,cwd=workspace,env=adapter.env,stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
            (output/'resume.stdout').write_bytes(result.stdout)
            (output/'resume.stderr').write_bytes(result.stderr)
            (output/'requests.json').write_text(json.dumps(server.requests,ensure_ascii=False,indent=2)+'\n')
            source=Path.home()/'.pi/agent/install/releases/1.3.0/node_modules/@earendil-works/pi-coding-agent/dist/modes/print-mode.js'
            report=dict(real_model_calls=0,initial=initial,requests_before=before,
                requests_after=len(server.requests),no_input_exit_code=result.returncode,
                no_input_argv=command,source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                qualification='no_inference_dispatched' if len(server.requests)==before else 'inspect_before_admission',
                limitations='Print-mode no-input path only; not neutral-message continuation, extension support or real-model autonomy.')
            (output/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
            return report
    finally:
        server.shutdown();server.server_close();thread.join(timeout=2)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    print(json.dumps(run(parser.parse_args().output),indent=2))
