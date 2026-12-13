"""Evaluation assembly for ordinary Pi/OpenCode file tools plus native commands.

This module never chooses work, supplies continuation text, starts inference,
creates an executor, or changes a wallet. The caller owns those registered bounds.
"""
import json
from pathlib import Path
import time
from opencode_native_isolation import OpenCodeNativeSandbox
from pi_native_isolation import PiNativeSandbox
from opencode_server import private_server, private_get

PLUGIN = Path(__file__).resolve().parent/'opencode_native'


def attach(stack, adapter, config, directory, *, node=None, pi_package=None,
           process_started=None, trusted_plugins=(), goal_state_tool=False, allow_commands=True):
    """Attach a caller-owned native socket and bounded OS policy once.

    config is an existing parent-owned immutable transport config, outside the
    workspace/client write roots. OpenCode readiness must precede any inference.
    trusted_plugins is solely for registered qualification instrumentation.
    """
    if type(allow_commands) is not bool:
        raise ValueError('explicit command capability boolean required')
    if type(goal_state_tool) is not bool:
        raise ValueError('explicit goal tool boolean required')
    config = Path(config).resolve(strict=True)
    directory = Path(directory).resolve(strict=True)
    if adapter.arm == 'hrns':
        if trusted_plugins or node is not None or pi_package is not None or goal_state_tool:
            raise ValueError('native worker has no external client runtime')
        from common_worker_isolation import CommonWorkerSandbox
        return CommonWorkerSandbox(adapter,directory/'candidate.sb',allow_commands=allow_commands)
    if adapter.arm == 'pi':
        if trusted_plugins or node is None or pi_package is None:
            raise ValueError('registered Pi runtime required; no extra plugins')
        return PiNativeSandbox(adapter, node, pi_package, config, directory/'candidate.sb',goal_state_tool=goal_state_tool,allow_commands=allow_commands)
    if adapter.arm != 'opencode' or node is not None or pi_package is not None:
        raise ValueError('ordinary Pi/OpenCode client required')
    settings = json.loads(adapter.env['OPENCODE_CONFIG_CONTENT'])
    # Do not let an existing command override silently shadow this treatment.
    entries = settings.get('plugins', [])
    if any((isinstance(entry, dict) and entry.get('package') == str(PLUGIN))
           or entry == str(PLUGIN) for entry in entries):
        raise ValueError('native command plugin already configured')
    settings['plugins'] = [*entries, dict(package=str(PLUGIN), options=dict(config=str(config),allow_commands=allow_commands))]
    if goal_state_tool:
        goal_plugin=Path(__file__).resolve().parent/'goal_state_tool/opencode'
        if any((isinstance(entry,dict) and entry.get('package')==str(goal_plugin)) or entry==str(goal_plugin) for entry in entries):
            raise ValueError('goal state plugin already configured')
        settings['plugins'].append(dict(package=str(goal_plugin),options=dict(workspace=str(adapter.workspace))))
    adapter.env['OPENCODE_CONFIG_CONTENT'] = json.dumps(settings)
    boundary = OpenCodeNativeSandbox(adapter, config, directory/'candidate.sb', trusted_plugins=trusted_plugins,goal_state_tool=goal_state_tool,allow_commands=allow_commands)
    server_directory = directory/'server'
    server_directory.mkdir()
    url, environment = stack.enter_context(private_server(Path(adapter.binary), adapter.workspace,
        adapter.env, server_directory, mcp_name=None, process_started=process_started,
        command_wrapper=boundary.server_command))
    required=['hrns.native-command-evaluation']
    if goal_state_tool:required.append('hrns.explicit-goal-state-evaluation')
    ready={};deadline=time.monotonic()+10
    while True:
        inventory=private_get(url,environment,'/api/plugin')['data']
        for plugin_id in required:
            selected=[p for p in inventory if p.get('id')==plugin_id]
            if len(selected)>1:raise RuntimeError('duplicate required plugin; no inference allowed')
            if selected and selected[0].get('state')==dict(status='active'):ready[plugin_id]=selected[0]
            else:ready.pop(plugin_id,None)
        if len(ready)==len(required):break
        if time.monotonic()>=deadline:raise RuntimeError('required plugin readiness deadline; no inference allowed')
        time.sleep(.1)
    adapter.attach_private_server(url, environment['OPENCODE_SERVER_PASSWORD'])
    adapter.frozen(directory/'native-command-ready.json', dict(plugin=ready[required[0]],policy_sha256=boundary.sha256))
    if goal_state_tool:adapter.frozen(directory/'goal-state-ready.json',dict(plugin=ready[required[1]],policy_sha256=boundary.sha256))
    return boundary
