"""Optional timing observation for the supplied-response evaluation fixture only."""
import json
import hashlib
import platform
import resource
import sys
import threading
import time
from fan_agent_operations import Handler, Model


class ProfileHandler(Handler):
    def setup(self):
        with self.server.accept_lock:
            accepted = self.server.accepted.pop(self.request)
        self.timing = dict(accepted_wall=accepted,
                          thread_enter=dict(wall=time.monotonic(), thread_cpu=time.thread_time()))
        super().setup()


class ProfileModel(Model):
    def __init__(self, record, *, defer_records=False):
        self.deferred = RecordBuffer() if defer_records else None
        self.accepted = {}
        self.accept_lock = threading.Lock()
        self.cpu_start = time.process_time()
        self.wall_start = time.monotonic()
        super().__init__(record, ProfileHandler)

    def record_value(self, path, value):
        if self.deferred is None:
            return super().record_value(path, value)
        self.deferred.add(path, value)

    def flush_records(self):
        with self.lock:
            active = self.active
        return self.deferred.flush(active)

    def get_request(self):
        request, address = super().get_request()
        accepted = time.monotonic()
        with self.accept_lock:
            self.accepted[request] = accepted
        return request, address

    def profile_summary(self):
        usage = resource.getrusage(resource.RUSAGE_SELF)
        return dict(python=sys.version, platform=platform.platform(),
                    resolved_request_queue_size=self.request_queue_size,
                    controller_process_cpu_seconds=time.process_time() - self.cpu_start,
                    controller_elapsed_seconds=time.monotonic() - self.wall_start,
                    process_user_seconds_lifetime=usage.ru_utime,
                    process_system_seconds_lifetime=usage.ru_stime,
                    unclaimed_accepted_sockets=len(self.accepted),
                    scope='Controller CPU includes fixture, resource sampler and grading; '
                          'per-handler thread CPU excludes scheduler/GIL waits but wall time includes them. '
                          'Accepted wall timestamp is on listener thread; never subtract cross-thread CPU.')


class RecordBuffer:
    """Bounded serialized evidence retained until invocation ends, never discarded."""
    def __init__(self, limit=256 * 1024 * 1024):
        self.limit = limit
        self.lock = threading.Lock()
        self.records = {}
        self.size = 0
        self.sealed = False
        self.errors = []

    def add(self, path, value):
        data = (json.dumps(value, indent=2) + '\n').encode()
        with self.lock:
            if self.sealed or path in self.records or self.size + len(data) > self.limit:
                self.errors.append('sealed_duplicate_or_byte_limit')
                raise ValueError('bounded evidence retention rejected record')
            self.records[path] = data
            self.size += len(data)

    def flush(self, active):
        started = time.monotonic()
        with self.lock:
            self.sealed = True
            if active:
                self.errors.append('active_handlers_at_export')
            rows = []
            for path, data in self.records.items():
                try:
                    with path.open('xb') as f:
                        f.write(data)
                    if path.read_bytes() != data:
                        raise ValueError('evidence byte verification failed')
                    rows.append(dict(file=path.name, bytes=len(data),
                                     sha256=hashlib.sha256(data).hexdigest()))
                except Exception as e:
                    self.errors.append(type(e).__name__)
            return dict(accepted=not self.errors, errors=list(self.errors),
                        active_handlers=active, byte_limit=self.limit, retained_bytes=self.size,
                        exported_records=rows, export_seconds=time.monotonic() - started,
                        scope='Serialized retained bytes bounded; Python objects and temporary '
                              'serialization are additional. Export excluded from invocation, '
                              'included here and in controller elapsed time.')
