"""Isolated ARM64 child candidate, private bounded tmpfs workspace, external parent.

No candidate binary runs on the host. Only its project volume is shared with
isolated tool containers. The evaluator, credentials and Docker access stay outside.
"""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import selectors
import shutil
import struct
import subprocess
import sys
import tarfile
import traceback
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.package import bounded_read
from executor import command, execute, ExecutorError
from legacy_executor_server import validate_request
from worker_transport import pump, WorkerProtocolError
from vm_workspace import snapshot


class ContainerError(RuntimeError):
    pass


def pinned(image):
    if not isinstance(image, str) or re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None:
        raise ValueError("immutable local image ID required")
    return image


class Docker:
    def __init__(self, program="/usr/local/bin/docker"):
        self.program = str(Path(program).resolve(strict=True))
        self.environment = {"PATH": os.defpath, "HOME": str(Path.home())}

    def run(self, args, *, timeout=15, input_file=None):
        result = subprocess.run([self.program, *args], stdin=input_file or subprocess.DEVNULL, capture_output=True,
                                env=self.environment, timeout=timeout)
        if result.returncode:
            raise ContainerError("Docker operation failed: " + args[0])
        return result.stdout

    def inspect(self, image):
        metadata = json.loads(self.run(["image", "inspect", pinned(image)]))[0]
        if metadata["Os"] != "linux" or metadata["Architecture"] != "arm64":
            raise ContainerError("Linux ARM64 image required")
        return metadata


def build_worker_image(worker, docker, directory):
    payload = bounded_read(Path(worker),4*1024*1024)
    if (len(payload) > 4*1024*1024 or len(payload) < 64 or payload[:6] != b"\x7fELF\x02\x01"
            or payload[18:20] != b"\xb7\0"):
        raise ValueError("bounded Linux ARM64 ELF worker required")
    offset, size, count = struct.unpack_from("<Q", payload, 32)[0], *struct.unpack_from("<HH", payload, 54)
    if size != 56 or not 1 <= count <= 128 or offset + size * count > len(payload):
        raise ValueError("invalid ELF program headers")
    if any(struct.unpack_from("<I", payload, offset+i*size)[0] in (2,3) for i in range(count)):
        raise ValueError("fully static worker required")
    directory = Path(directory)
    directory.mkdir(mode=0o700)
    (directory/"hrns").write_bytes(payload)
    (directory/"hrns").chmod(0o755)
    (directory/"Dockerfile").write_text('FROM scratch\nCOPY hrns /hrns\nUSER 65532:65532\nWORKDIR /workspace\nENTRYPOINT ["/hrns"]\n')
    iid = directory/"image-id"
    docker.run(["build", "--network=none", "--pull=false", "--platform=linux/arm64", "--iidfile", str(iid), str(directory)], timeout=120)
    image = pinned(iid.read_text().strip())
    metadata = docker.inspect(image)
    return dict(image=image, worker_sha256=hashlib.sha256(payload).hexdigest(), image_bytes=metadata["Size"])


def extract_project(archive, destination):
    """Extract only bounded regular data into a fresh host directory; never execute it."""
    destination = Path(destination)
    destination.mkdir(mode=0o700)
    seen, total, files = set(), 0, 0
    with tarfile.open(archive, "r|*") as stream:
        for entry in stream:
            name = PurePosixPath(entry.name)
            if not name.parts and entry.isdir():
                continue
            if (name.is_absolute() or ".." in name.parts or not name.parts
                    or len(name.parts)>32 or len(entry.name.encode("utf8"))>4096
                    or str(name) in seen or len(seen)>=256):
                raise ContainerError("invalid project archive path/inventory")
            seen.add(str(name))
            if name.parts[0] == ".hrns":
                continue
            if not entry.isdir() and not entry.isreg() or entry.sparse is not None:
                raise ContainerError("project archive requires ordinary files/directories")
            target = destination.joinpath(*name.parts)
            if entry.isdir():
                target.mkdir(mode=0o700, parents=True, exist_ok=True)
                continue
            total += entry.size
            files += 1
            if not 0 <= entry.size <= 16*1024*1024 or total>32*1024*1024 or files>128:
                raise ContainerError("project archive exceeds byte/file budget")
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            source = stream.extractfile(entry)
            with target.open("xb") as output:
                shutil.copyfileobj(source, output, 65536)
            if target.stat().st_size != entry.size:
                raise ContainerError("incomplete project export")
            target.chmod(0o600 | entry.mode & 0o111)


class Workspace:
    def __init__(self, docker, helper_image, directory, *, mib=16, inodes=512, lease_memory_mib=16):
        if type(mib) is not int or not 1<=mib<=32 or type(inodes) is not int or not 32<=inodes<=4096:
            raise ValueError("bounded tmpfs workspace required")
        if type(lease_memory_mib) is not int or not 16<=lease_memory_mib<=128:
            raise ValueError("bounded lease memory required")
        self.docker, self.helper_image = docker, pinned(helper_image)
        docker.inspect(helper_image)
        self.directory = Path(directory).resolve(strict=True)
        info=self.directory.stat()
        if info.st_uid!=os.getuid() or info.st_mode&0o077 or any(c in str(self.directory) for c in ",\r\n"):
            raise ValueError("private owned supervisor directory required")
        self.uid, self.gid = os.getuid() or 65532, os.getgid() or 65532
        self.mib, self.inodes = mib, inodes
        self.name = "hrns-workspace-" + uuid.uuid4().hex
        self.owner = secrets.token_hex(32)
        options = f"size={mib}m,nr_inodes={inodes},uid={self.uid},gid={self.gid},mode=0700"
        self.options=options
        docker.run(["volume", "create", "--driver", "local", "--label", "io.hrns.owner="+self.owner,
                    "--opt", "type=tmpfs", "--opt", "device=tmpfs", "--opt", "o="+options, self.name])
        self.containers = set()
        self.closed = False
        self.verify()
        # Local tmpfs volumes are unmounted when no container holds them. A tiny
        # trusted lease keeps task data alive between fresh worker processes.
        self.anchor = "hrns-exec-"+uuid.uuid4().hex
        args = command(docker.program, self.helper_image, self.directory, ["true"], self.anchor,
                       self.uid,self.gid,lease_memory_mib,300,owner=self.owner,
                       workspace_volume=self.name)
        args = args[:args.index(self.helper_image)+1]+["sleep","600"]
        self.containers.add(self.anchor)
        try:
            docker.run(args[1:])
            docker.run(["start",self.anchor])
        except Exception:
            self.close()
            raise

    def verify(self, *, require_lease=True):
        value = json.loads(self.docker.run(["volume", "inspect", self.name]))[0]
        if (value["Driver"] != "local" or value.get("Labels",{}).get("io.hrns.owner") != self.owner
                or value.get("Options",{}) != dict(type="tmpfs",device="tmpfs",o=self.options)):
            raise ContainerError("workspace identity/ownership changed")
        if require_lease and hasattr(self,"anchor"):
            anchor=json.loads(self.docker.run(["inspect",self.anchor]))[0]
            if anchor["State"]["Running"] is not True:
                raise ContainerError("workspace lease expired; do not recreate missing state")

    def create(self, image, argv, *, memory=64, wall=20, readonly=False):
        self.verify()
        name = "hrns-exec-"+uuid.uuid4().hex
        args = command(self.docker.program, pinned(image), self.directory, argv, name, self.uid, self.gid,
                       memory, wall, workspace_read_only=readonly, owner=self.owner,
                       workspace_volume=self.name)
        self.containers.add(name)
        try:self.docker.run(args[1:])
        except Exception:
            self.remove(name)
            raise
        return name

    def remove(self, name):
        try:
            metadata=json.loads(self.docker.run(["inspect",name]))[0]
        except ContainerError:
            present=self.docker.run(["ps","--all","--filter","name=^/"+name+"$","--format","{{.ID}}"])
            if present.strip(): raise
            self.containers.discard(name)
            return
        if metadata.get("Config",{}).get("Labels",{}).get("io.hrns.executor.owner")!=self.owner:
            raise ContainerError("refusing cleanup of an unowned container")
        self.docker.run(["rm", "--force", name])
        self.containers.discard(name)

    def freeze_child(self,paused):
        """Freeze all candidate processes for a protected workspace observation."""
        if type(paused) is not bool:raise ValueError("boolean freeze state required")
        name=getattr(self,"active_child",None)
        if not name or name not in self.containers:raise ContainerError("no owned active child")
        metadata=json.loads(self.docker.run(["inspect",name]))[0]
        if (metadata.get("Config",{}).get("Labels",{}).get("io.hrns.executor.owner")!=self.owner
                or metadata["State"]["Running"] is not True or metadata["State"]["Paused"] is paused):
            raise ContainerError("candidate ownership or freeze state differs")
        self.docker.run(["pause" if paused else "unpause",name])
        state=json.loads(self.docker.run(["inspect",name]))[0]["State"]
        if state["Running"] is not True or state["Paused"] is not paused:
            raise ContainerError("candidate freeze transition unconfirmed")

    def seed(self, source, *, binary=False):
        if type(binary) is not bool:raise ValueError('explicit binary snapshot selection required')
        files=(snapshot(source,binary_digests=True) if binary else snapshot(source))  # No links or evaluator credentials.
        modes={path:(Path(source)/path).stat().st_mode&0o111 for path in files} if binary else {}
        name = self.create(self.helper_image, ["true"])
        try:
            with tempfile.TemporaryFile(dir=self.directory) as archive:
                with tarfile.open(fileobj=archive,mode="w") as stream:
                    directories={"."}
                    for path in files:
                        directories.update(str(parent) for parent in PurePosixPath(path).parents)
                    for path in sorted(directories,key=lambda p:(len(PurePosixPath(p).parts),p)):
                        entry=tarfile.TarInfo(path);entry.type=tarfile.DIRTYPE
                        entry.uid,entry.gid,entry.mode=self.uid,self.gid,0o700
                        stream.addfile(entry)
                    for path,text in files.items():
                        data=bounded_read(Path(source)/path) if binary else text.encode("utf-8")
                        if binary and (len(data)!=text['bytes'] or hashlib.sha256(data).hexdigest()!=text['sha256']):
                            raise ContainerError('exported source changed before grading copy')
                        entry=tarfile.TarInfo(path)
                        entry.uid,entry.gid,entry.mode=self.uid,self.gid,0o600|modes.get(path,0);entry.size=len(data)
                        stream.addfile(entry,io.BytesIO(data))
                archive.seek(0)
                self.docker.run(["cp","-a","-",name+":/workspace"],input_file=archive)
            self.docker.run(["start", "--attach", name])
            if binary and (snapshot(source,binary_digests=True)!=files
                or any((Path(source)/path).stat().st_mode&0o111!=mode for path,mode in modes.items())):
                raise ContainerError('exported source changed during grading copy')
        finally:
            self.remove(name)

    def tool(self, body, image, *, deadline, inspect_callback=None, source_read_audit=None):
        validate_request(body)
        remaining = int(deadline-time.monotonic())
        if remaining <= 1:
            raise ContainerError("task deadline reached before tool execution")
        self.verify()
        result = execute(self.docker.program, pinned(image), self.directory, body["argv"],
                         uid=self.uid, gid=self.gid, memory=256,
                         wall=min(body["timeout_secs"], 20, remaining-1), output_limit=min(body["output_limit"],65536),
                         owner=self.owner, workspace_volume=self.name,
                         workspace_mib=self.mib, workspace_inodes=self.inodes,
                         source_read_audit=source_read_audit,
                         on_container=self.containers.add,
                         on_created=(lambda name:inspect_callback(json.loads(self.docker.run(["inspect",name]))[0]))
                                    if inspect_callback is not None else None)
        if not result["cleanup_confirmed"]:
            raise ContainerError("tool container cleanup unconfirmed")
        self.containers.discard(result["container"])
        return result

    def export(self, destination, *, exclude_build_outputs=False):
        """Bounded export; build outputs (Rust target/) may be excluded because graders rebuild from source."""
        self.verify()
        archive = self.directory / ("export-"+uuid.uuid4().hex+".tar")
        excluded = ["--exclude=./.hrns"] + (["--exclude=./target"] if exclude_build_outputs else [])
        name = self.create(self.helper_image, ["tar", *excluded, "-cf", "-", "."], readonly=True)
        process = None
        try:
            process = subprocess.Popen([self.docker.program,"start","--attach",name], stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.docker.environment)
            count, errors = 0, 0
            with selectors.DefaultSelector() as poll, archive.open("xb") as output:
                for label in ("stdout", "stderr"):
                    pipe = getattr(process,label); os.set_blocking(pipe.fileno(),False)
                    poll.register(pipe,selectors.EVENT_READ,label)
                deadline=time.monotonic()+20
                while poll.get_map():
                    if time.monotonic()>=deadline:
                        raise ContainerError("project export deadline exceeded")
                    for key,_ in poll.select(.05):
                        try: chunk=os.read(key.fd,65536)
                        except BlockingIOError: continue
                        if not chunk: poll.unregister(key.fileobj); continue
                        if key.data=="stdout":
                            count+=len(chunk)
                            if count>32*1024*1024: raise ContainerError("project export exceeds budget")
                            output.write(chunk)
                        else:
                            errors+=len(chunk)
                            if errors>65536: raise ContainerError("project export diagnostics exceed budget")
            if process.wait(timeout=3)!=0:
                raise ContainerError("project export failed")
            extract_project(archive,destination)
        finally:
            if process is not None:
                if process.poll() is None: process.kill()
                process.communicate(timeout=3)
            self.remove(name)
            archive.unlink(missing_ok=True)

    def close(self):
        for name in list(self.containers): self.remove(name)
        self.verify(require_lease=False)
        self.docker.run(["volume","rm",self.name])
        self.closed=True


def run_child(workspace, image, task, complete, *, model="synthetic", deadline,
              execute_callback=None, observe_output=None, config_overrides=None, inspect_callback=None,
              source_read_audit=None, harness=None, plugins=()):
    """One isolated invocation. Callback work must have independent deadlines."""
    pinned(image)
    workspace.verify()
    if getattr(workspace,"active_child",None):
        raise ContainerError("only one child per workspace is supported")
    caps=task.get("capabilities",{})
    if not isinstance(caps,dict) or any(type(value) is not bool for value in caps.values()):
        raise ValueError("boolean task capabilities required")
    write=caps.get("write") is True
    delegated_exec=write and caps.get("exec") is True and execute_callback is not None
    inputs=Path(tempfile.mkdtemp(prefix="child-input-",dir=workspace.directory))
    harness_args = []
    if (not isinstance(plugins, (list, tuple)) or len(plugins) > 4
            or any(not isinstance(source, str) or len(source.encode()) > 16384 for source in plugins)):
        raise ValueError("up to four bounded operator-owned startup plugins required")
    for index, source in enumerate(plugins):
        name = f"startup-{index}.lua"
        (inputs/name).write_text(source)
        harness_args.extend(["--plugin", "/input/"+name])
    if harness is not None:
        if (not isinstance(harness, dict) or set(harness) != {"bootstrap", "live_plugin", "validator"}
                or not isinstance(harness["bootstrap"], str) or len(harness["bootstrap"].encode()) > 16384
                or not isinstance(harness["live_plugin"], str)
                or re.fullmatch(r"[A-Za-z0-9_-]+\.lua", harness["live_plugin"]) is None
                or harness["validator"] not in ("/hrns-validator/workflow-check", "/hrns-validator/inspection-check",
                                         "/hrns-validator/inspection-check-v3")
                or not delegated_exec):
            raise ValueError("bounded operator-owned candidate harness required")
        (inputs/"bootstrap.lua").write_text(harness["bootstrap"])
        (inputs/"validator.json").write_text(json.dumps([harness["validator"]]))
        harness_args.extend(["--preset", "minimum", "--plugin", "/input/bootstrap.lua",
                             "--live-plugin", harness["live_plugin"], "--candidate-validator", "/input/validator.json"])
    (inputs/"task.json").write_text(json.dumps(task))
    config=dict(broker_stdio=True,executor_stdio=delegated_exec,model=model,
                max_retries=0,http_timeout_secs=30,max_requests=12,max_total_tokens=16000,
                model_options=dict(reasoning_effort="low",verbosity="low"))
    config.update(config_overrides or {})
    (inputs/"config.json").write_text(json.dumps(config))
    seconds=max(1,min(300,int(deadline-time.monotonic())))
    name="hrns-exec-"+uuid.uuid4().hex
    args=command(workspace.docker.program,image,workspace.directory,["true"],name,
                 workspace.uid,workspace.gid,64,seconds,owner=workspace.owner,workspace_volume=workspace.name,
                 workspace_read_only=not write)
    index=args.index(image)
    args=args[:index]
    args[args.index("--entrypoint")+1]="/hrns"
    args[args.index("--pids-limit")+1]="16"
    args += ["--mount",f"type=bind,src={inputs},dst=/input,readonly",image,"--root","/workspace",
             "--task","/input/task.json","--config","/input/config.json","-p"]
    if delegated_exec:args.append("--allow-exec")
    args.extend(harness_args)
    args.insert(args.index(image),"--interactive")
    if source_read_audit is not None:args=source_read_audit.wrap(args,image)
    workspace.containers.add(name)
    try:workspace.docker.run(args[1:])
    except Exception:
        workspace.remove(name)
        raise
    process=None
    result=dict(process_instance=None,cleanup_confirmed=False,worker_image=image,
                worker_memory_limit_bytes=64*1024*1024,worker_swap_allowed=False,
                configured_worker_limits={key:config[key] for key in ("max_requests","max_total_tokens")},
                configured_worker_tier={key:config[key] for key in ("context_bytes","tool_output_bytes","resource_level","max_tool_calls") if key in config})
    try:
        metadata=json.loads(workspace.docker.run(["inspect",name]))[0]
        policy=metadata["HostConfig"]
        mounts={mount["Destination"]:mount for mount in metadata["Mounts"]}
        if (policy["NetworkMode"]!="none" or policy["ReadonlyRootfs"] is not True
                or policy["Privileged"] is not False or policy["Memory"]!=64*1024*1024
                or policy["MemorySwap"]!=64*1024*1024 or policy["PidsLimit"]!=16
                or "ALL" not in policy["CapDrop"] or not metadata["Config"]["OpenStdin"]):
            raise ContainerError("candidate boundary configuration differs")
        if (mounts["/workspace"]["Type"]!="volume" or mounts["/workspace"]["Name"]!=workspace.name
                or mounts["/workspace"]["RW"] is not write or mounts["/input"]["RW"] is not False):
            raise ContainerError("candidate workspace/input authority differs")
        result["process_instance"]=metadata["Id"]
        if inspect_callback is not None:inspect_callback(metadata)
        workspace.active_child=name
        process=subprocess.Popen([workspace.docker.program,"start","--attach","--interactive",name],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=workspace.docker.environment)
        if source_read_audit is not None:source_read_audit.start(name,process)
        result["transport"]=pump(process,complete,deadline,execute=execute_callback if delegated_exec else None,observe_output=observe_output,
                                 expected_task=(task["id"],task["invocation_id"]))
        if source_read_audit is not None:result["source_read_audit"]=source_read_audit.finish()
    except Exception as error:
        result["error_type"]=type(error).__name__
        # Fixed parent-authored literals only; never worker output. Frames name
        # evaluator source files and lines, so a harness fault can be located.
        result["error_frames"]=[f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
                                for frame in traceback.extract_tb(error.__traceback__)[-5:]]
        if isinstance(error,WorkerProtocolError):result["protocol_error"]=str(error)[:128]
    finally:
        if source_read_audit is not None:
            try:
                source_read_audit.close()
                result["source_read_audit_cleanup_confirmed"]=True
            except Exception as error:
                result["source_read_audit_cleanup_confirmed"]=False
                result["source_read_audit_cleanup_error"]=type(error).__name__
        try:
            state=json.loads(workspace.docker.run(["inspect",name]))[0]["State"]
            result["container_state"]={key:state[key] for key in ("Running","OOMKilled","ExitCode")}
        except ContainerError:
            result["container_state"]=None
        if process is not None:
            for pipe in (process.stdin,process.stdout,process.stderr): pipe.close()
            if process.poll() is None: process.kill()
            process.wait(timeout=3)
        workspace.remove(name)
        workspace.active_child=None
        result["cleanup_confirmed"]=True
    return result
