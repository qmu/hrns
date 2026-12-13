"""Offline Full terminal checks for model choices and private preferences."""
import json
from pathlib import Path
import tempfile
import unittest

from test_native_terminal import Terminal


class ReplanModelTests(unittest.TestCase):
    def test_arbitrary_model_and_effort_are_saved_and_listed_after_restart(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-model-") as tmp:
            base=Path(tmp)
            root=base/"workspace"
            root.mkdir()
            fixture=base/"fixture.json"
            fixture.write_text(json.dumps([{"role":"assistant","content":"ok"}]))
            first=Terminal(root,fixture,home=base)
            try:
                first.wait("待機")
                first.send("/model foo-bar:high\r")
                first.wait("モデルを foo-bar に切り替えました")
                first.send("go\r")
                first.wait("ok",seconds=20)
                first.wait_wrapped("入力 未報告",seconds=20)
                rows=first.screen().splitlines()
                self.assertIn("入力", rows[-2])
                self.assertNotIn("あなた: ", first.screen())
                self.assertNotIn("◆ hrns  ok", first.screen())
            finally:
                first.close()
            self.assertEqual(json.loads((base/".config/hrns/config.json").read_text()),
                             {"model":"foo-bar","effort":"high"})
            self.assertIn("foo-bar",json.loads((base/".config/hrns/models.json").read_text()))
            second=Terminal(root,fixture,home=base)
            try:
                second.wait("待機")
                start=len(second.data)
                second.send("/model\r")
                second.wait("foo-bar",start=start)
            finally:
                second.close()
            override=Terminal(root,fixture,("-m","cli-model"),home=base)
            try:
                override.wait("待機")
                override.wait_wrapped("cli-model")
            finally:
                override.close()

    def test_unknown_preference_key_prevents_tui_start(self):
        with tempfile.TemporaryDirectory(prefix="hrns-m1-model-") as tmp:
            base=Path(tmp)
            root=base/"workspace"
            root.mkdir()
            settings=base/".config/hrns"
            settings.mkdir(parents=True)
            config=settings/"config.json"
            config.write_text('{"model":"foo","api_key":"must not load"}')
            config.chmod(0o600)
            terminal=Terminal(root,None,home=base)
            try:
                terminal.wait("unknown UI preference: api_key")
                self.assertNotEqual(terminal.finish(),0)
            finally:
                terminal.close()


if __name__=="__main__":
    unittest.main()
