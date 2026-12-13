"""Client v3 deployment-file verification. Synthetic manifests, no active-engine claim."""
import hashlib
import os
import json
import unittest
import test_native_coordinator_local_binding as local
canonical=local.canonical


class NativeCoordinatorMaterialTests(unittest.TestCase):
    save_registry=local.NativeCoordinatorLocalBindingTests.save_registry
    setUp=local.NativeCoordinatorLocalBindingTests.setUp
    write_policy=local.NativeCoordinatorLocalBindingTests.write_policy
    invoke=local.NativeCoordinatorLocalBindingTests.invoke
    fresh=local.NativeCoordinatorLocalBindingTests.fresh
    state=local.NativeCoordinatorLocalBindingTests.state
    observe=local.NativeCoordinatorLocalBindingTests.observe
    bound_job=local.NativeCoordinatorLocalBindingTests.bound_job
    publish_bound=local.NativeCoordinatorLocalBindingTests.publish_bound

    def prepare_materials(self):
        self.deployment=self.base/'deployment';self.deployment.mkdir()
        self.members={};self.manifests={};self.docs={};declarations={}
        for kind,directory,name,content in [('runtime_source_sha256','source','main.rs',b'fn main() {}\n'),
                ('plugins_sha256','plugins','plugin.lua',b'return {}\n')]:
            root=self.deployment/directory;root.mkdir();member=root/name;member.write_bytes(content)
            manifest=self.deployment/(directory+'-manifest.json')
            data=canonical(dict(version=1,files={name:dict(bytes=len(content),sha256=hashlib.sha256(content).hexdigest())}))
            manifest.write_bytes(data);manifest.chmod(0o600)
            self.profile[kind]=hashlib.sha256(data).hexdigest()
            declarations[kind]=dict(root=str(root),manifest=str(manifest))
            self.members[kind]=(member,content);self.manifests[kind]=manifest
        for kind,value in [('capabilities_sha256',dict(tools=['read'])),('actions_sha256',dict(actions=[]))]:
            path=self.deployment/(kind+'.json');data=canonical(value);path.write_bytes(data);path.chmod(0o600)
            self.profile[kind]=hashlib.sha256(data).hexdigest();declarations[kind]=dict(path=str(path));self.docs[kind]=(path,data)
        self.policy['version']=3;self.policy['local_binding']['materials']=declarations

    def test_verified_materials_allow_registered_enqueue_claim_and_read(self):
        local.NativeCoordinatorLocalBindingTests.test_registered_snapshot_claim_and_read_match_checked_local_profile(self)

    def test_source_and_plugin_changes_missing_links_refuse_before_transport(self):
        for kind,(member,original) in self.members.items():
            outside=self.deployment/(kind+'-outside');outside.write_bytes(original)
            for condition in ('changed','missing','symlink','hardlink'):
                member.unlink()
                if condition=='changed':member.write_bytes(b'changed bytes')
                elif condition=='symlink':member.symlink_to(outside)
                elif condition=='hardlink':os.link(outside,member)
                self.invoke(self.observe(),accepted=False)
                self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())
                if member.exists() or member.is_symlink():member.unlink()
                member.write_bytes(original)
        self.invoke(self.observe());self.assertEqual(self.state()['counter'],1)

    def test_capability_action_documents_are_pinned_not_accepted_from_changed_json(self):
        for path,original in self.docs.values():
            path.write_bytes(canonical(dict(unregistered_permission=True)))
            self.invoke(self.observe(),accepted=False)
            self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())
            path.write_bytes(original)
        self.invoke(self.observe());self.assertEqual(self.state()['counter'],1)

    def test_manifest_traversal_and_workspace_material_overlap_refuse_even_fresh_init(self):
        manifest=self.manifests['runtime_source_sha256'];original=manifest.read_bytes()
        invalid=canonical(dict(version=1,files={'../escape':dict(bytes=0,sha256=hashlib.sha256(b'').hexdigest())}))
        manifest.write_bytes(invalid);self.policy['local_binding']['profile']['runtime_source_sha256']=hashlib.sha256(invalid).hexdigest()
        self.write_policy();root=self.fresh('bad-manifest')
        self.invoke(initialize=True,root=root,accepted=False);self.assertFalse((root/'.hrns').exists())
        manifest.write_bytes(original);self.profile['runtime_source_sha256']=hashlib.sha256(original).hexdigest()
        self.policy['local_binding']['materials']['runtime_source_sha256']['root']=str(self.workspace)
        self.write_policy();root=self.fresh('overlapping-material')
        self.invoke(initialize=True,root=root,accepted=False);self.assertFalse((root/'.hrns').exists())
        self.assertFalse(self.calls.exists())

    def test_material_changed_after_applied_publication_stays_issued_until_fresh_lookup(self):
        _,grant,running=self.bound_job();record=self.root/'.hrns/rpc-queue-workspace.json'
        self.mode.write_text('change-material-publish')
        self.publish_bound(running,grant,1,'applied-material-claim',accepted=False)
        self.assertEqual(self.state()['counter'],4);self.assertEqual(self.state()['outcome'],'issued')
        self.assertEqual(json.loads(record.read_bytes())['revision'],2)
        member,original=self.members['plugins_sha256'];member.write_bytes(original);self.mode.write_text('normal')
        result=self.invoke(dict(operation='queue_publication',workspace_id='workspace',publication_id='applied-material-claim'))
        self.assertEqual(result['result']['receipt']['revision'],2);self.assertEqual(self.state()['counter'],5)
        self.assertEqual(json.loads(record.read_bytes())['revision'],2)

    def test_replacing_material_root_with_identical_files_cannot_reuse_client_state(self):
        member,original=self.members['plugins_sha256'];root=member.parent
        previous=self.deployment/'plugins-original';root.rename(previous);root.mkdir();(root/member.name).write_bytes(original)
        self.invoke(self.observe(),accepted=False)
        self.assertEqual(self.state()['counter'],0);self.assertFalse(self.calls.exists())
        replacement=self.deployment/'plugins-replacement';root.rename(replacement);previous.rename(root)
        self.invoke(self.observe());self.assertEqual(self.state()['counter'],1)
