"""Hash rendered native frontend settings, never Docker argv or capability values."""
import hashlib
import json

FILES = {
    'codex': ('launch.json', 'mcp.json'),
    'pi': ('launch.json', 'command.json', 'models.json'),
    'opencode': ('launch.json', 'command.json'),
    'hrns': ('hrns.json',),
    'claude': ('launch.json', 'mcp.json', 'requested-model-policy.json'),
}


def rendered_bundle(configuration, directory, client, capability):
    def digest(raw):
        if capability and capability.encode() in raw:
            raise ValueError('rendered settings must not contain the gateway capability')
        return hashlib.sha256(raw).hexdigest()
    files = {}
    names=FILES[client]
    if client=="pi" and (directory/"pi-settings.json").exists():names=(*names,"pi-settings.json")
    for name in names:
        raw = (directory / name).read_bytes()
        json.loads(raw)  # Every registered setting artifact is JSON.
        files[name] = digest(raw)
    raw = json.dumps(configuration, sort_keys=True, separators=(',', ':')).encode()
    return dict(kind='rendered_frontend_v1', client=client, files=files, configuration_sha256=digest(raw))


def require_registered_bundle(expected, actual):
    if not isinstance(expected, dict) or expected != actual:
        raise ValueError('effective native frontend settings differ from registered bundle; candidate not started')


def common_launch_bundle(frontend, configuration, args, capability):
    """Hash all launch arguments after replacing owned ephemeral identities.

    No argv or capability is persisted. Settings files must not contain capability bytes.
    """
    bundle=rendered_bundle(configuration,frontend.directory,frontend.cell['frontend'],capability)
    replacements={str(frontend.directory.resolve()):'<RUN_DIR>',str(frontend.directory.absolute()):'<RUN_DIR>',
        frontend.candidate:'<CANDIDATE>',
        frontend.network:'<NETWORK>',frontend.relay:'<RELAY>',frontend.owner:'<OWNER>',
        frontend.workspace.name:'<WORKSPACE_VOLUME>'}
    if capability:replacements[capability]='<LOCAL_CAPABILITY>'
    normalized=[]
    for arg in args:
        for value,label in sorted(replacements.items(),key=lambda item:-len(item[0])):
            if value:arg=arg.replace(value,label)
        normalized.append(arg)
    bundle.update(kind='common_rendered_frontend_v2',argv_sha256=hashlib.sha256(json.dumps(normalized,separators=(',',':')).encode()).hexdigest(),
        prompt_sha256=hashlib.sha256(frontend.prompt.encode()).hexdigest())
    return bundle
