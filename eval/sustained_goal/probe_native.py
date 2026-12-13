"""One preregistered native-broker route probe. No task score and no retries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def validate(plan_path, plan):
    if (plan['kind'] != 'sustained_native_route_probe_v1' or plan['attempts'] != 1
            or plan['max_requests'] != 1 or plan['max_tokens'] != 4096
            or plan['max_output_tokens'] != 512 or plan['wall_seconds'] != 40):
        raise ValueError('fixed one-probe bounds changed')
    if digest(ROOT/plan['binary']) != plan['binary_sha256']:
        raise ValueError('binary changed')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT/name) != expected:
            raise ValueError('frozen source changed: '+name)
    request = plan['request']
    if (request['model'] != plan['model'] or request['reasoning'] != {'effort':'low'}
            or request['max_output_tokens'] != 512 or len(json.dumps(request).encode()) > 1024
            or request.get('tools')):
        raise ValueError('probe request differs from fixed envelope')
    relative = plan_path.resolve().relative_to(ROOT)
    upstream = subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)
    if upstream != plan_path.read_bytes():
        raise ValueError('plan must match pushed upstream bytes')


def run(plan_path, check_only=False):
    plan = json.loads(plan_path.read_text()); validate(plan_path,plan)
    if check_only:
        return dict(status='registered_envelope_validated',model_requests=0)
    output = ROOT/plan['output']; output.mkdir()
    (output/'request.json').write_text(json.dumps(plan['request'],indent=2)+'\n')
    started = time.monotonic(); deadline = started+plan['wall_seconds']
    report = dict(kind=plan['kind'],status='inconclusive',attempts=1,passed=False,plan_sha256=digest(plan_path))
    with tempfile.TemporaryDirectory(prefix='hrns-route-probe-',dir='/tmp') as temporary:
        scratch = Path(temporary); process = None
        try:
            argv = [str(ROOT/plan['binary']),'control','serve','--run-dir',str(scratch/'broker'),
                    '--model',plan['model'],'--effort','low','--max-requests','1','--max-tokens','4096',
                    '--max-output-tokens','512','--timeout','30']
            (output/'invocation.json').write_text(json.dumps(dict(argv=argv),indent=2)+'\n')
            with (output/'stdout').open('wb') as stdout, (output/'stderr').open('wb') as stderr:
                process = subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                    env=dict(PATH=os.defpath,HOME=str(Path.home())),start_new_session=True)
                endpoint = scratch/'broker/inference.sock'
                while not endpoint.exists():
                    if process.poll() is not None or time.monotonic() > min(deadline,started+5):
                        raise RuntimeError('native broker not ready')
                    time.sleep(.02)
                with socket.socket(socket.AF_UNIX) as stream:
                    def exact(count):
                        data = bytearray()
                        while len(data) < count:
                            remaining = deadline-time.monotonic()
                            if remaining <= 0:
                                raise TimeoutError('registered wall exhausted')
                            stream.settimeout(remaining)
                            part = stream.recv(count-len(data))
                            if not part:
                                raise RuntimeError('native response interrupted; not retried')
                            data.extend(part)
                        return bytes(data)
                    stream.settimeout(max(.01,deadline-time.monotonic()))
                    stream.connect(str(endpoint))
                    data = json.dumps(plan['request'],separators=(',',':')).encode()
                    stream.sendall(struct.pack('>I',len(data))+data)  # Exactly one submission.
                    size = struct.unpack('>I',exact(4))[0]
                    if size > 1024*1024:
                        raise ValueError('native response size bound')
                    response = json.loads(exact(size))
                (output/'response.json').write_text(json.dumps(response,indent=2)+'\n')
                report['status'] = 'returned'
                usage = response.get('usage') or {}
                report['checks'] = dict(completed=response.get('status') == 'completed' and isinstance(response.get('output'),list),
                    requested_model=response.get('model') == plan['model'],
                    measured_usage=all(type(usage.get(key)) is int and usage[key] >= 0 for key in ['input_tokens','output_tokens']),
                    output_bound=type(usage.get('output_tokens')) is int and 0 <= usage['output_tokens'] <= 512)
                report['passed'] = all(report['checks'].values())
                report['error_kind'] = (response.get('error') or {}).get('kind')
        except Exception as error:
            report['error_type'] = type(error).__name__
        finally:
            if process is not None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=5)
                    report['cleanup_forced'] = True
                report['native_exit'] = process.returncode
            if (scratch/'broker').exists():
                shutil.copytree(scratch/'broker',output/'broker',ignore=shutil.ignore_patterns('*.sock','lock'))
            report['elapsed_s'] = time.monotonic()-started
            report['scope'] = 'Route/auth/model/usage probe only; no task or endurance score.'
            (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan',required=True,type=Path)
    parser.add_argument('--check-only',action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.plan,args.check_only),indent=2))
