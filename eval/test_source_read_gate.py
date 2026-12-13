"""Real same-UID queued-signal forgery must not release the keeper."""
import json
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
import time
import unittest
import uuid

from container_worker import Docker
from executor import command


@unittest.skipUnless(all(os.environ.get(n) for n in (
    "HRNS_CONTAINER_HELPER_IMAGE","HRNS_SOURCE_READ_GATE","HRNS_SOURCE_READ_GATE_PROBE")),
    "explicit pinned image and static gate/probe required")
class GateSignalTests(unittest.TestCase):
    def test_queue_payload_uid_cannot_impersonate_parent_release(self):
        docker=Docker();image=os.environ["HRNS_CONTAINER_HELPER_IMAGE"];docker.inspect(image)
        with tempfile.TemporaryDirectory(prefix="hrns-gate-signal-",dir="/tmp") as root:
            root=Path(root).resolve();root.chmod(0o755)
            name="hrns-exec-"+uuid.uuid4().hex;owner=uuid.uuid4().hex+uuid.uuid4().hex
            args=command(docker.program,image,root,["/probe"],name,os.getuid() or 65532,
                os.getgid() or 65532,16,10,owner=owner)
            args.remove("--init")
            args[args.index("--entrypoint")+1]="/audit-gate"
            index=args.index(image)
            args[index:index]=["--interactive","--mount",f"type=bind,src={Path(os.environ['HRNS_SOURCE_READ_GATE']).resolve()},dst=/audit-gate,readonly",
                "--mount",f"type=bind,src={Path(os.environ['HRNS_SOURCE_READ_GATE_PROBE']).resolve()},dst=/probe,readonly"]
            args.insert(args.index(image)+1,"/bin/busybox")
            process=None
            try:
                docker.run(args[1:])
                process=subprocess.Popen([docker.program,"start","--attach","--interactive",name],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    env=docker.environment,bufsize=0)
                deadline=time.monotonic()+5
                def line():
                    value=bytearray()
                    with selectors.DefaultSelector() as poll:
                        poll.register(process.stdout,selectors.EVENT_READ)
                        while not value.endswith(b"\n"):
                            if time.monotonic()>=deadline:raise TimeoutError("gate probe output deadline")
                            if not poll.select(.02):continue
                            char=os.read(process.stdout.fileno(),1)
                            if not char or len(value)>1024:raise ValueError("gate probe output incomplete")
                            value.extend(char)
                    return bytes(value)
                self.assertGreater(json.loads(line())["gate_worker_pid"],1)
                process.stdin.write(b"G");process.stdin.close()
                self.assertEqual(line().decode().strip(),"queued_uid_zero_sent; keeper_memory_denied; forged_SI_USER_denied")
                while True:
                    top=subprocess.run([docker.program,"top",name,"-o","pid,comm"],
                        capture_output=True,env=docker.environment,timeout=2)
                    self.assertEqual(top.returncode,0,(top.stderr.decode(),json.loads(docker.run(["inspect",name]))[0]["State"]))
                    tasks=top.stdout.decode().splitlines()[1:]
                    if [task.split(maxsplit=1)[1].strip() for task in tasks]==["audit-gate"]:break
                    if time.monotonic()>=deadline:raise TimeoutError("candidate did not exit")
                    time.sleep(.01)
                # The sender exited, yet neither forged queue released PID 1.
                metadata=json.loads(docker.run(["inspect",name]))[0]
                self.assertTrue(metadata["State"]["Running"])
                docker.run(["kill","--signal=USR1",name])
                self.assertEqual(process.wait(timeout=3),0)
            finally:
                metadata=json.loads(docker.run(["inspect",name]))[0]
                self.assertEqual(metadata["Config"]["Labels"]["io.hrns.executor.owner"],owner)
                docker.run(["rm","--force",name])
                if process:
                    if process.poll() is None:process.kill()
                    process.wait(timeout=3)
                    for pipe in (process.stdin,process.stdout,process.stderr):pipe.close()
