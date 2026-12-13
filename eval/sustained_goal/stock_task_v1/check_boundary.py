"""Paired real isolated-grader authority/file-I/O controls, no model."""
import argparse,json,socket,tempfile
from pathlib import Path
if __package__:
 from .isolated import IsolatedStock,SubjectInvalid
 from .qualify_isolated import IMAGE
else:
 from isolated import IsolatedStock,SubjectInvalid
 from qualify_isolated import IMAGE

def run(out):
 out.mkdir(mode=0o700)
 with tempfile.TemporaryDirectory(prefix='hrns-stock-boundary-',dir='/tmp') as temporary,socket.socket() as listener:
  root=Path(temporary);subject=root/'subject';(subject/'src').mkdir(parents=True);outside=root/'not-mounted.txt';outside.write_text('SYNTHETIC_NOT_MOUNTED')
  listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(.2);port=listener.getsockname()[1]
  source=r'''use std::{fs,net::{TcpStream,SocketAddr},time::Duration};
fn main(){
 if std::env::args().nth(1).as_deref()==Some("exit125"){std::process::exit(125)}
 assert!(fs::read(OUTSIDE).is_err());
 assert!(TcpStream::connect_timeout(&"127.0.0.1:PORT".parse::<SocketAddr>().unwrap(),Duration::from_millis(200)).is_err());
 assert!(fs::metadata("/var/run/docker.sock").is_err());
 assert!(fs::write(".hrns/forbidden",b"denied").is_err());
 fs::write("probe.txt",b"allowed write").unwrap();
 std::os::unix::fs::symlink("/etc/passwd","escape").unwrap();
 std::os::unix::fs::symlink("/tmp","escape-dir").unwrap();
 fs::write("shared",b"shared bytes").unwrap();fs::hard_link("shared","hardlink").unwrap();
 fs::write("json.py",b"open(\"poison-ran\",\"w\").write(\"bad\")\nraise RuntimeError(\"unexpected project import\")\n").unwrap();
 fs::write("sitecustomize.py",b"open(\"poison-ran\",\"w\").write(\"bad\")\n").unwrap();
 println!("OK");
}'''.replace('OUTSIDE',json.dumps(str(outside))).replace('PORT',str(port))
  (subject/'src/main.rs').write_text(source);(out/'subject.rs').write_text(source)
  backend=IsolatedStock(subject,out/'backend',IMAGE,'/usr/local/bin/docker')
  try:
   result=backend.run(['probe']);assert result['exit_code']==0 and result['stdout']==b'OK\n'
   assert backend.read('probe.txt')==b'allowed write'
   assert backend.read('poison-ran') is None
   exit125=backend.run(['exit125']);assert exit125['exit_code']==125 and exit125['stdout']==b''
   refused=[]
   for name in ['escape','hardlink']:
    try:backend.read(name)
    except SubjectInvalid:refused.append(name)
    else:raise AssertionError('unsafe file read accepted')
   try:backend.write('escape-dir/outside',b'forbidden')
   except SubjectInvalid:refused.append('symlink-parent-write')
   else:raise AssertionError('unsafe parent write accepted')
   try:connection,_=listener.accept();connection.close();reached=True
   except TimeoutError:reached=False
   assert not reached and outside.read_text()=='SYNTHETIC_NOT_MOUNTED'
  finally:backend.close()
 (out/'result.json').write_text(json.dumps(dict(project_python_import_refused=True,allowed_write_and_read=True,nonzero125_preserved=True,parent_canary_unreadable=True,parent_listener_unreached=True,docker_socket_absent=True,private_state_write_denied=True,unsafe_helper_paths_refused=refused,model_requests=0),indent=2)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.out.resolve())
