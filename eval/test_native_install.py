"""Exercise the installer with local fixture downloads and a verifier stub."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


INSTALL = Path(__file__).resolve().parents[1] / "install.sh"


class InstallTests(unittest.TestCase):
    def exercise(self, *, reject=False, duplicate=False, symlink=False, wrong_digest=False,
                 invalid_tag=False, wrong_attestation_tag=False, no_gh=False, offline=False, same_binary=False,
                 platform="Linux", architecture="aarch64"):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tools = root / "tools"
            tools.mkdir()
            for command in ("awk", "chmod", "cmp", "cp", "grep", "mkdir", "mktemp", "mv",
                            "rm", "sha256sum", "shasum"):
                location = shutil.which(command)
                if location:
                    (tools / command).symlink_to(location)
            dest = root / "bin"
            dest.mkdir()
            executable = b"""#!/bin/sh
set -eu
test -f "$FIXTURE_ROOT/verified"
printf '%s\n' "$1" >> "$FIXTURE_ROOT/executions"
echo 'interactive interface'
"""
            asset = "hrns-macos-arm64" if platform == "Darwin" else "hrns-linux-arm64"
            (root / asset).write_bytes(executable)
            digest = hashlib.sha256(b"wrong" if wrong_digest else executable).hexdigest()
            line = f"{digest}  {asset}\n"
            (root / "SHA256SUMS").write_text(line * (2 if duplicate else 1))
            initial = executable if same_binary else b"old"
            (dest / "hrns").write_bytes(initial)
            previous = dest / "hrns.prev"
            if symlink:
                previous.symlink_to(root / asset)
            else:
                previous.write_bytes(b"older")

            def stub(name, script):
                path = tools / name
                path.write_text("#!/bin/sh\nset -eu\n" + script)
                path.chmod(0o755)

            stub("uname", 'case "$1" in -s) echo "$PLATFORM" ;; -m) echo "$ARCHITECTURE" ;; *) exit 1 ;; esac\n')
            stub("curl", '''
test "$1 $2 $3 $4 $5 $6" = "--proto =https --proto-redir =https -fsSL -o"
case "$8" in https://github.com/qmu/hrns/releases/download/v1.2.3/*) ;; *) exit 1 ;; esac
test "$FAIL_DOWNLOAD" = 0
cp "$FIXTURE_ROOT/${8##*/}" "$7"
''')
            if not no_gh:
                stub("gh", '''
test "$GH_HOST" = github.com
if [ "$1" = release ]; then
    test "$*" = 'release view --repo github.com/qmu/hrns --json tagName --jq .tagName'
    if [ "$INVALID_TAG" = 1 ]; then echo latest; else echo v1.2.3; fi
else
    test "$1 $2" = 'attestation verify'
    test "${3##*/}" = "$ASSET"
    shift 3
    test "$*" = '--hostname github.com --repo qmu/hrns --signer-workflow qmu/hrns/.github/workflows/release.yml --source-ref refs/tags/v1.2.3'
    test "$8" = "refs/tags/$FIXTURE_ATTESTATION_TAG"
    test "$REJECT_ATTESTATION" = 0
    test ! -e "$FIXTURE_ROOT/executions"
    : > "$FIXTURE_ROOT/verified"
fi
''')
            result = subprocess.run(
                ["/bin/sh", str(INSTALL)],
                env={
                    "PATH": str(tools),
                    "GH_HOST": "enterprise.example.invalid",
                    "PLATFORM": platform,
                    "ARCHITECTURE": architecture,
                    "ASSET": asset,
                    "FAIL_DOWNLOAD": str(int(offline)),
                    "HRNS_INSTALL_DIR": str(dest),
                    "FIXTURE_ROOT": str(root),
                    "REJECT_ATTESTATION": str(int(reject)),
                    "INVALID_TAG": str(int(invalid_tag)),
                    "FIXTURE_ATTESTATION_TAG": "v1.2.2" if wrong_attestation_tag else "v1.2.3",
                },
                capture_output=True, timeout=10,
            )
            if reject or wrong_attestation_tag or duplicate or wrong_digest or invalid_tag or no_gh or offline:
                self.assertFalse((root / "executions").exists(),
                                 "fixture binary ran despite a failed download or verification")
            if (reject or duplicate or symlink or wrong_digest or invalid_tag
                    or wrong_attestation_tag or no_gh or offline or architecture == "x86_64"):
                self.assertNotEqual(result.returncode, 0)
                if symlink:
                    self.assertIn(b"Invalid installation target", result.stderr)
                self.assertEqual((dest / "hrns").read_bytes(), initial)
                if symlink:
                    self.assertTrue(previous.is_symlink())
                else:
                    self.assertEqual(previous.read_bytes(), b"older")
            else:
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                self.assertEqual((dest / "hrns").read_bytes(), executable)
                self.assertEqual((root / "executions").read_text().splitlines(), ["--version", "--help"])
                self.assertEqual(previous.read_bytes(), b"older" if same_binary else b"old")

    def test_verified_update(self):
        self.exercise()

    def test_rejected_attestation_preserves_installation(self):
        self.exercise(reject=True)

    def test_duplicate_checksum_preserves_installation(self):
        self.exercise(duplicate=True)

    def test_symlink_preserves_installation(self):
        self.exercise(symlink=True)

    def test_wrong_checksum_preserves_installation(self):
        self.exercise(wrong_digest=True)

    def test_invalid_release_tag_preserves_installation(self):
        self.exercise(invalid_tag=True)


    def test_verified_macos_arm64_update(self):
        self.exercise(platform="Darwin", architecture="arm64")

    def test_unsupported_cpu_preserves_installation(self):
        self.exercise(architecture="x86_64")

    def test_same_binary_keeps_previous_backup(self):
        self.exercise(same_binary=True)

    def test_missing_gh_preserves_installation(self):
        self.exercise(no_gh=True)

    def test_failed_download_preserves_installation(self):
        self.exercise(offline=True)


    def test_attestation_for_different_tag_preserves_installation(self):
        self.exercise(wrong_attestation_tag=True)
