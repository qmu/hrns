"""Bounded scripted qualification of the existing offline Linux coding backend.

Evaluation driver only; no model call and no new product executor.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

from container_worker import Docker, Workspace

ROOT = Path(__file__).resolve().parents[1]


def run(output):
    output.mkdir(mode=0o700)
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    plan = json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    docker = Docker(plan['docker'])
    image = plan['rust_image']
    (output/'image.json').write_text(json.dumps(docker.inspect(image), indent=2)+'\n')
    report = dict(status='inconclusive', external_model_requests=0, results=[], image=image)
    workspace = None
    try:
        private = output/'private'; private.mkdir(mode=0o700)
        source = output/'source'; source.mkdir()
        # Deliberately tiny, parent-authored, offline program. No hostile allocation/fork test.
        (source/'main.rs').write_text('''use std::{fs,net::{TcpStream,SocketAddr},time::Duration};
fn main() {
 assert!(fs::write("/root-write-probe", b"x").is_err());
 assert!(fs::read("/var/run/docker.sock").is_err());
 assert!(fs::write("/workspace/.hrns/probe", b"x").is_err());
 let address: SocketAddr = "1.1.1.1:443".parse().unwrap();
 assert!(TcpStream::connect_timeout(&address, Duration::from_millis(300)).is_err());
 println!("CODING_BACKEND_OK");
}
''')
        workspace = Workspace(docker, plan['helper_image'], private, mib=32, inodes=512)
        workspace.seed(source)
        specs = [('compile', ['rustc','main.rs','-o','proof'], 20, 65536),
                 ('execute', ['./proof'], 5, 65536),
                 ('output_bound', ['/bin/busybox','sh','-c','i=0; while [ "$i" -lt 2048 ]; do printf x; i=$((i+1)); done'],5,128),
                 ('deadline', ['/bin/busybox','sleep','10'],1,128)]
        for label, argv, timeout, limit in specs:
            spec = dict(argv=argv, timeout_secs=timeout, output_limit=limit)
            (output/(label+'-request.json')).write_text(json.dumps(spec,indent=2)+'\n')
            def inspect(metadata):
                (output/(label+'-container.json')).write_text(json.dumps(metadata,indent=2)+'\n')
            result = workspace.tool(spec,image,deadline=time.monotonic()+30,inspect_callback=inspect)
            (output/(label+'-result.json')).write_text(json.dumps(result,indent=2)+'\n')
            metadata=json.loads((output/(label+'-container.json')).read_text())
            host=metadata['HostConfig']
            limits_ok = (host['Memory']==256*1024*1024 and host['MemorySwap']==host['Memory']
                         and host['NanoCpus']==1000000000 and host['PidsLimit']==64
                         and host['NetworkMode']=='none' and host['ReadonlyRootfs'] is True
                         and 'ALL' in host['CapDrop'] and metadata['Config']['User']!='0')
            expected = (result.get('exit_code')==0 and not result['truncated'])
            if label=='execute': expected = expected and result['stdout']=='CODING_BACKEND_OK\n'
            if label=='output_bound':expected = result['stdout']=='x'*128 and result['truncated'] and result.get('exit_code')==0
            if label=='deadline':expected = result.get('exit_code') is None and result['timed_out'] and result['wall_seconds']<8
            accepted=expected and limits_ok and result['cleanup_confirmed']
            report['results'].append(dict(label=label,accepted=accepted,limits_verified=limits_ok))
            if not accepted: break
        report['status']='qualified' if len(report['results'])==4 and all(r['accepted'] for r in report['results']) else 'failed'
        exported=output/'exported';workspace.export(exported)
        report['source_unchanged']=(source/'main.rs').read_bytes()==(exported/'main.rs').read_bytes()
        report['binary_produced']=(exported/'proof').is_file()
        if not report['source_unchanged'] or not report['binary_produced']:report['status']='failed'
    except Exception as error:
        report['error_type']=type(error).__name__
    finally:
        if workspace is not None:
            try:workspace.close();report['workspace_cleanup_confirmed']=True
            except Exception as error:report.update(workspace_cleanup_confirmed=False,cleanup_error_type=type(error).__name__)
        if report.get('workspace_cleanup_confirmed') is not True:report['status']='inconclusive'
        report['scope']='Parent-authored Rust build/run and selected boundary/limit controls. Not candidate integration, general sandbox certification, OOM/pid stress, toolchain breadth or model task quality.'
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();report=run(args.output.resolve());print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['status']=='qualified' else 1)
