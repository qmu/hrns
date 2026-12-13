"""Query known OSV advisories for locked registry packages; no runtime dependency."""
import argparse
import datetime
import hashlib
import os
import json
from pathlib import Path
import re
import sys
import stat
import tomllib
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from wire_json import unique_keys, reject_constant

ENDPOINT = "https://api.osv.dev/v1/querybatch"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


def fetch(queries):
    request = urllib.request.Request(ENDPOINT, data=json.dumps({"queries": queries}).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
        body = response.read(4 * 1024 * 1024 + 1)
    if len(body) > 4 * 1024 * 1024:
        raise ValueError("advisory response exceeds limit")
    return json.loads(body, object_pairs_hook=unique_keys, parse_constant=reject_constant)


def packages(cargo, python):
    queries, hashes = [], {}
    for path, ecosystem in ((cargo, "crates.io"), (python, "PyPI")):
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source_file:
            metadata = os.fstat(source_file.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1 or metadata.st_size > 2 * 1024 * 1024:
                raise ValueError("lockfile type or size is unsafe")
            body = source_file.read(2 * 1024 * 1024 + 1)
        if len(body) > 2 * 1024 * 1024:
            raise ValueError("lockfile exceeds size limit")
        hashes[str(path)] = hashlib.sha256(body).hexdigest()
        entries = tomllib.loads(body.decode()).get("package")
        if not isinstance(entries, list):
            raise ValueError("invalid lockfile package list")
        for package in entries:
            if not isinstance(package, dict):
                raise ValueError("invalid locked package")
            source = package.get("source")
            if ecosystem == "crates.io" and not (isinstance(source, str) and source.startswith("registry+")):
                continue
            if ecosystem == "PyPI" and not (isinstance(source, dict) and "registry" in source):
                continue
            if ecosystem == "crates.io" and source not in (
                    "registry+https://github.com/rust-lang/crates.io-index", "registry+sparse+https://index.crates.io/"):
                raise ValueError("private registry packages require a separate audit")
            if ecosystem == "PyPI" and (not isinstance(source["registry"], str)
                                         or source["registry"].rstrip("/") != "https://pypi.org/simple"):
                raise ValueError("private registry packages require a separate audit")
            name, version = package["name"], package["version"]
            if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name)
                    or not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9_.+!-]{1,128}", version)):
                raise ValueError("invalid locked package identity")
            queries.append({"package": {"name": name, "ecosystem": ecosystem}, "version": version})
    if not 1 <= len(queries) <= 500:
        raise ValueError("unsupported lockfile package count")
    return queries, hashes


def query_all(queries, transport=fetch):
    active = [(index, dict(query)) for index, query in enumerate(queries)]
    results = [dict(query=query, vulns=[]) for query in queries]
    tokens = [set() for _ in queries]
    seen = [set() for _ in queries]
    findings = 0
    for _ in range(20):
        data = transport([query for _, query in active])
        if (not isinstance(data, dict) or set(data) != {"results"}
                or not isinstance(data.get("results"), list) or len(data["results"]) != len(active)):
            raise ValueError("incomplete advisory response")
        pending = []
        for (index, query), result in zip(active, data["results"]):
            if (not isinstance(result, dict) or set(result) - {"vulns", "next_page_token"}
                    or not isinstance(result.get("vulns", []), list)):
                raise ValueError("invalid advisory result")
            for vulnerability in result.get("vulns", []):
                identifier = vulnerability.get("id") if isinstance(vulnerability, dict) else None
                if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", identifier):
                    raise ValueError("invalid advisory identity")
                if identifier not in seen[index]:
                    seen[index].add(identifier)
                    results[index]["vulns"].append(identifier)
                    findings += 1
                    if findings > 10000:
                        raise ValueError("too many advisory findings")
            token = result.get("next_page_token")
            if token is not None:
                if not isinstance(token, str) or len(token) > 4096:
                    raise ValueError("invalid advisory page token")
                if token:
                    if token in tokens[index]:
                        raise ValueError("repeated advisory page token")
                    tokens[index].add(token)
                    pending.append((index, query | {"page_token": token}))
        if not pending:
            return results
        active = pending
    raise ValueError("advisory pagination limit exceeded")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[1]
    parser.add_argument("--cargo-lock", type=Path, default=root / "Cargo.lock")
    parser.add_argument("--python-lock", type=Path, default=root / "eval/legacy_control/uv.lock")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {"kind": "osv_lockfile_known_advisory_query", "endpoint": ENDPOINT,
              "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "complete": False, "release_security_gate": "inconclusive",
              "scope": "locked registry packages including optional/build/platform entries; not native-source or binary audit"}
    try:
        queries, report["lockfile_sha256"] = packages(args.cargo_lock, args.python_lock)
        report["results"] = query_all(queries)
        report["complete"] = True
        report["finding_count"] = sum(len(item["vulns"]) for item in report["results"])
    except (OSError, ValueError, KeyError) as error:
        if hasattr(error, "close"):
            error.close()
        report["error_type"] = type(error).__name__
    with args.output.open("x") as target:
        json.dump(report, target, indent=2)
        target.write("\n")
    print(json.dumps({key: value for key, value in report.items() if key not in ("results", "lockfile_sha256")}))
    return 2 if not report["complete"] else int(report["finding_count"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
