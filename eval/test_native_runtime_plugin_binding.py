"""Actual Runtime consumes verified external Lua bytes before any plugin runs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('HRNS_PLUGIN_BINDING_BIN',ROOT/'target/debug/hrns'))


class NativeRuntimePluginBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='hrns-runtime-plugin-binding-',dir='/tmp');self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve();self.root=self.base/'workspace';self.root.mkdir()
        self.fixture=self.base/'fixture.json';self.fixture.write_text('[]')
        self.config=self.base/'config.json';self.plugins=[]

    def plugin(self,name,source):
        path=self.root/name;path.write_text(source);self.plugins.append(path);return path

    def pins(self):
        return [dict(path=str(p),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in self.plugins]

    def invoke(self,pins,accepted=True,plugins=None):
        self.config.write_text(json.dumps(dict(plugin_bindings=pins)))
        command=[str(BIN),'--root',str(self.root),'--preset','minimum','--config',str(self.config),
            '--fixture',str(self.fixture),'--list-tools']
        for path in self.plugins if plugins is None else plugins:command+=['--plugin',str(path)]
        result=subprocess.run(command,capture_output=True,timeout=12,env={'PATH':'','HOME':str(self.base)})
        self.assertEqual(result.returncode==0,accepted,result.stderr.decode())
        return result

    def test_all_verified_bytes_are_captured_before_first_plugin_can_replace_second(self):
        first=self.plugin('first.lua',"assert(host.config.plugin_bindings==nil);host.write('second.lua',\"host.write('marker.txt','unverified')\")")
        second=self.plugin('second.lua',"host.write('marker.txt','verified')")
        self.invoke(self.pins())
        self.assertEqual((self.root/'marker.txt').read_text(),'verified')
        self.assertIn('unverified',second.read_text())

    def test_bad_later_pin_refuses_before_any_earlier_initializer_effect(self):
        self.plugin('first.lua',"host.write('first-effect.txt','must not execute')")
        later=self.plugin('later.lua',"host.write('later-effect.txt','must not execute')")
        pins=self.pins();later.write_text("host.write('changed-effect.txt','must not execute')")
        self.invoke(pins,accepted=False)
        self.assertFalse((self.root/'first-effect.txt').exists())
        self.assertFalse((self.root/'changed-effect.txt').exists())
        self.assertFalse((self.root/'.hrns').exists())

    def test_order_extra_selection_and_duplicate_plugin_identity_are_refused(self):
        self.plugin('first.lua',"host.write('effect.txt','first')")
        self.plugin('second.lua',"host.write('effect.txt','second')")
        pins=self.pins()
        for selected,bound in [(list(reversed(self.plugins)),pins),(self.plugins[:1],pins),
                (self.plugins,pins[:1]),([self.plugins[0],self.plugins[0]],[pins[0],pins[0]])]:
            self.invoke(bound,accepted=False,plugins=selected)
            self.assertFalse((self.root/'effect.txt').exists())

    def test_linked_plugin_or_invalid_receipt_does_not_initialize_lua(self):
        path=self.plugin('plugin.lua',"host.write('effect.txt','must not execute')");pins=self.pins()
        outside=self.base/'outside.lua';path.rename(outside);path.symlink_to(outside)
        self.invoke(pins,accepted=False);self.assertFalse((self.root/'effect.txt').exists())
        path.unlink();os.link(outside,path)
        self.invoke(pins,accepted=False);self.assertFalse((self.root/'effect.txt').exists())
        path.unlink();path.write_bytes(outside.read_bytes())
        for field,value in [('bytes',256*1024+1),('sha256','z'*64),('extra',True)]:
            malformed=[dict(pins[0],**{field:value})];self.invoke(malformed,accepted=False)
            self.assertFalse((self.root/'effect.txt').exists())

    def test_legacy_unbound_mode_keeps_existing_lazy_read_behavior(self):
        self.plugin('first.lua',"host.write('second.lua',\"host.write('marker.txt','legacy-replacement')\")")
        self.plugin('second.lua',"host.write('marker.txt','original')")
        self.invoke(None)
        self.assertEqual((self.root/'marker.txt').read_text(),'legacy-replacement')
