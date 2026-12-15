"""Build a local native bundle; Python is a build tool, not a bundled runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CORE = ("core", "model", "budget_guidance", "tools")
STANDARD = ("source_gate", "coding_tools", "verify", "memory", "compaction", "subagent", "standard", "workflow", "parent_artifacts")
FULL = ("tool_routing", "project", "patch", "resources", "decide", "flow", "fleet", "builder", "pipeline", "computer_use", "todo",
        "orchestrate", "external_agents", "mcp_servers", "web_fetch", "boost", "steer", "daemon", "live", "mcp_tools")


def bounded_read(path, limit=16 * 1024 * 1024):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("bundle input must be a bounded regular file")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        identity = lambda value: (value.st_ino, value.st_dev, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
        if len(data) > limit or len(data) != before.st_size or identity(before) != identity(after):
            raise ValueError("bundle input changed during observation")
    return data


def source_snapshot(root):
    paths = [root / name for name in ("Cargo.toml", "Cargo.lock", "help.txt", "README.md",
                                      "SECURITY.md", "QUICKSTART.md", "examples/offline.json")]
    paths += sorted((root / "src").rglob("*.rs"))
    paths += sorted((root / "lua").glob("*.lua"))
    paths += sorted((root / "recipes").glob("*.lua"))
    paths += sorted((root / "recipes/flows").glob("*.json"))
    paths += [root / "ui/index.html", root / "control/vendor/moby-profiles/seccomp.json"]
    paths += [root / "scripts" / name for name in ("package.py", "zig-cc-aarch64-musl", "zig-cxx-aarch64-musl", "zig-ar")]
    return {str(path.relative_to(root)): hashlib.sha256(bounded_read(path, 1024 * 1024)).hexdigest() for path in paths}


def audit_source(bundle, *, root=ROOT):
    manifest = json.loads(bounded_read(bundle / "manifest.json", 1024 * 1024))
    if (not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int
            or manifest['schema_version'] != 1
            or manifest.get('kind') != 'local_native_development_bundle'):
        raise ValueError('unsupported bundle manifest')
    metadata = manifest.get('metadata')
    recorded = metadata.get('source_sha256') if isinstance(metadata, dict) else None
    if (not isinstance(recorded, dict) or not recorded
            or any(not isinstance(k, str) or not isinstance(v, str)
                   or re.fullmatch(r'[a-f0-9]{64}', v) is None for k, v in recorded.items())):
        raise ValueError('missing or invalid source snapshot')
    current = source_snapshot(root)
    added, removed = sorted(current.keys() - recorded.keys()), sorted(recorded.keys() - current.keys())
    changed = sorted(k for k in current.keys() & recorded.keys() if current[k] != recorded[k])
    return dict(kind='bundle_declared_source_audit', snapshot_matches=not (added or removed or changed),
                added_paths=added, removed_paths=removed, changed_paths=changed,
                scope='Declared source digests versus local build inputs only; no payload integrity, '
                      'reproducible-build, independent attestation or release-gate conclusion.')


def assemble(output, worker, controller, profile, metadata, *, root=ROOT):
    if profile not in ("minimum", "standard", "full"):
        raise ValueError("unknown bundle profile")
    if profile == "full" and controller is not None:
        raise ValueError("Full already embeds the native controller")
    # This is an allowlist, never a recursive copy of the worktree or home.
    sources = [("bin/hrns", worker, 0o755), ("examples/offline.json", root / "examples/offline.json", 0o644)]
    if controller is not None:
        sources.append(("bin/hrns-control", controller, 0o755))
    modules = CORE + (STANDARD if profile in ("standard", "full") else ()) + (FULL if profile == "full" else ())
    for module in modules:
        sources.append((f"lua/{module}.lua", root / f"lua/{module}.lua", 0o644))
    if profile == "full":
        sources += [(str(path.relative_to(root)), path, 0o644)
                    for path in sorted((root / "recipes").glob("*.lua"))]
        sources += [(str(path.relative_to(root)), path, 0o644)
                    for path in sorted((root / "recipes/flows").glob("*.json"))]
    sources += [(name, root / name, 0o644) for name in ("README.md", "SECURITY.md", "QUICKSTART.md")]
    payload = [(name, bounded_read(path), mode) for name, path, mode in sources]
    output.mkdir(mode=0o700)  # Existing destinations are never replaced.
    files = []
    for name, data, mode in payload:
        target = output / name
        target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(data)
        files.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "mode": oct(mode)})
    manifest = {"schema_version": 1, "kind": "local_native_development_bundle", "profile": profile,
                "metadata": metadata, "files": files, "payload_bytes": sum(item["bytes"] for item in files),
                "credential_store_paths_included": False, "formal_resource_gate": "inconclusive",
                "limitations": ["not a physical Pi or deployment-memory measurement",
                                "OS shared libraries and external tool execution infrastructure are excluded",
                                "not an independently signed supply-chain attestation"]}
    encoded = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    descriptor = os.open(output / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(encoded)
    return manifest, manifest["payload_bytes"] + len(encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["minimum", "standard", "full"], default="standard")
    parser.add_argument("--transport", choices=["http", "broker"], default="broker")
    parser.add_argument("--with-controller", action="store_true")
    parser.add_argument("--target", help="Rust target triple; needs a configured cross compiler when non-native")
    parser.add_argument("--zig", type=Path, help="trusted Zig compiler for aarch64-unknown-linux-musl")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--audit-source", type=Path, help="compare an existing manifest's source snapshot; do not build")
    args = parser.parse_args()
    if args.audit_source is not None:
        if args.output is not None:
            parser.error('--audit-source excludes --output')
        try:
            report = audit_source(args.audit_source)
        except (OSError, ValueError, RecursionError):
            parser.error('invalid bundle or source metadata')
        print(json.dumps(report, indent=2))
        return 0 if report['snapshot_matches'] else 3
    if args.output is None:
        parser.error('--output is required when building')
    if args.profile == "full" and args.with_controller:
        parser.error('Full already embeds the native controller')
    if args.target and not re.fullmatch(r"[A-Za-z0-9_-]+", args.target):
        parser.error("target must be a Rust target triple, not a filesystem path")
    output = args.output.absolute()
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        parser.error("output must be new and its parent must exist")
    environment = os.environ.copy()
    cross_compiler = None
    if args.zig:
        if args.target != "aarch64-unknown-linux-musl":
            parser.error("--zig requires --target aarch64-unknown-linux-musl")
        zig = args.zig.resolve(strict=True)
        version = subprocess.run([str(zig), "version"], capture_output=True, check=True, timeout=10).stdout.decode().strip()
        environment.update(HRNS_ZIG=str(zig), ZIG_GLOBAL_CACHE_DIR=str(ROOT / "target/zig-global-cache"),
            CC_aarch64_unknown_linux_musl=str(ROOT / "scripts/zig-cc-aarch64-musl"),
            CXX_aarch64_unknown_linux_musl=str(ROOT / "scripts/zig-cxx-aarch64-musl"),
            AR_aarch64_unknown_linux_musl=str(ROOT / "scripts/zig-ar"),
            CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER=str(ROOT / "scripts/zig-cc-aarch64-musl"))
        cross_compiler = {"zig": str(zig), "version": version, "link_self_contained": False}
    snapshot = source_snapshot(ROOT)
    features = [name for name, enabled in (("standard", args.profile == "standard"),
                ("full", args.profile == "full"), ("http", args.transport == "http")) if enabled]
    worker_target = ROOT / "target" / f"package-{args.profile}-{args.transport}"
    commands = []
    def build(binary, selected, directory):
        command = ["cargo", "rustc" if args.zig else "build", "--quiet", "--release", "--locked", "--no-default-features",
                   "--features", ",".join(selected), "--bin", binary, "--target-dir", str(directory)]
        if args.target:
            command += ["--target", args.target]
        if args.zig:
            # Zig supplies one consistent musl startup/runtime, avoiding duplicate
            # Rust self-contained crt objects. Only this binary's link is changed.
            command += ["--", "-C", "link-self-contained=no"]
        commands.append(command)
        subprocess.run(command, cwd=ROOT, env=environment, check=True)
        return directory / (args.target or "") / "release" / binary
    worker = build("hrns", features, worker_target)
    controller = build("hrns-control", ["native-oauth"], ROOT / "target") if args.with_controller else None
    if source_snapshot(ROOT) != snapshot:
        raise ValueError("source changed during build; bundle not published")
    toolchain = subprocess.run(["rustc", "-vV"], capture_output=True, check=True, timeout=10).stdout.decode()
    metadata = {"transport": args.transport, "with_controller": args.with_controller,
                "target": args.target, "build_host": platform.platform(), "rustc": toolchain,
                "build_commands": commands, "source_sha256": snapshot, "cross_compiler": cross_compiler}
    manifest, size = assemble(output, worker, controller, args.profile, metadata)
    print(json.dumps({"bundle": str(output), "files": len(manifest["files"]), "total_file_bytes": size,
                      "formal_resource_gate": "inconclusive"}))


if __name__ == "__main__":
    raise SystemExit(main())
