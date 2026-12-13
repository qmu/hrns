"""One registered real-model Full TUI run on an isolated clone of hrns."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from test_native_terminal import Terminal
from receipt_io import read_receipt

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def controller_git_environment(home):
    return dict(PATH=os.defpath, HOME=str(home), GIT_CONFIG_GLOBAL='/dev/null',
                GIT_CONFIG_NOSYSTEM='1', GIT_OPTIONAL_LOCKS='0')


def protect_git_baseline(workspace, directory):
    """Freeze trusted metadata before candidate execution; never reopen its .git."""
    workspace = Path(workspace).resolve(strict=True)
    directory = Path(directory).resolve(strict=True)
    program = Path(shutil.which('git')).resolve(strict=True)
    if directory.is_relative_to(workspace) or program.is_relative_to(workspace):
        raise ValueError('controller Git state and executable must stay outside candidate')
    private = directory / 'controller.git'
    shutil.copytree(workspace / '.git', private)
    return program, private, digest(program)


def protected_git_output(workspace, protected, arguments, limit=16*1024*1024):
    program, private, expected = protected
    if digest(program) != expected:
        raise ValueError('controller Git executable changed')
    command = [str(program), '--no-pager', '--git-dir', str(private), '--work-tree', str(workspace),
        '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
        '-c', 'core.attributesFile=/dev/null', *arguments]
    environment = controller_git_environment(private.parent)
    with tempfile.TemporaryFile(dir=private.parent) as output, tempfile.TemporaryFile(dir=private.parent) as errors:
        process = subprocess.Popen(command, stdout=output, stderr=errors, env=environment,
                                   start_new_session=True)
        deadline = time.monotonic()+15
        try:
            while process.poll() is None:
                if os.fstat(output.fileno()).st_size > limit or os.fstat(errors.fileno()).st_size > limit:
                    raise ValueError('controller Git output exceeds bound')
                if time.monotonic() > deadline:
                    raise TimeoutError('controller Git observation deadline exceeded')
                time.sleep(.025)
            if os.fstat(output.fileno()).st_size > limit or os.fstat(errors.fileno()).st_size > limit:
                raise ValueError('controller Git output exceeds bound')
            if process.returncode:
                errors.seek(0)
                raise RuntimeError('controller Git observation failed: '+errors.read(4096).decode(errors='replace'))
            output.seek(0)
            return output.read(limit)
        finally:
            if process.poll() is None:
                try:os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:pass
                process.wait(timeout=5)


def acceptance_verdict(execution_checks, functional_grade, final_status):
    """Independent acceptance, separate from runner completion and model claims.

    None means unobserved. A model's completed claim is never a functional grade.
    This helper does not regrade historical runs.
    """
    if any(value is False for value in execution_checks.values()) or functional_grade is False:
        return 'fail'
    if final_status in ('partial', 'blocked', 'failed', 'cancelled'):
        return 'fail'
    if (not execution_checks or any(value is not True for value in execution_checks.values())
            or functional_grade is not True or final_status != 'completed'):
        return 'inconclusive'
    return 'pass'


def isolated_executor_command(binary, workspace, socket_path, execution):
    fields = {'kind', 'docker', 'docker_sha256', 'image', 'wall_seconds', 'memory_mib',
              'workspace_mib', 'workspace_inodes'}
    if not isinstance(execution, dict) or set(execution) != fields or execution['kind'] != 'native_docker':
        raise ValueError('invalid frozen execution profile')
    docker = Path(execution['docker'])
    if (not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK)
            or docker.resolve().is_relative_to(Path(workspace).resolve())
            or digest(docker) != execution['docker_sha256']):
        raise ValueError('Docker executable differs from frozen profile')
    image = execution['image']
    if not isinstance(image, str) or len(image) != 71 or not image.startswith('sha256:') or any(
            value not in '0123456789abcdef' for value in image[7:]):
        raise ValueError('executor image must be pinned')
    limits = {'wall_seconds': (1, 3600), 'memory_mib': (16, 2048),
              'workspace_mib': (1, 1024), 'workspace_inodes': (16, 1048576)}
    for key, (low, high) in limits.items():
        if type(execution[key]) is not int or not low <= execution[key] <= high:
            raise ValueError('invalid executor limit: ' + key)
    return [str(binary), 'executor-serve', '--root', str(workspace), '--socket', str(socket_path),
            '--docker', str(docker), '--image', image, '--wall', str(execution['wall_seconds']),
            '--memory-mib', str(execution['memory_mib']), '--workspace-quota-mib', str(execution['workspace_mib']),
            '--workspace-quota-inodes', str(execution['workspace_inodes'])]


def broker_budget_files(base, grant_root=None):
    """Discover legacy budgets and validated native durable grant references."""
    budgets = set(base.glob('hrns-terminal-*/broker/budget.json'))
    if grant_root is not None:
        grant_root = Path(grant_root).absolute()
        for reference in base.glob('hrns-terminal-*/budget-grant.json'):
            receipt = read_receipt(reference)
            if set(receipt) != {'budget_directory'} or not isinstance(receipt['budget_directory'], str):
                raise ValueError('invalid broker grant reference')
            directory = Path(receipt['budget_directory'])
            if not directory.is_absolute() or '..' in directory.parts:
                raise ValueError('invalid broker grant directory')
            relative = directory.relative_to(grant_root)
            if len(relative.parts) != 2:
                raise ValueError('invalid broker grant depth')
            for checked in (grant_root, grant_root / relative.parts[0], directory):
                info = checked.lstat()
                if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                        or info.st_mode & 0o077):
                    raise ValueError('unsafe broker grant directory')
            budget = directory / 'budget.json'
            if budget.exists():
                read_receipt(budget)
                budgets.add(budget)
    return sorted(budgets)


def broker_failure_kind(budget_path):
    path = budget_path.parent / 'provider-error.json'
    if not path.exists():
        return None
    receipt = read_receipt(path)
    kind = receipt.get('kind')
    number = receipt.get('request_number')
    if (not isinstance(kind, str) or not kind or len(kind) > 48
            or not all(char.isascii() and (char.islower() or char == '_') for char in kind)
            or type(number) is not int or number < 1):
        raise ValueError('invalid provider failure receipt')
    result = {'kind': kind, 'request_number': number}
    if type(receipt.get('usage_observed')) is bool:
        result['usage_observed'] = receipt['usage_observed']
    return result


def worker_alive(terminal):
    """Observe the actual TUI child tree; a status word in PTY output is unsafe."""
    lines = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,command='], text=True)
    processes = []
    for line in lines.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            processes.append((int(parts[0]), int(parts[1]), parts[2]))
    tui = {pid for pid, parent, _ in processes if parent == terminal.process.pid}
    return any(parent in tui and '--preset full -p --json' in command
               for _, parent, command in processes)


def wait_for_saved_done(terminal, root, timeout):
    """Wait for a durable final event, not a word anywhere in repainted output."""
    events = root / '.hrns' / 'main.jsonl'
    deadline = time.monotonic() + timeout
    last_probe = 0.0
    missing_since = None
    while time.monotonic() < deadline:
        run_started = False
        if events.exists():
            for line in events.read_text().splitlines():
                try:
                    event = json.loads(line)
                    event_type = event.get('type')
                    if event_type == 'done':
                        return event
                    run_started |= event_type == 'run_start'
                except json.JSONDecodeError:
                    continue
        if terminal.process.poll() is not None:
            raise RuntimeError('terminal exited without a durable final event')
        now = time.monotonic()
        if run_started and now - last_probe >= 1:
            last_probe = now
            if worker_alive(terminal):
                missing_since = None
            elif missing_since is None:
                missing_since = now
            elif now - missing_since >= 2:
                raise RuntimeError('worker exited without a durable final event')
        if select.select([terminal.master], [], [], 0.1)[0]:
            terminal.data += os.read(terminal.master, 65536)
    raise TimeoutError('no durable final event before wall bound')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] not in ('hrns_selfhost_full_tui_v1','hrns_selfhost_full_tui_v2') or plan['attempts'] != 1:
        parser.error('invalid plan')
    if 'max_subagents' in plan and (type(plan['max_subagents']) is not int or not 0<=plan['max_subagents']<=64):
        parser.error('max_subagents must be a frozen integer in 0..64')
    if 'queue_autostart' in plan and type(plan['queue_autostart']) is not bool:
        parser.error('queue_autostart must be a frozen boolean')
    plugins = plan.get('plugins', [])
    if not isinstance(plugins, list) or any(
        not isinstance(name, str) or not name.startswith('recipes/')
        or Path(name).suffix != '.lua' or '..' in Path(name).parts
        or Path(name).is_absolute() or name not in plan['source_sha256']
        for name in plugins
    ):
        parser.error('plugins must be frozen repository Lua recipes')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    relative = args.plan.resolve().relative_to(ROOT)
    upstream = subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT)
    if upstream != args.plan.read_bytes():
        parser.error('plan must match pushed upstream bytes')
    output = ROOT / plan['evidence']
    with output.open('x') as stream:
        json.dump({'status': 'running', 'plan_sha256': digest(args.plan)}, stream)
    cache = Path.home() / 'Library/Caches/agent-worktrees/hrns'
    cache.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix='selfhost-tui-', dir=cache)).resolve()
    # The archive path can exceed macOS's Unix-socket limit. Give only the
    # broker a short scratch path; keep source and retained evidence in cache.
    broker_tmp = Path(tempfile.mkdtemp(prefix='hrns-eval-', dir='/tmp')).resolve()
    base.chmod(0o700)
    report = {'kind': plan['kind'], 'status': 'failed', 'functional_grade': 'not_run',
              'plan_sha256': digest(args.plan), 'protected_directory': str(base)}
    terminal = None
    executor = None
    executor_log = None
    protected_git = None
    started = time.monotonic()
    try:
        workspace = base / 'workspace'
        git_program = str(Path(shutil.which('git')).resolve(strict=True))
        git_environment = controller_git_environment(base)
        git_template = base / 'empty-git-template'
        git_template.mkdir(mode=0o700)
        if plan['kind']=='hrns_selfhost_full_tui_v2':
            workspace.mkdir()
            archive=subprocess.Popen(['git','archive','--format=tar',plan['source_commit']],
                                     cwd=ROOT,stdout=subprocess.PIPE)
            try:
                subprocess.run(['tar','-xf','-','-C',str(workspace)],stdin=archive.stdout,
                               check=True,timeout=45)
            finally:
                archive.stdout.close()
            if archive.wait(timeout=15)!=0:
                raise RuntimeError('source archive failed')
            subprocess.run([git_program,'init','-q','--template',str(git_template)],cwd=workspace,
                           env=git_environment,check=True,timeout=15)
            subprocess.run([git_program,'add','-A'],cwd=workspace,env=git_environment,check=True,timeout=180)
            subprocess.run([git_program,'-c','user.name=hrns-eval','-c','user.email=hrns-eval@invalid',
                            '-c','commit.gpgsign=false','-c','core.hooksPath=/dev/null',
                            'commit','-qm','Frozen source snapshot'],cwd=workspace,env=git_environment,
                            check=True,timeout=180)
        else:
            subprocess.run([git_program, 'clone', '--template',str(git_template), '--local',
                            '--no-hardlinks', '--quiet', str(ROOT), str(workspace)],
                           env=git_environment,check=True,timeout=45)
            subprocess.run([git_program, 'checkout', '--quiet', plan['source_commit']], cwd=workspace,
                           env=git_environment,check=True,timeout=15)
            subprocess.run([git_program, 'remote', 'remove', 'origin'], cwd=workspace,
                           env=git_environment,check=True,timeout=15)
        protected_git = protect_git_baseline(workspace, base)
        git_identity = dict(program=str(protected_git[0]), sha256=protected_git[2])
        if plan.get('parent_git') is not None and plan['parent_git'] != git_identity:
            raise ValueError('frozen controller Git identity changed')
        report['parent_git'] = git_identity
        report['git_baseline_directory'] = str(protected_git[1])
        config = base / 'config.json'
        settings = {'model': plan['model'], 'max_requests': plan['max_requests'],
            'max_total_tokens': plan['max_tokens'], 'max_retries': 0,
            'max_output_tokens': plan.get('max_output_tokens', 32768),
            'model_options': {'reasoning_effort': plan['effort'], 'verbosity': 'low'}}
        if 'max_subagents' in plan:settings['max_subagents']=plan['max_subagents']
        extra_env=None
        if plan.get('base_url'):
            # Parent-held gateway key (repository-ignored .env); passed only to the hrns process env.
            from run_pi_bench import key
            settings['base_url']=plan['base_url'];settings.pop('model_options',None)
            extra_env={'HRNS_API_KEY':key()}
        if plan.get('execution') is not None:
            socket_path = broker_tmp / 'executor.sock'
            command = isolated_executor_command(plan['binary'], workspace, socket_path, plan['execution'])
            observed = subprocess.check_output([plan['execution']['docker'], 'image', 'inspect',
                plan['execution']['image'], '--format', '{{.Id}}'], text=True, timeout=15).strip()
            if observed != plan['execution']['image']:
                raise RuntimeError('pinned executor image not available')
            execution_log = base / 'executor.log'
            executor_log = execution_log.open('xb')
            executor = subprocess.Popen(command, stdout=executor_log, stderr=subprocess.STDOUT)
            deadline = time.monotonic() + 10
            while not socket_path.exists():
                if executor.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError('isolated executor did not become ready; inspect retained executor.log')
                time.sleep(.025)
            settings['executor_socket'] = str(socket_path)
            settings['command_timeout_secs'] = plan['execution']['wall_seconds']
            report['execution_profile'] = plan['execution']
            report['executor_control_directory'] = str(broker_tmp)
        config.write_text(json.dumps(settings))
        config.chmod(0o600)
        path = f"{Path.home() / '.cargo/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
        plugin_args = tuple(arg for name in plugins
                            for arg in ('--plugin', str(workspace / name)))
        if any(not (workspace / name).is_file() or (workspace / name).is_symlink()
               for name in plugins):
            raise RuntimeError('frozen plugin missing or symbolic link')
        queue_args=('--no-queue-autostart',) if plan.get('queue_autostart') is False else ()
        terminal = Terminal(workspace, None, ('--config', str(config), *plugin_args, *queue_args),
                            binary=plan['binary'], home=Path.home(), path=path, temp_dir=broker_tmp, extra_env=extra_env)
        terminal.wait('hrns Full', seconds=15)
        terminal.send('\x1b[200~' + plan['prompt'] + '\x1b[201~\r')
        active_start = len(terminal.data)
        final_event = wait_for_saved_done(terminal, workspace, plan['wall_seconds'])
        final_status = final_event.get('status', 'completed')
        visible_status = {
            'completed': '終了 0',
            'answered': '終了 0',
            'partial': '一部完了',
            'blocked': '作業保留',
            'failed': '作業失敗',
        }.get(final_status)
        if visible_status is None:
            raise RuntimeError(f'unsupported durable final status: {final_status}')
        terminal.wait(visible_status, start=active_start, seconds=15)
        report['durable_final_status'] = final_status
        terminal.send('/quit\r')
        report['terminal_exit'] = terminal.finish()
        (base / 'terminal.bytes').write_bytes(terminal.data)
        report['terminal_restored'] = json.loads(terminal.restored.read_text()) is True
        report['wall_seconds'] = round(time.monotonic() - started, 3)
        report['working_tree'] = protected_git_output(workspace, protected_git,
            ['status', '--short']).decode(errors='replace')[-4000:]
        diff = protected_git_output(workspace, protected_git, ['diff', '--no-ext-diff', '--no-textconv', '--binary'])
        (base / 'candidate.diff').write_bytes(diff)
        report['diff_sha256'] = hashlib.sha256(diff).hexdigest()
        report['diff_bytes'] = len(diff)
        report['diff_stat'] = protected_git_output(workspace, protected_git,
            ['diff', '--no-ext-diff', '--no-textconv', '--stat']).decode(errors='replace')[-4000:]
        budgets = broker_budget_files(broker_tmp, Path.home() / ".hrns/budget-grants")
        report['terminal_directory_count'] = len(list(base.glob('hrns-terminal-*')))
        report['broker_count'] = len(budgets)
        if len(budgets) == 1:
            receipt = read_receipt(budgets[0])
            report['usage'] = {k: receipt.get(k) for k in ('requests', 'tokens', 'estimated')}
            report['broker_policy_output_tokens'] = receipt.get('policy', {}).get('max_output_tokens')
            report['broker_failure'] = broker_failure_kind(budgets[0])
        events = workspace / '.hrns' / 'main.jsonl'
        if events.exists():
            rows = [json.loads(line) for line in events.read_text().splitlines()]
            report['tool_names'] = [row.get('name') for row in rows
                                    if row.get('type') == 'tool_start'][:64]
            report['final_reply'] = next((row.get('text', '')[:1500] for row in reversed(rows)
                                          if row.get('type') == 'done'), None)
        report['checks'] = {
            'ordinary_tui_exited': report['terminal_exit'] == 0,
            'terminal_restored': report['terminal_restored'],
            'automatic_broker': len(budgets) == 1,
            'bounded_requests': 0 < report.get('usage', {}).get('requests', 0) <= plan['max_requests'],
            'bounded_tokens': report.get('usage', {}).get('estimated') is False
                and 0 < report.get('usage', {}).get('tokens', 0) <= plan['max_tokens'],
            'changed_source': bool(diff),
            'completed_result': final_status == 'completed',
            'used_code_tools': bool(report.get('tool_names')),
            'no_approval_wait': '承認待ち'.encode() not in terminal.data,
            'wall_budget': report['wall_seconds'] <= plan['wall_seconds'],
        }
        report['execution_checks_passed'] = all(report['checks'].values())
        report['status'] = 'completed'
    except Exception as error:
        report['error'] = f'{type(error).__name__}: {error}'[:2000]
    finally:
        if terminal is not None:
            terminal.close()
        if report['status'] == 'failed':
            try:
                if terminal is not None:
                    (base / 'terminal.bytes').write_bytes(terminal.data)
                    if terminal.restored.exists():
                        report['terminal_restored'] = json.loads(terminal.restored.read_text()) is True
                if workspace.exists() and protected_git is not None:
                    report['working_tree'] = protected_git_output(workspace, protected_git,
                        ['status', '--short']).decode(errors='replace')[-4000:]
                    diff = protected_git_output(workspace, protected_git, ['diff', '--no-ext-diff', '--no-textconv', '--binary'])
                    (base / 'candidate.diff').write_bytes(diff)
                    report['diff_sha256'] = hashlib.sha256(diff).hexdigest()
                    report['diff_bytes'] = len(diff)
                    events = workspace / '.hrns' / 'main.jsonl'
                    if events.exists():
                        rows = [json.loads(line) for line in events.read_text().splitlines()]
                        report['turns'] = sum(row.get('type') == 'turn_start' for row in rows)
                        report['durable_final'] = any(row.get('type') == 'done' for row in rows)
                budgets = broker_budget_files(broker_tmp, Path.home() / ".hrns/budget-grants")
                report['terminal_directory_count'] = len(list(base.glob('hrns-terminal-*')))
                report['broker_count'] = len(budgets)
                if len(budgets) == 1:
                    receipt = read_receipt(budgets[0])
                    report['usage'] = {key: receipt.get(key) for key in ('requests', 'tokens', 'estimated')}
                    report['broker_policy_output_tokens'] = receipt.get('policy', {}).get('max_output_tokens')
                    report['broker_failure'] = broker_failure_kind(budgets[0])
            except Exception as evidence_error:
                report['postmortem_error'] = f'{type(evidence_error).__name__}: {evidence_error}'[:1000]
        if executor is not None:
            if executor.poll() is None:
                executor.terminate()
            try:
                code = executor.wait(timeout=15)
            except subprocess.TimeoutExpired:
                executor.kill()
                code = executor.wait(timeout=5)
            report['executor_cleanup_confirmed'] = code == 0
            if 'checks' in report:
                report['checks']['executor_cleanup'] = code == 0
                report['execution_checks_passed'] = all(report['checks'].values())
        if executor_log is not None:
            executor_log.close()
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        if report.get("executor_cleanup_confirmed", True):
            shutil.rmtree(broker_tmp, ignore_errors=True)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
