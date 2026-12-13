"""P4 C5 runner: the frozen self-host TUI run, interrupted on an observed event.

Wraps eval/run_hrns_selfhost_tui.py. When the plan has
  "interrupt": {"after_successful_tool": ["write","edit","edit_many","apply_patch"]}
the first saved successful tool_end of those names (an observed event, not a
sleep) triggers SIGKILL of the actual Full worker child. The runner waits for the
TUI to report the worker exit, sends one /continue, and then waits for the
durable final event as usual. If the event never occurs, the interruption is
recorded as not_exercised and the run is not retried.
"""
import json
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_hrns_selfhost_tui as base  # noqa: E402

RECORD = {'interrupt': 'not_exercised'}
original_wait = base.wait_for_saved_done


def worker_pids(terminal):
    lines = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,command='], text=True)
    rows = []
    for line in lines.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    tui = {pid for pid, parent, _ in rows if parent == terminal.process.pid} | {terminal.process.pid}
    return [pid for pid, parent, command in rows if parent in tui and '--preset full -p --json' in command]


def pump(terminal, seconds=0.1):
    if select.select([terminal.master], [], [], seconds)[0]:
        terminal.data += os.read(terminal.master, 65536)


def interrupting_wait(terminal, root, timeout, plan):
    names = set(plan['interrupt']['after_successful_tool'])
    events = root / '.hrns' / 'main.jsonl'
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rows = []
        if events.exists():
            for line in events.read_text().splitlines():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        if any(r.get('type') == 'done' for r in rows):
            break  # finished before the trigger: not exercised
        hit = next((i for i, r in enumerate(rows) if r.get('type') == 'tool_end'
                    and r.get('name') in names and not r.get('is_error')), None)
        if hit is not None:
            pids = worker_pids(terminal)
            if len(pids) != 1:
                RECORD.update(interrupt='trigger_seen_worker_not_unique', workers=len(pids))
                break
            os.kill(pids[0], signal.SIGKILL)
            RECORD.update(interrupt='killed', trigger_event_index=hit, trigger_tool=rows[hit]['name'],
                          compaction_before_kill=any(r.get('type') == 'compaction' for r in rows))
            mark = len(terminal.data)
            limit = time.monotonic() + 30
            while '作業プロセスが'.encode() not in terminal.data[mark:] and time.monotonic() < limit:
                pump(terminal)
            RECORD['exit_reported'] = '作業プロセスが'.encode() in terminal.data[mark:]
            terminal.send('/continue\r')
            RECORD['continue_sent'] = True
            break
        pump(terminal)
    remaining = max(1, deadline - time.monotonic())
    event = original_wait(terminal, root, remaining)
    rows = [json.loads(l) for l in events.read_text().splitlines() if l.strip().startswith('{')]
    RECORD['compaction_events'] = sum(r.get('type') == 'compaction' for r in rows)
    return event


def main():
    plan_path = Path(sys.argv[sys.argv.index('--plan') + 1])
    plan = json.loads(plan_path.read_text())
    if 'interrupt' in plan:
        base.wait_for_saved_done = lambda t, r, s: interrupting_wait(t, r, s, plan)
    try:
        base.main()
    finally:
        evidence = base.ROOT / plan['evidence']
        if evidence.exists():
            report = json.loads(evidence.read_text())
            report['interruption'] = RECORD
            evidence.write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
