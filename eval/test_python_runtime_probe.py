import os
from pathlib import Path
import tempfile
import unittest

from python_runtime_probe import inventory


class RuntimeInventoryTests(unittest.TestCase):
    def test_symlink_and_hardlink_aliases_do_not_inflate_the_lower_bound(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            binary = root / "binary"
            binary.write_bytes(b"synthetic native file")
            (root / "symlink").symlink_to(binary)
            os.link(binary, root / "hardlink")
            result = inventory([binary, root / "symlink", root / "hardlink"])
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["bytes"], len(b"synthetic native file"))
            self.assertEqual(len(result[0]["sha256"]), 64)

    def test_special_files_oversize_and_unbounded_lists_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            os.mkfifo(root / "fifo")
            with self.assertRaises(ValueError):
                inventory([root / "fifo"])
            with (root / "large").open("wb") as stream:
                stream.truncate(64 * 1024 * 1024 + 1)
            with self.assertRaises(ValueError):
                inventory([root / "large"])
            with self.assertRaises(ValueError):
                inventory([root / "large"] * 1025)


if __name__ == "__main__":
    unittest.main()
