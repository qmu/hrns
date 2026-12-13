"""List stale compiler incremental caches. Pass --apply to remove eligible entries."""
import argparse
import fcntl
import os
import shutil
import time
from contextlib import ExitStack
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--apply", action="store_true")
parser.add_argument("--days", type=int, default=30)
args = parser.parse_args()
if args.days < 1:
    parser.error("--days must be positive")
root = Path(__file__).resolve().parents[1]
target = (root / os.environ.get("CARGO_TARGET_DIR", "target")).resolve()
cutoff = time.time() - args.days * 86400
total = 0
for profile in ("debug", "release"):
    directory = target / profile
    cache = directory / "incremental"
    if cache.is_symlink() or directory.is_symlink() or not cache.is_dir():
        continue
    with ExitStack() as stack:
        try:
            for lock in (".cargo-lock", ".cargo-build-lock", ".cargo-artifact-lock"):
                handle = stack.enter_context((directory / lock).open("r+b"))
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, FileNotFoundError):
            print(f"{profile}: in use or missing Cargo locks, skipped")
            continue
        for path in cache.iterdir():
            if path.is_symlink() or not path.is_dir() or path.stat().st_mtime >= cutoff:
                continue
            members = [p.lstat() for p in path.rglob("*")]
            if any(st.st_mtime >= cutoff for st in members):
                continue
            size = sum(st.st_blocks * 512 for st in members)
            total += size
            print(f"{path} {size}")
            if args.apply:
                shutil.rmtree(path)
print(f"Eligible allocated bytes: {total}")
