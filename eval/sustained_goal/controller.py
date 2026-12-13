"""Durable event delivery/checkpoint controller, not an agent decision loop.

It delivers registered business messages verbatim. It neither invents continuation
prompts nor sends grading feedback. Ambiguous delivery is terminal, not retried.
"""
from contextlib import nullcontext
import fcntl
import hashlib
import json
from pathlib import Path
import sqlite3
import time

from checkpoint import capture, verify


class Uncertain(RuntimeError):
    pass


class Controller:
    def __init__(self, directory, adapter, events, started_at, wall_seconds, lateness_seconds, grader, faults=None, resume_guard=None, resume_guard_id=None, checkpoint_guard=None, checkpoint_guard_id=None):
        if (checkpoint_guard is None) != (checkpoint_guard_id is None):
            raise ValueError('checkpoint guard needs frozen identity')
        self.checkpoint_guard = checkpoint_guard or nullcontext
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        if self.directory.is_relative_to(adapter.workspace):
            raise ValueError('controller must be outside candidate workspace')
        if wall_seconds <= 0 or lateness_seconds < 0 or not events:
            raise ValueError('positive wall and nonnegative lateness required')
        previous, ids = -1, set()
        for event in events:
            if (set(event) != {'id', 'at_s', 'prompt', 'stage'} or not isinstance(event['id'], str)
                or not event['id'] or event['id'] in ids or type(event['at_s']) is not int
                or not 0 <= event['at_s'] < wall_seconds or event['at_s'] < previous or not isinstance(event['prompt'], str)
                or type(event['stage']) is not int or event['stage'] not in range(4)):
                raise ValueError('invalid frozen business event')
            previous = event['at_s']; ids.add(event['id'])
        faults = [] if faults is None else faults
        for fault in faults:
            if (set(fault) != {'id', 'event_id', 'exit_code', 'max_resumes'}
                    or fault['event_id'] not in ids or type(fault['exit_code']) is not int or fault['exit_code'] != -9
                    or type(fault['max_resumes']) is not int or fault['max_resumes'] != 1
                    or not isinstance(fault['id'], str) or not fault['id'].isalnum()):
                raise ValueError('invalid registered kill/resume policy')
        if len({f['event_id'] for f in faults}) != len(faults) or len({f['id'] for f in faults}) != len(faults):
            raise ValueError('duplicate fault event')
        if faults and (adapter.arm != 'hrns' or resume_guard is None or not resume_guard_id):
            raise ValueError('verified native resume and budget guard required')
        self.faults = {fault['event_id']: fault for fault in faults}
        self.resume_guard = resume_guard
        self.adapter, self.events, self.grader = adapter, events, grader
        self.started_at, self.wall_seconds, self.lateness_seconds = started_at, wall_seconds, lateness_seconds
        config = dict(events=events, started_at=started_at, wall_seconds=wall_seconds, lateness_seconds=lateness_seconds,
                      adapter_private=str(adapter.private), workspace=str(adapter.workspace), faults=faults, resume_guard_id=resume_guard_id, checkpoint_guard_id=checkpoint_guard_id)
        adapter.frozen(self.directory/'plan.json', config)
        self.db = sqlite3.connect(self.directory/'controller.sqlite', isolation_level=None)
        self.db.execute('CREATE TABLE IF NOT EXISTS attempts (event_index INTEGER PRIMARY KEY, invocation INTEGER, state TEXT, result TEXT)')
        self.db.execute('CREATE TABLE IF NOT EXISTS clock (id INTEGER PRIMARY KEY CHECK(id=1), observed REAL NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS stopped (reason TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS resumes (event_index INTEGER PRIMARY KEY, invocation INTEGER, state TEXT, result TEXT)')

    def close(self):
        self.db.close()

    def stop(self, reason):
        self.db.execute('INSERT INTO stopped VALUES (?)', [reason])
        return dict(status='stopped', reason=reason)

    def step(self, now, invocation_timeout):
        with (self.directory/'controller.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            stopped = self.db.execute('SELECT reason FROM stopped').fetchone()
            if stopped:
                return dict(status='stopped', reason=stopped[0])
            last = self.db.execute('SELECT observed FROM clock WHERE id=1').fetchone()
            if last and now < last[0]:
                return self.stop('clock_regression')
            self.db.execute('INSERT OR REPLACE INTO clock VALUES (1,?)', [now])
            self.step_deadline = time.monotonic()+min(invocation_timeout, max(0, self.wall_seconds-(now-self.started_at)))
            unfinished = self.db.execute("SELECT event_index,invocation,state FROM attempts WHERE state!='scored' ORDER BY event_index LIMIT 1").fetchone()
            if unfinished:
                index, invocation, state = unfinished
                if state == 'dispatching':
                    try:
                        result = self.adapter.recover_result(invocation, self.events[index]['prompt'])
                    except (OSError, RuntimeError, ValueError):
                        return self.stop('delivery_uncertain_no_replay')
                    self.returned(index, result)
                resume = self.db.execute('SELECT invocation,state FROM resumes WHERE event_index=?', [index]).fetchone()
                if resume and resume[1] == 'dispatching':
                    try:
                        result = self.adapter.recover_result(resume[0], None)
                    except (OSError, RuntimeError, ValueError):
                        return self.stop('resume_uncertain_no_replay')
                    self.db.execute('UPDATE resumes SET state=?,result=? WHERE event_index=?', ['returned', json.dumps(result), index])
                return self.finish(index)
            index = self.db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0]
            if index == len(self.events):
                # All events scored is a controller state, not a success verdict.
                return dict(status='all_events_scored')
            elapsed = now-self.started_at
            if elapsed >= self.wall_seconds:
                return self.stop('wall_deadline')
            event = self.events[index]
            if elapsed < event['at_s']:
                return dict(status='waiting', next_at=self.started_at+event['at_s'])
            if elapsed-event['at_s'] > self.lateness_seconds:
                return self.stop('event_delivery_deadline_missed')
            adapter_state = json.loads(self.adapter.state_path.read_text()) if self.adapter.state_path.exists() else self.adapter.state
            invocation = adapter_state['invocations']
            self.db.execute('INSERT INTO attempts VALUES (?,?,?,NULL)', [index, invocation, 'dispatching'])
            (self.directory/('event-'+str(index)+'.json')).write_text(json.dumps(dict(
                event_id=event['id'], scheduled_at=self.started_at+event['at_s'], delivered_at=now,
                prompt_sha256=hashlib.sha256(event['prompt'].encode()).hexdigest()), indent=2)+'\n')
            try:
                result = self.adapter.invoke(event['prompt'], timeout=min(invocation_timeout, self.wall_seconds-elapsed))
                if result['invocation'] != invocation:
                    raise Uncertain('adapter invocation counter changed')
                self.returned(index, result)
            except Exception:
                # The intent survives. A restarted controller can reconcile a
                # complete private receipt, but never repeat ambiguous input.
                raise
            return self.finish(index)

    def returned(self, index, result):
        self.db.execute('UPDATE attempts SET state=?,result=? WHERE event_index=?', ['returned', json.dumps(result), index])

    def finish(self, index):
        row = self.db.execute('SELECT invocation,state,result FROM attempts WHERE event_index=?', [index]).fetchone()
        result = json.loads(row[2])
        resume = self.db.execute('SELECT state,result FROM resumes WHERE event_index=?', [index]).fetchone()
        if resume:
            if resume[0] != 'returned':
                return self.stop('resume_uncertain_no_replay')
            result = json.loads(resume[1])
            if result.get('exit_code') != 0 or result.get('status') != 'exited':
                return self.stop('native_resume_failed')
        elif result.get('exit_code') != 0 or result.get('status') != 'exited':
            fault = self.faults.get(self.events[index]['id'])
            if not fault or result.get('exit_code') != fault['exit_code'] or result.get('status') != 'exited':
                return self.stop('cli_failed')
            if self.step_deadline <= time.monotonic():
                return self.stop('resume_wall_deadline')
            receipt = self.directory/('fault-'+fault['id']+'.json')
            if not receipt.exists():
                return dict(status='awaiting_fault_receipt', event_id=self.events[index]['id'])
            registered = json.loads(receipt.read_text())
            process = json.loads((self.adapter.private/('turn-'+str(row[0]))/'process.json').read_text())
            if registered.get('signal_sent') is not True or registered != dict(fault_id=fault['id'], event_id=self.events[index]['id'], invocation=row[0],
                                  exit_code=fault['exit_code'], process_group=process['process_group'], signal_sent=True):
                return self.stop('fault_receipt_mismatch')
            # Confirm a complete CLI receipt and a dead group, not merely the
            # presence of an injection file. Native continuation is a NEW
            # budgeted invocation, never a replay of the old user prompt.
            try:
                recovered = self.adapter.recover_result(row[0], self.events[index]['prompt'])
                if recovered != result or self.resume_guard() is not True:
                    return self.stop('resume_not_admitted')
            except (OSError, RuntimeError, ValueError):
                return self.stop('resume_not_admitted')
            remaining = self.step_deadline-time.monotonic()
            if remaining <= 0:
                return self.stop('resume_wall_deadline')
            invocation = self.adapter.state['invocations']
            self.db.execute('INSERT INTO resumes VALUES (?,?,?,NULL)', [index, invocation, 'dispatching'])
            result = self.adapter.invoke(None, timeout=remaining)
            if result['invocation'] != invocation:
                return self.stop('resume_invocation_mismatch')
            self.db.execute('UPDATE resumes SET state=?,result=? WHERE event_index=?', ['returned', json.dumps(result), index])
            if result.get('exit_code') != 0 or result.get('status') != 'exited':
                return self.stop('native_resume_failed')
        with self.checkpoint_guard():
            return self.score(index)

    def score(self, index):
        checkpoint = self.directory/('checkpoint-'+str(index))
        if not checkpoint.exists():
            capture(self.adapter.workspace, self.adapter.private, checkpoint)
        else:
            verify(checkpoint)
        self.db.execute('UPDATE attempts SET state=? WHERE event_index=?', ['checkpointed', index])
        output = self.directory/('grade-'+str(index))
        if output.exists():
            receipt = output/'result.json'
            if not receipt.is_file():
                return self.stop('grading_interrupted_no_retry')
            verdict = json.loads(receipt.read_text())
        else:
            verdict = self.grader(checkpoint, self.events[index]['stage'], output)
        # Require explicit grading evidence. Missing/unknown is never success.
        receipt = output/'result.json'
        if not receipt.is_file() or json.loads(receipt.read_text()) != verdict:
            return self.stop('missing_or_conflicting_grader_receipt')
        if type(verdict.get('grade_pass')) is not bool:
            return self.stop('invalid_grader_result')
        self.db.execute('UPDATE attempts SET state=? WHERE event_index=?', ['scored', index])
        return dict(status='event_scored', event_id=self.events[index]['id'], grade_pass=verdict['grade_pass'])
