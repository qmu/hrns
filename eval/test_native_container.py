"""Check local Docker build inputs without a daemon."""
from pathlib import Path
import re
import shlex
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ContainerTests(unittest.TestCase):
    def test_local_inputs_exist_and_are_allowed(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        allow = set((ROOT / ".dockerignore").read_text().splitlines())
        paths = set()
        for line in dockerfile.splitlines():
            if line.startswith("COPY ") and not line.startswith("COPY --"):
                paths.update(shlex.split(line)[1:-1])
        paths.update(re.findall(r"\blua/[\w-]+\.lua\b", dockerfile))
        self.assertIn("build.rs", paths)
        self.assertNotIn(".", paths)
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).exists())
                self.assertTrue(
                    "!" + path in allow
                    or "!" + path + "/" in allow
                    or any(
                        entry.endswith("/**") and path.startswith(entry[1:-2])
                        for entry in allow
                    )
                )

    def test_runtime_images_have_non_root_identity(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        for target in ("runtime", "coding"):
            stage = re.search(rf"(?m)^FROM .* AS {target}\n([\s\S]*?)(?=^FROM |\Z)", dockerfile)
            self.assertIsNotNone(stage)
            self.assertIn("USER 65532:65532", stage[1])
