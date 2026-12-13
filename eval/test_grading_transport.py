import inspect,json,tarfile,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from grading_transport import validate,verified,HOST,VOLUME
from container_worker import Workspace,ContainerError
from executor import execute,grading_volume,ExecutorError,command as original_command

class Transport(unittest.TestCase):
    def test_new_acceptance_cannot_pass_without_grading_transport_evidence(self):
        from test_four_client_acceptance import valid
        from four_client_acceptance import assess
        plan,row=valid('frame-repair-protocol-v2')
        self.assertEqual(assess(row,plan)['status'],'accepted')
        row.pop('grading_transport_verified')
        self.assertEqual(assess(row,plan)['status'],'inconclusive')
    def test_transport_is_explicit_for_new_tasks_and_legacy_default_stays_host(self):
        self.assertEqual(validate({},'frame-repair'),HOST)
        for mode in (HOST,VOLUME):self.assertEqual(validate({'grading_transport':mode},'frame-repair-protocol-v2'),mode)
        for plan,name in [({},'frame-repair-protocol-v2'),({'grading_transport':VOLUME},'frame-repair'),({'grading_transport':'other'},'frame-repair-protocol-v2')]:
            with self.assertRaises(ValueError):validate(plan,name)
    def test_receipt_requires_matching_source_limits_and_confirmed_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'grading-transport').mkdir();file=root/'grading-transport/receipt.json';source={'src/lib.rs':'a'*64}
            row=dict(kind=VOLUME,source_verified=True,cleanup_confirmed=True,source_mib=32,source_inodes=4096,
                grader_memory_mib=256,grader_wall_seconds=20,build_mib=32,image='image',source_read_only=True,source={'src/lib.rs':dict(sha256='a'*64,bytes=4)})
            plan=dict(grading_transport=VOLUME,rust_image='image');file.write_text(json.dumps(row));self.assertTrue(verified(plan,root,source))
            for key,value in [('cleanup_confirmed',False),('source_verified',False),('source_mib',64),('source_read_only','true'),('error_type','ValueError')]:
                file.write_text(json.dumps(dict(row,**{key:value})));self.assertFalse(verified(plan,root,source))
            file.write_text(json.dumps(row));self.assertFalse(verified(plan,root,{'src/lib.rs':'b'*64}))
            for item in [dict(sha256='a'*64),dict(sha256='a'*64,bytes=True),dict(sha256='a'*64,bytes=16*1024*1024+1)]:
                file.write_text(json.dumps(dict(row,source={'src/lib.rs':item})));self.assertFalse(verified(plan,root,source))
    def test_scoped_executor_route_is_read_only_exact_thread_local_and_reset(self):
        class Observed(Exception):pass
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);volume='hrns-workspace-'+'1'*32;owner='2'*64;calls=[]
            def command(*args,**kwargs):calls.append(inspect.signature(original_command).bind(*args,**kwargs).arguments);raise Observed()
            kwargs=dict(uid=501,gid=20,memory=256,wall=20,output_limit=65536,workspace_read_only=True,build_mib=32)
            def invoke():
                try:execute('/docker','image',root,['true'],**kwargs)
                except Observed:pass
            with patch('executor.command',side_effect=command):
                with grading_volume(root,'image',volume,owner):
                    with self.assertRaises(ExecutorError):execute('/docker','image',root,['true'],**dict(kwargs,workspace_read_only=False))
                    with self.assertRaises(ExecutorError):
                        with grading_volume(root,'image',volume,owner):pass
                    thread=threading.Thread(target=invoke);thread.start();thread.join()
                    self.assertIsNone(calls[-1]['workspace_volume'])
                    invoke();self.assertEqual(calls[-1]['workspace_volume'],volume);self.assertEqual(calls[-1]['owner'],owner)
                invoke();self.assertIsNone(calls[-1]['workspace_volume'])
    def test_partial_allocation_failure_retains_identity_without_claiming_cleanup(self):
        from grading_transport import grade
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp);root=directory/'source';root.mkdir();(root/'a.rs').write_text('source')
            def failed(workspace,*args,**kwargs):
                workspace.name='hrns-workspace-'+'3'*32
                raise RuntimeError('allocation unknown')
            with patch('grading_transport.Workspace.__init__',new=failed),patch('grading_transport.Docker'),patch('grading_transport.Workspace.close') as close:
                with self.assertRaises(RuntimeError):
                    grade(dict(grading_transport=VOLUME,docker='/docker',helper_image='helper',rust_image='image'),
                        'frame-repair-protocol-v2',root,directory,lambda *args:None)
                close.assert_not_called()
            receipt=json.loads((directory/'grading-transport/receipt.json').read_text())
            self.assertEqual(receipt['volume'],'hrns-workspace-'+'3'*32)
            self.assertFalse(receipt['cleanup_confirmed']);self.assertFalse(receipt['source_verified'])

    def test_binary_seeding_preserves_bytes_modes_and_refuses_changed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'source';root.mkdir();asset=root/'payload.bin';asset.write_bytes(b'\x00\xff\n');asset.chmod(0o700)
            private=Path(tmp)/'private';private.mkdir();seen={};removed=[];mutate=False
            class Docker:
                def run(self,args,**kwargs):
                    if args[0]=='cp':
                        with tarfile.open(fileobj=kwargs['input_file'],mode='r') as archive:
                            row=archive.getmember('payload.bin');seen.update(data=archive.extractfile(row).read(),mode=row.mode)
                        if mutate:asset.write_bytes(b'changed')
                    return b''
            workspace=Workspace.__new__(Workspace);workspace.uid=501;workspace.gid=20;workspace.directory=private;workspace.docker=Docker();workspace.helper_image="helper"
            workspace.create=lambda *args,**kwargs:'owned';workspace.remove=removed.append
            workspace.seed(root,binary=True);self.assertEqual(seen['data'],b'\x00\xff\n');self.assertEqual(seen['mode']&0o111,0o100)
            mutate=True
            with self.assertRaises(ContainerError):workspace.seed(root,binary=True)
            self.assertEqual(removed,['owned','owned'])

if __name__=='__main__':unittest.main()
