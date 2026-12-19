"""BenchRunner's replayd reminder dates in the disposable guest only."""
import datetime as dt
import os
from pathlib import Path
import plistlib
import re
import sys
import tempfile


def fields(now):
    return {
        "kScreenCaptureApprovalLastUsed": now,
        "kScreenCaptureApprovalLastAlerted": now,
        "kScreenCapturePrivacyHintDate": now + dt.timedelta(days=30),
        "kScreenCapturePrivacyHintPolicy": 30 * 86400,
        "kScreenCaptureAlertableUsageCount": 0,
    }


def record(path, keys, now):
    data = plistlib.loads(path.read_bytes()) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError("Unexpected replayd approval format")
    for key in keys:
        entry = data.get(key)
        if not isinstance(entry, dict):
            entry = data[key] = {}
        entry.update(fields(now))
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        plistlib.dump(data, tmp, fmt=plistlib.FMT_BINARY)
    os.replace(tmp.name, path)


def check(path, keys, now):
    data = plistlib.loads(path.read_bytes())
    for key in keys:
        entry = data.get(key)
        if not isinstance(entry, dict) or any(
                type(entry.get(k)) is not type(v) or entry[k] != v for k, v in fields(now).items()):
            raise ValueError("BenchRunner replayd approval readback failed")


if __name__ == "__main__":
    if os.getuid() != 501 or not re.fullmatch(r"/Users/admin/bench/hrns-trial-\d+-\d+-\d+", str(Path.cwd())):
        sys.exit(2)
    mode, stamp = sys.argv[1:]
    # plistlib expects naive UTC dates. Both invocations must see exactly
    # the timestamp chosen by grant.sh, even across a second boundary.
    now = dt.datetime.fromtimestamp(int(stamp), dt.timezone.utc).replace(tzinfo=None)
    approvals = Path.home() / "Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist"
    app = Path.cwd() / "BenchRunner.app"
    # This ad-hoc app lives in the trial directory, outside /Applications.
    keys = ["org.qmu.hrns.BenchRunner", app.as_uri(), str(app / "Contents/MacOS/BenchRunner")]
    {"record": record, "check": check}[mode](approvals, keys, now)
