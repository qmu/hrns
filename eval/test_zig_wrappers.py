"""Cross compiler argument translation, without a Zig installation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ZigWrapperTests(unittest.TestCase):
    def test_wrappers_preserve_quoted_arguments_and_remove_only_rust_target_spelling(self):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        with tempfile.TemporaryDirectory(prefix="hrns-zig-wrapper-") as temporary:
            directory = Path(temporary)
            fake = directory / "fake-zig"
            fake.write_text(f"#!{sys.executable}\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n")
            fake.chmod(0o700)
            sentinel = directory / "must-not-exist"
            arguments = ["-I", "directory with spaces", "--target=aarch64-unknown-linux-musl",
                         f"$(touch {sentinel})", "quote'and\"double", "-nostartfiles", "input.o"]
            for wrapper, command in [("zig-cc-aarch64-musl", "cc"), ("zig-cxx-aarch64-musl", "c++"), ("zig-ar", "ar")]:
                result = subprocess.run([str(scripts / wrapper), *arguments],
                    env={"PATH": os.defpath, "HRNS_ZIG": str(fake)}, capture_output=True, check=True, timeout=5)
                expected = [command]
                if command != "ar":
                    expected += ["-target", "aarch64-linux-musl"]
                    expected += [arg for arg in arguments if arg != "--target=aarch64-unknown-linux-musl"]
                else:
                    expected += arguments
                self.assertEqual(json.loads(result.stdout), expected)
                self.assertFalse(sentinel.exists())


if __name__ == "__main__":
    unittest.main()
