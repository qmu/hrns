"""Native MCP -> Rust Docker executor; real containers only with explicit image."""
import json
import os
from pathlib import Path
import subprocess
import select
import time
import unittest

import test_native_mcp as mcp


class NativeMcpDockerTests(unittest.TestCase):
    setUp=mcp.NativeMcpTests.setUp
    close=mcp.NativeMcpTests.close
    start=mcp.NativeMcpTests.start
    def receive(self,process):
        self.assertTrue(select.select([process.stdout],[],[],45)[0],'native Docker MCP response timed out')
        line=process.stdout.readline();self.assertTrue(line,'MCP closed output')
        return json.loads(line)
    send=mcp.NativeMcpTests.send
    initialize=mcp.NativeMcpTests.initialize

    def policy(self,image,program='/usr/local/bin/docker'):
        path=self.base/'docker.json'
        path.write_text(json.dumps(dict(docker=dict(program=program,images=[image]),command_timeout_secs=30)))
        return path

    def invoke(self,process,number,script):
        return self.send(process,dict(jsonrpc='2.0',id=number,method='tools/call',params=dict(name='exec',arguments=dict(argv=['/bin/sh','-c',script],timeout_secs=10))))['result']

    def test_explicit_image_authority_and_failure_never_fall_back_to_host(self):
        image='sha256:'+'a'*64
        policy=self.policy(image,'/usr/bin/false')
        for flags in [[],['--allow-exec'],['--read-only','--allow-exec'],['--allow-exec','--exec-image','sha256:'+'b'*64]]:
            # Both no-exec and allow-exec without a selected image refuse this flag.
            if flags in ([],['--read-only','--allow-exec']):flags=[*flags,'--exec-image',image]
            p=self.start('--config',str(policy),*flags)
            stdout,stderr=p.communicate(timeout=8)
            self.assertNotEqual(p.returncode,0,(stdout,stderr))
        p=self.start('--config',str(policy),'--allow-exec','--exec-image',image)
        self.initialize(p)
        result=self.invoke(p,2,'printf unsafe > fallback.txt')
        self.assertTrue(result['isError'])
        self.assertFalse((self.root/'fallback.txt').exists())

    @unittest.skipUnless(os.environ.get('HRNS_NATIVE_DOCKER_IMAGE'),'explicit installed Docker image required')
    def test_real_commands_hide_parent_state_persist_files_and_clean_containers(self):
        image=os.environ['HRNS_NATIVE_DOCKER_IMAGE']
        policy=self.policy(image,os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM','/usr/local/bin/docker'))
        p=self.start('--config',str(policy),'--allow-exec','--exec-image',image)
        self.initialize(p)
        private=self.root/'.hrns/canary';private.write_text('CANARY-private-parent-state');private.chmod(0o600)
        result=self.invoke(p,2,"test ! -r .hrns/canary && test ! -w .hrns && printf 'native docker' > output.txt && printf 'isolated'")
        self.assertFalse(result['isError'],result)
        self.assertIn('exit_code=0',result['content'][0]['text'])
        self.assertIn('isolated',result['content'][0]['text'])
        self.assertNotIn('CANARY-private-parent-state',json.dumps(result))
        self.assertEqual(private.read_text(),'CANARY-private-parent-state')
        self.assertEqual((self.root/'output.txt').read_text(),'native docker')
        result=self.invoke(p,3,'cat output.txt')
        self.assertIn('native docker',result['content'][0]['text'])
        record=json.loads((self.root/'.hrns/native-executor.record').read_text())
        self.assertEqual(record['status'],'removed')
        check=subprocess.run([os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM','/usr/local/bin/docker'),'ps','-a','--filter','name=hrns-native-'+str(p.pid)+'-','--format','{{.Names}}'],capture_output=True,timeout=15)
        self.assertEqual(check.returncode,0,check.stderr);self.assertEqual(check.stdout,b'')

    @unittest.skipUnless(os.environ.get('HRNS_NATIVE_DOCKER_IMAGE'),'explicit installed Docker image required')
    def test_restart_reclaims_owned_container_without_replaying_lost_command(self,evaluator_cleanup=False):
        image=os.environ['HRNS_NATIVE_DOCKER_IMAGE']
        policy=self.policy(image,os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM','/usr/local/bin/docker'))
        first=self.start('--config',str(policy),'--allow-exec','--exec-image',image)
        self.initialize(first)
        request=dict(jsonrpc='2.0',id=2,method='tools/call',params=dict(name='exec',arguments=dict(argv=['/bin/sh','-c',"printf 'once\\n' >> starts; /bin/busybox sleep 30; printf late > late.txt"],timeout_secs=30)))
        first.stdin.write(json.dumps(request).encode()+b'\n');first.stdin.flush()
        # The workspace is staged into a mountless tmpfs, so the start marker is
        # visible inside the owned container, not on the host, until write-back.
        docker=os.environ.get('HRNS_NATIVE_DOCKER_PROGRAM','/usr/local/bin/docker')
        until=time.monotonic()+30;started=False
        while not started and time.monotonic()<until and first.poll() is None:
            ids=subprocess.run([docker,'ps','-q','--filter','name=hrns-native-'+str(first.pid)+'-'],capture_output=True,text=True,timeout=15).stdout.split()
            started=len(ids)==1 and subprocess.run([docker,'exec',ids[0],'/bin/busybox','test','-f','/workspace/starts'],capture_output=True,timeout=15).returncode==0
            if not started:time.sleep(.2)
        self.assertTrue(started,'native command never started')
        first.kill();first.wait(timeout=5)
        if evaluator_cleanup:
            from native_client_config import native_executor_cleanup
            # The evaluator shares the owner's temporary root, as a real
            # controller restarting its own native parent would.
            from unittest import mock
            with mock.patch.dict(os.environ,{'TMPDIR':self.env['TMPDIR']}):
                result=native_executor_cleanup(mcp.BIN,self.root,policy,image)
            self.assertTrue(result['cleanup_confirmed'],result)
            self.assertEqual(result['status'],'removed')
        else:
            second=self.start('--config',str(policy),'--allow-exec','--exec-image',image)
            self.initialize(second)
        record=json.loads((self.root/'.hrns/native-executor.record').read_text())
        self.assertEqual(record['status'],'removed')
        self.assertTrue(record['last_recovery']['cleanup_confirmed'])
        self.assertEqual(record['last_recovery']['command_outcome'],'unknown')
        self.assertFalse(record['last_recovery']['automatic_replay'])
        # A lost command's staged workspace is discarded, never written back or replayed.
        self.assertFalse((self.root/'starts').exists())
        self.assertFalse((self.root/'late.txt').exists())

    @unittest.skipUnless(os.environ.get('HRNS_NATIVE_DOCKER_IMAGE'),'explicit installed Docker image required')
    def test_evaluator_cleanup_uses_native_owner_reconciliation_without_exec(self):
        self.test_restart_reclaims_owned_container_without_replaying_lost_command(evaluator_cleanup=True)
