"""Fetch four allowlisted ARM64 Node runtime files; never run image code on host.

This is a pinned official-image data reader, not a general OCI rootfs exporter.
Anonymous registry authorization is kept only in memory and stripped on redirect.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tarfile
import urllib.request

PIN = "sha256:5b12456322560dcf9342f7339662bccf8c5665cf0732a8ec8363687aa93c5277"
BASE = "https://registry-1.docker.io/v2/library/node/"
LIMIT = 128 * 1024 * 1024


class Redirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 3
    def redirect_request(self, request, fp, code, message, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("non-TLS registry redirect")
        redirected = super().redirect_request(request, fp, code, message, headers, newurl)
        if redirected is not None:
            redirected.remove_header("Authorization")
        return redirected


def sha(value):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise ValueError("invalid content digest")
    return value[7:]


def relevant(name):
    return (name in ("usr/local/bin/node", "lib/ld-musl-aarch64.so.1", "lib/libc.musl-aarch64.so.1", "usr/lib/libgcc_s.so.1")
            or name.startswith("usr/lib/libstdc++.so."))


def select_members(archive, files):
    count, total = 0, 0
    for member in archive:
        count += 1
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or len(member.name) > 4096:
            raise ValueError("unsafe archive path")
        name = str(path)
        if path.name.startswith(".wh."):
            raise ValueError("whiteout image layers are unsupported")
        total += member.size
        if count > 50000 or total > 1024 * 1024 * 1024 or member.size < 0:
            raise ValueError("archive inventory exceeds bound")
        if not relevant(name):
            continue
        if member.isreg():
            if member.size > LIMIT:
                raise ValueError("runtime file exceeds bound")
            with archive.extractfile(member) as stream:
                data = stream.read(member.size + 1)
            if len(data) != member.size:
                raise ValueError("truncated runtime file")
            files[name] = data
        elif member.issym():
            target = PurePosixPath(member.linkname)
            if target.is_absolute() or ".." in target.parts:
                raise ValueError("unsafe runtime alias")
            destination = str(path.parent / target)
            if not relevant(destination):
                raise ValueError("runtime alias leaves allowlist")
            files[name] = destination
        else:
            raise ValueError("unsupported runtime member type")
    if sum(len(value) for value in files.values() if isinstance(value, bytes)) > 160 * 1024 * 1024:
        raise ValueError("selected runtime exceeds bound")


def resolve(files, name):
    seen = set()
    while isinstance(files.get(name), str):
        if name in seen or len(seen) > 8:
            raise ValueError("runtime alias cycle")
        seen.add(name)
        name = files[name]
    value = files.get(name)
    if not isinstance(value, bytes) or value[:6] != b"\x7fELF\x02\x01" or value[18:20] != b"\xb7\0":
        raise ValueError("missing ARM64 ELF runtime file")
    return value


def verify_cached(path, size, digest):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != size or not 0 < size <= LIMIT:
            raise ValueError("unsafe or mismatched cached layer")
        value = hashlib.sha256()
        remaining = size + 1
        total = 0
        while remaining:
            data = stream.read(min(remaining, 65536))
            if not data:
                break
            value.update(data)
            total += len(data)
            remaining -= len(data)
        after = os.fstat(stream.fileno())
        if (total != size or value.hexdigest() != sha(digest)
                or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("cached layer changed or mismatched")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", default=PIN)
    parser.add_argument("--cache", type=Path, default=Path("target/eval-node-layers"))
    args = parser.parse_args()
    sha(args.manifest)
    if args.output.exists() or args.output.is_symlink():
        parser.error("output must not exist")
    args.cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache_info = args.cache.lstat()
    if not stat.S_ISDIR(cache_info.st_mode) or cache_info.st_uid != os.getuid() or cache_info.st_mode & 0o077:
        raise ValueError("layer cache must be private and owned by this user")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Redirect())
    with opener.open("https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/node:pull", timeout=30) as response:
        encoded = response.read(65537)
        if len(encoded) > 65536:
            raise ValueError("authorization reply exceeds bound")
        token = json.loads(encoded)["token"]
    def fetch(path, limit, expected=None):
        headers = {"Authorization": "Bearer " + token,
                   "Accept": "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"}
        with opener.open(urllib.request.Request(BASE + path, headers=headers), timeout=60) as response:
            data = response.read(limit + 1)
        if len(data) > limit or expected and hashlib.sha256(data).hexdigest() != sha(expected):
            raise ValueError("registry size or digest mismatch")
        return data
    manifest_data = fetch("manifests/" + args.manifest, 1024 * 1024, args.manifest)
    manifest = json.loads(manifest_data)
    config = json.loads(fetch("blobs/" + manifest["config"]["digest"], 1024 * 1024, manifest["config"]["digest"]))
    if config.get("architecture") != "arm64" or config.get("os") != "linux":
        raise ValueError("unexpected image platform")
    layers, files, compressed = [], {}, 0
    if not 1 <= len(manifest["layers"]) <= 16:
        raise ValueError("layer count exceeds bound")
    for layer in manifest["layers"]:
        digest = layer["digest"]
        size = layer["size"]
        if type(size) is not int or not 0 < size <= LIMIT:
            raise ValueError("layer size exceeds bound")
        compressed += size
        if compressed > 256 * 1024 * 1024:
            raise ValueError("compressed image exceeds bound")
        path = args.cache / (sha(digest) + ".tar.gz")
        if path.exists():
            verify_cached(path, size, digest)
        else:
            data = fetch("blobs/" + digest, size, digest)
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
        with tarfile.open(path, mode="r|gz") as archive:
            select_members(archive, files)
        layers.append({"digest": digest, "bytes": size})
    args.output.mkdir(mode=0o700, parents=False)
    inventory = []
    for name in ("usr/local/bin/node", "lib/ld-musl-aarch64.so.1", "usr/lib/libstdc++.so.6", "usr/lib/libgcc_s.so.1"):
        data = resolve(files, name)
        destination = args.output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o755)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        inventory.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    report = {"kind": "allowlisted_official_node_image_runtime", "manifest_digest": args.manifest,
              "image_config_digest": manifest["config"]["digest"], "node_version": next((value.split("=",1)[1] for value in config.get("config", {}).get("Env", []) if value.startswith("NODE_VERSION=")), None),
              "layers": layers, "files": inventory, "total_file_bytes": sum(item["bytes"] for item in inventory),
              "image_code_executed_on_host": False, "signature_verified": False,
              "trust": "pinned manifest and layer SHA256 via official registry HTTPS; not independent signing",
              "purpose": "external evaluation runtime, not a worker dependency or resource-gate footprint"}
    (args.output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"runtime": str(args.output.resolve()), "files": len(inventory), "total_file_bytes": report["total_file_bytes"]}))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(json.dumps({"error_type": type(error).__name__, "message": "runtime preparation failed; no registry credentials logged"}), file=sys.stderr)
        raise SystemExit(1)
