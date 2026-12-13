"""Kill the native parent during executable transfer; no real model inference."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import unittest

import test_native_ssh_recovery as recovery

BIN = recovery.BIN


class NativeSshBootstrapTests(unittest.TestCase):
    setUp = recovery.NativeSshRecoveryTests.setUp
    stop_all = recovery.NativeSshRecoveryTests.stop_all
    configure = recovery.NativeSshRecoveryTests.configure
    until = recovery.NativeSshRecoveryTests.until
    journal = recovery.NativeSshRecoveryTests.journal
    restart = recovery.NativeSshRecoveryTests.restart
    enqueue = recovery.NativeSshRecoveryTests.enqueue
    state = recovery.NativeSshRecoveryTests.state
    daemon = recovery.NativeSshRecoveryTests.daemon
    remote_command = recovery.NativeSshRecoveryTests.remote_command
    remote_read = recovery.NativeSshRecoveryTests.remote_read

    def interrupted_copy(self):
        marker=self.base/'copy-started';release=self.base/'release-copy';done=self.base/'copy-ended'
        late_status=self.base/'late-copy-status'
        transport=self.base/'partial-scp'
        write='printf partial-binary > "$hrns_dest"'
        if os.environ.get('HRNS_SSH_HOST'):
            write='/usr/bin/ssh -T -o BatchMode=yes -o ConnectTimeout=5 '+shlex.quote(self.target['host'])+' "printf partial-binary > \'$hrns_dest\'"'
        transport.write_text('#!/bin/sh\nfor arg do last="$arg"; done\nhrns_dest=${last#*:}\n'+write+' || exit 90\n'
            +'touch '+shlex.quote(str(marker))+'\ni=0\nwhile test ! -e '+shlex.quote(str(release))+' && test "$i" -lt 300; do /bin/sleep .05; i=$((i+1)); done\n'
            +write.replace('printf partial-binary >','printf late >>')+'\nprintf %s "$?" > '+shlex.quote(str(late_status))+'\n'
            +'touch '+shlex.quote(str(done))+'\nexit 91\n')
        transport.chmod(0o700)
        self.target['scp']=str(transport)
        def end_copy():
            release.touch()
            if marker.exists(): self.until(done.exists,seconds=5)
        self.addCleanup(end_copy)
        self.configure()
        initial=self.base/'prepare.json'
        initial.write_text(json.dumps([recovery.call('deploy_harness',dict(objective='must not start',
            plugins=[],remote='pi',preset='minimum',write=True,max_requests=1,max_total_tokens=1000))]))
        self.enqueue('interrupted')
        first=subprocess.Popen([str(BIN),'--daemon',str(self.queue),'--root',str(self.root),
            '--config',str(self.config),'--fixture',str(initial)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=self.env)
        self.processes.append(first)
        self.until(marker.exists)
        record=self.journal()
        self.assertEqual((record['version'],record['phase'],record['status']),(2,'bootstrap','pending'))
        base=Path(record['base'])
        self.addCleanup(lambda:self.remote_command('rm -rf -- '+shlex.quote(str(base))))
        self.assertEqual(self.remote_read(base,'hrns'),b'partial-binary')
        self.assertEqual(self.remote_command('test ! -e '+shlex.quote(str(base/'task.json'))).returncode,0)
        first.kill();first.communicate(timeout=5)
        return base, release

    def test_sigkill_during_copy_is_reclaimed_before_next_job(self):
        base,release=self.interrupted_copy()
        self.enqueue('fresh')
        second=self.daemon(fixture=True)
        self.until(lambda:self.journal()['status']=='removed',seconds=20)
        self.assertTrue(self.journal()['recovered'])
        self.assertFalse(self.journal()['automatic_replay'])
        self.assertEqual(self.remote_command('test ! -e '+shlex.quote(str(base))).returncode,0)
        release.touch()
        self.until((self.base/'copy-ended').exists)
        self.assertNotEqual((self.base/'late-copy-status').read_text(),'0')
        self.assertEqual(self.remote_command('test ! -e '+shlex.quote(str(base))).returncode,0)
        self.until(lambda:len(self.state()['jobs'])==2 and self.state()['jobs'][1]['status']=='returned')
        self.assertEqual(self.state()['jobs'][0]['status'],'unknown')
        self.assertEqual((self.root/'fresh.txt').read_text(),'new work')
        self.assertEqual(json.loads((self.root/'.hrns/native-scratch.record').read_text())['status'],'removed')
        self.assertIsNone(second.poll())

    def local_only(self):
        if os.environ.get('HRNS_SSH_HOST'):
            self.skipTest('ownership fault controls use local fixture transport')

    def test_changed_machine_identity_refuses_even_absent_bundle(self):
        self.local_only()
        base,_=self.interrupted_copy()
        self.remote_command('rm -rf -- '+shlex.quote(str(base)))
        record=self.journal();identity=record['host_identity']['id']
        record['host_identity']['id']=('0' if identity[0]!='0' else '1')+identity[1:]
        (self.root/'.hrns/native-ssh.record').write_text(json.dumps(record))
        self.assertNotEqual(self.restart().returncode,0)
        self.assertEqual(self.journal()['status'],'pending')
        self.assertFalse((self.root/'fresh.txt').exists())

    def test_wrong_owner_preserves_partial_binary_and_blocks_new_work(self):
        self.local_only()
        base,_=self.interrupted_copy()
        (base/'deployment-owner').write_text('b'*64)
        self.assertNotEqual(self.restart().returncode,0)
        self.assertEqual((base/'hrns').read_bytes(),b'partial-binary')
        self.assertEqual(self.journal()['status'],'pending')
        self.assertFalse((self.root/'fresh.txt').exists())

    def test_symlink_bundle_preserves_unrelated_directory(self):
        self.local_only()
        base,_=self.interrupted_copy()
        moved=self.base/'unrelated'
        base.rename(moved);base.symlink_to(moved,target_is_directory=True)
        self.assertNotEqual(self.restart().returncode,0)
        self.assertEqual((moved/'hrns').read_bytes(),b'partial-binary')
        self.assertEqual(self.journal()['status'],'pending')

    def test_linked_owner_marker_is_not_cleanup_authority(self):
        self.local_only()
        base,_=self.interrupted_copy()
        linked=self.base/'owner-link';os.link(base/'deployment-owner',linked)
        self.assertNotEqual(self.restart().returncode,0)
        self.assertTrue((base/'hrns').exists())
        self.assertTrue(linked.exists())
        self.assertEqual(self.journal()['status'],'pending')

    def test_missing_machine_identity_stops_before_allocation_and_copy(self):
        self.local_only()
        calls=self.base/'identity-probes';copied=self.base/'copied'
        Path(self.target['ssh']).write_text('#!/bin/sh\nprintf x >> '+shlex.quote(str(calls))+"\nprintf '501\\nLinux\\nuninitialized\\n'\n")
        Path(self.target['scp']).write_text('#!/bin/sh\ntouch '+shlex.quote(str(copied))+'\nexit 90\n')
        plugin="""hrns.tool{name='check',description='Check failed preparation',parameters=hrns.object({},{}),run=function()
          local ok,err=pcall(hrns.delegate,{version=1,id='remote',invocation_id='one',objective='must not start',
            capabilities={write=true,exec=false}}, {inputs=hrns.array({}),outputs=hrns.array({})},
            {remote='pi',preset='minimum',plugins=hrns.array({})})
          assert(not ok and tostring(err):find('bootstrap identity'),tostring(err));return 'refused'
        end}"""
        recovery.ssh_controls.NativeSshTests.run_parent(self,plugin,[recovery.call('check',{}),recovery.ssh_controls.finish([])])
        self.assertEqual(calls.read_text(),'x')
        self.assertFalse(copied.exists())
        self.assertFalse((self.root/'.hrns/native-ssh.record').exists())


if __name__=='__main__': unittest.main()
