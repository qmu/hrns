"""Optional trusted Docker executor. Never mount Docker access into tool containers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar


class ExecutorError(ValueError):
    pass


_grading_volume = ContextVar('hrns_grading_volume', default=None)

@contextmanager
def grading_volume(root, image, volume, owner):
    """Parent-only, thread-local route for the unchanged read-only Rust graders."""
    if (_grading_volume.get() is not None
        or not isinstance(volume,str) or not re.fullmatch(r'hrns-workspace-[a-f0-9]{32}',volume)
        or not isinstance(owner,str) or not re.fullmatch(r'[a-f0-9]{64}',owner)):
        raise ExecutorError('invalid or nested grading volume')
    selected=(Path(root).resolve(strict=True),image,volume,owner)
    token=_grading_volume.set(selected)
    try:yield
    finally:_grading_volume.reset(token)


def docker_execution_memory(*, workspace_executable=None):
    """Opt-in model-visible facts for this per-command Docker adapter.

    The caller supplies executable-workspace knowledge only after validating its
    workspace mount. This string conveys data, never grants execution authority.
    """
    if workspace_executable is not None and type(workspace_executable) is not bool:
        raise ExecutorError("workspace execution fact must be boolean or unknown")
    facts = dict(kind="execution_service_context", profile="docker_per_command_v1",
                 working_directory="/workspace", fresh_container_per_command=True,
                 workspace_state="persists between calls using the same workspace mapping",
                 temporary_directory="/tmp", temporary_state_persists=False,
                 temporary_mount_noexec=True, network_mode="none")
    if workspace_executable is not None:
        facts["workspace_mount_allows_exec"] = workspace_executable
    if workspace_executable is True:
        facts["executable_output_directory"] = "/workspace"
        facts["compiled_probe_guidance"] = (
            "Write compiled test/probe executables into /workspace and run them there; "
            "/tmp is noexec. Compile and run in one command when using temporary inputs. "
            "Workspace outputs persist between calls; command-created files are not direct write/edit evidence.")
    return json.dumps(facts, separators=(",", ":"))


def seccomp_profile():
    path = Path(__file__).resolve().parents[2] / "control/vendor/moby-profiles/seccomp.json"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != "6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6":
        raise ExecutorError("reviewed seccomp profile is missing or changed")
    return path


WORKSPACE_GUARD = '''limit=$1; inodes=$2; shift 2
check_workspace() {
  /bin/busybox awk '$5 ~ /^\\/workspace\\// && $5 != "/workspace/.hrns" { bad=1 }
    END { exit bad }' /proc/self/mountinfo || return 1
  stats=$(/bin/busybox stat -f -c '%T %S %b %c' /workspace) || return 1
  set -- $stats
  [ "$#" -eq 4 ] && [ "$1" = tmpfs ] || return 1
  for number in "$2" "$3" "$4"; do
    case "$number" in ''|*[!0-9]*) return 1;; esac
  done
  [ "$2" -ge 1 ] && [ "$2" -le "$limit" ] &&
  [ "$3" -ge 1 ] && [ "$3" -le "$((limit / $2))" ] &&
  [ "$4" -ge 1 ] && [ "$4" -le "$inodes" ]
}
check_workspace || { printf 'workspace quota unavailable\\n' >&2; exit 125; }
exec "$@"
'''


def workspace_limits(mib, inodes):
    if mib is None and inodes is None:
        return
    if (type(mib) is not int or type(inodes) is not int
            or not 1 <= mib <= 512 or not 16 <= inodes <= 1048576):
        raise ExecutorError("both bounded workspace byte and inode limits are required")


def command(docker, image, root, argv, name, uid, gid, memory, wall, workspace_read_only=False, owner=None,
            workspace_mib=None, workspace_inodes=None, build_mib=None, workspace_volume=None,
            parent_deadline=False):
    workspace_limits(workspace_mib, workspace_inodes)
    if type(parent_deadline) is not bool:
        raise ExecutorError("parent deadline selector must be boolean")
    if build_mib is not None and (type(build_mib) is not int or not 1 <= build_mib <= 64
                                  or not workspace_read_only):
        raise ExecutorError("executable build scratch requires a read-only workspace and 1–64 MiB")
    if workspace_volume is not None and (not isinstance(workspace_volume, str)
            or not re.fullmatch(r"hrns-workspace-[a-f0-9]{32}", workspace_volume)):
        raise ExecutorError("invalid private workspace volume")
    if not Path(docker).is_absolute():
        raise ExecutorError("Docker program must be absolute")
    if not isinstance(image, str) or not re.fullmatch(r"(?:sha256:[a-f0-9]{64}|[a-zA-Z0-9./:_-]+@sha256:[a-f0-9]{64})", image):
        raise ExecutorError("executor image must be pinned by digest or local image ID")
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or any(c in str(root) for c in ",\n\r"):
        raise ExecutorError("workspace mount path is invalid")
    if Path(__file__).resolve().is_relative_to(root):
        raise ExecutorError("trusted executor must live outside the writable workspace")
    profile = seccomp_profile()
    if (not isinstance(argv, list) or not argv or len(argv) > 128 or any(not isinstance(a, str) or "\x00" in a for a in argv)
            or sum(len(a.encode()) for a in argv) > 32768):
        raise ExecutorError("invalid executor command")
    if not re.fullmatch(r"hrns-exec-[a-f0-9]{32}", name):
        raise ExecutorError("invalid container name")
    if any(type(v) is not int for v in (uid, gid, memory, wall)) or not (
            1 <= uid <= 2**31-1 and 1 <= gid <= 2**31-1
            and 16 <= memory <= 512 and 1 <= wall <= 300):
        raise ExecutorError("invalid executor limits or identity")
    if owner is not None and (not isinstance(owner, str) or not re.fullmatch(r"[a-f0-9]{64}", owner)):
        raise ExecutorError("invalid executor ownership capability")
    labels = ["--label", "io.hrns.executor.owner=" + owner] if owner else []
    # Only the external compiler grader opts in. Model tool requests cannot set this.
    build_mount = (["--tmpfs", f"/build:rw,nosuid,nodev,exec,size={build_mib}m,mode=1777"]
                   if build_mib is not None else [])
    workspace_mount = (f"type=volume,src={workspace_volume},dst=/workspace,volume-nocopy"
                       if workspace_volume else f"type=bind,src={root},dst=/workspace")
    # Docker CLI otherwise imports configured proxy credentials from its host
    # config into new containers, even without explicit environment forwarding.
    proxy_env = []
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY"):
        proxy_env.extend(["--env", key + "=", "--env", key.lower() + "="])
    if workspace_mib is not None:
        argv = ["/bin/busybox", "sh", "-c", WORKSPACE_GUARD, "hrns-workspace-guard",
                str(workspace_mib * 1024 * 1024), str(workspace_inodes), *argv]
    return [docker, "create", *labels, "--name", name, "--pull", "never", "--network", "none", "--init",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--security-opt", "seccomp=" + str(profile),
            "--pids-limit", "64", "--memory", f"{memory}m", "--memory-swap", f"{memory}m",
            "--cpus", "1", "--ulimit", "nofile=256:256", "--ulimit", "core=0:0",
            "--log-driver", "none", "--no-healthcheck", "--user", f"{uid}:{gid}", "--workdir", "/workspace",
            "--env", "HOME=/tmp", "--env", "TMPDIR=/tmp", *proxy_env,
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
            *build_mount,
            "--tmpfs", "/workspace/.hrns:ro,nosuid,nodev,noexec,size=64k,mode=0000",
            "--mount", workspace_mount + (",readonly" if workspace_read_only else ""),
            "--entrypoint", "/bin/busybox", image,
            "timeout", "-s", "KILL", str(wall + 5 if parent_deadline else wall), *argv]


def collect(process, limit, deadline, cancelled=lambda: False, *, stop_on_truncation=False, input_bytes=None):
    output = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = False
    timed_out = False
    with selectors.DefaultSelector() as poll:
        for label, pipe in (("stdout", process.stdout), ("stderr", process.stderr)):
            os.set_blocking(pipe.fileno(), False)
            poll.register(pipe, selectors.EVENT_READ, label)
        pending = memoryview(input_bytes or b"")
        if input_bytes is not None:
            if pending:
                os.set_blocking(process.stdin.fileno(), False)
                poll.register(process.stdin, selectors.EVENT_WRITE, "stdin")
            else:
                process.stdin.close()
        while poll.get_map():
            if cancelled() or time.monotonic() >= deadline:
                timed_out = True
                break
            for key, _ in poll.select(timeout=0.05):
                if key.data == "stdin":
                    try:
                        size = os.write(key.fd, pending)
                    except BlockingIOError:
                        continue
                    if size <= 0:
                        raise ExecutorError("subprocess input disconnected")
                    pending = pending[size:]
                    if not pending:
                        poll.unregister(key.fileobj)
                        process.stdin.close()
                    continue
                try:
                    part = os.read(key.fileobj.fileno(), 65536)
                except BlockingIOError:
                    continue
                if not part:
                    poll.unregister(key.fileobj)
                    continue
                retained = output[key.data]
                room = max(0, limit - len(retained))
                retained.extend(part[:room])
                truncated |= len(part) > room
                if truncated and stop_on_truncation:
                    return output, truncated, timed_out
    return output, truncated, timed_out


def execute(docker, image, root, argv, *, uid, gid, memory=128, wall=30, output_limit=65536,
            cancelled=lambda: False, on_container=lambda name: None, workspace_read_only=False, owner=None,
            workspace_mib=None, workspace_inodes=None, build_mib=None, workspace_volume=None,
            on_created=None, source_read_audit=None):
    selected=_grading_volume.get()
    if selected is not None:
        expected_root,expected_image,volume,capability=selected
        if (Path(root).resolve(strict=True)!=expected_root or image!=expected_image
            or workspace_volume is not None or owner is not None
            or workspace_read_only is not True or build_mib!=32
            or memory!=256 or wall!=20 or output_limit!=65536
            or workspace_mib is not None or workspace_inodes is not None):
            raise ExecutorError('grading route differs from registered read-only profile')
        workspace_volume,owner=volume,capability
    if type(output_limit) is not int or not 1 <= output_limit <= 1024 * 1024:
        raise ExecutorError("invalid output limit")
    name = "hrns-exec-" + uuid.uuid4().hex
    # The parent observes the primary deadline; the container retains a later
    # fail-safe. Exit137 alone cannot identify a deadline versus another signal.
    create = command(docker, image, root, argv, name, uid, gid, memory, wall, workspace_read_only, owner,
                     workspace_mib, workspace_inodes, build_mib, workspace_volume, parent_deadline=True)
    if source_read_audit is not None:create=source_read_audit.wrap(create,image)
    # Environment applies to the trusted Docker client only, never to tool processes.
    environment = {"PATH": os.defpath, "HOME": str(Path.home())}
    started = time.monotonic()
    process = None
    report = {"container": name, "cleanup_confirmed": False, "timed_out": False}
    try:
        on_container(name)
        state = Path(root).resolve(strict=True) / ".hrns"
        try:
            state.mkdir(mode=0o700)
        except FileExistsError:
            pass
        descriptor = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            metadata = os.fstat(descriptor)
            if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
                raise ExecutorError("state mount point ownership or permissions are unsafe")
        finally:
            os.close(descriptor)
        created = subprocess.run(create, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=environment, timeout=15)
        if created.returncode:
            raise ExecutorError("container creation failed")
        if on_created is not None:on_created(name)
        attach=[docker,"start","--attach"]+(["--interactive"] if source_read_audit is not None else [])+[name]
        process = subprocess.Popen(attach, stdin=subprocess.PIPE if source_read_audit is not None else subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment)
        if source_read_audit is not None:
            try:
                source_read_audit.start(name,process)
                process.stdin.close()  # Preserve the normal tool's EOF stdin.
            except Exception:
                raise ExecutorError("source observer failed before tool execution") from None
        output, truncated, timed_out = collect(process, output_limit, time.monotonic() + wall, cancelled)
        report.update(stdout=bytes(output["stdout"]).decode("utf-8", "replace"),
                      stderr=bytes(output["stderr"]).decode("utf-8", "replace"),
                      truncated=truncated, timed_out=timed_out)
        if not timed_out:
            report["exit_code"] = process.wait(timeout=2)
        else:
            report["exit_code"] = None
        if source_read_audit is not None:
            try:report["source_read_audit"]=source_read_audit.finish()
            except Exception:raise ExecutorError("source observation incomplete") from None
    except (OSError, ExecutorError, subprocess.TimeoutExpired) as error:
        # Do not copy arbitrary Docker diagnostics or command arguments into errors.
        report["error_type"] = type(error).__name__
    finally:
        if source_read_audit is not None:
            try:
                source_read_audit.close()
                report["source_read_audit_cleanup_confirmed"]=True
            except Exception:
                report["source_read_audit_cleanup_confirmed"]=False
        # Close the attach stream before daemon removal. An output-flooding process
        # must not keep Docker's attach path under backpressure during cleanup.
        if process is not None:
            if source_read_audit is not None and not process.stdin.closed:process.stdin.close()
            if process.poll() is None:
                process.kill()
            process.stdout.close()
            process.stderr.close()
            process.wait()
        try:
            removed = subprocess.run([docker, "rm", "--force", name], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     env=environment, timeout=10)
            report["cleanup_confirmed"] = removed.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            pass
    report["wall_seconds"] = time.monotonic() - started
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--uid", type=int, default=os.getuid() or 65532)
    parser.add_argument("--gid", type=int, default=os.getgid() or 65532)
    parser.add_argument("--wall", type=int, default=30)
    parser.add_argument("--workspace-mib", type=int, help="require a tmpfs workspace with at most this capacity")
    parser.add_argument("--workspace-inodes", type=int, help="require at most this many workspace inodes")
    parser.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    try:
        result = execute(str(args.docker), args.image, args.root, argv,
                         uid=args.uid, gid=args.gid, wall=args.wall,
                         workspace_mib=args.workspace_mib, workspace_inodes=args.workspace_inodes)
    except (OSError, ExecutorError):
        parser.exit(2, "executor rejected configuration\n")
    print(json.dumps(result))
    return 0 if result.get("exit_code") == 0 and result["cleanup_confirmed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
