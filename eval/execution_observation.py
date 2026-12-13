"""Content-free executor diagnostics; never a behavioral-verification verdict."""


class ExecutionObservation:
    def __init__(self):
        self.report = dict(requests=0, complete=True, executions=[])

    def begin(self, body):
        self.report['requests'] += 1
        if len(self.report['executions']) >= 128:
            self.report['complete'] = False
            return None
        argv = body.get('argv') if isinstance(body, dict) else None
        valid = (isinstance(argv, list) and 1 <= len(argv) <= 128
                 and all(isinstance(arg, str) for arg in argv))
        record = dict(command_family='invalid', receipt='not_returned')
        if valid:
            name = argv[0].rsplit('/', 1)[-1]
            record['command_family'] = name if name in ('rustc', 'cargo', 'node', 'sh', 'bash', 'env') else 'other'
            # Fixed booleans only. Shell/wrapper content is deliberately opaque.
            if name == 'rustc':
                record.update(rust_source_argument=any(arg.endswith('.rs') for arg in argv[1:]),
                              test_flag='--test' in argv[1:],
                              query_flag=any(arg in ('--version', '-V', '--help', '-h')
                                  or arg.startswith(('--print', '--explain')) for arg in argv[1:]))
            elif name == 'cargo':
                record['subcommand'] = argv[1] if len(argv) > 1 and argv[1] in ('check', 'build', 'test') else 'other'
            elif name == 'node':
                record['syntax_flag'] = len(argv) > 1 and argv[1] in ('--check', '-c')
        self.report['executions'].append(record)
        return record

    @staticmethod
    def returned(record, reply):
        if record is None:
            return
        record['receipt'] = 'returned'
        # Do not coerce provider-controlled text or booleans into exit codes.
        if isinstance(reply, dict):
            for key in ('exit_code', 'timed_out', 'truncated', 'cleanup_confirmed'):
                value = reply.get(key)
                expected = int if key == 'exit_code' else bool
                record[key] = value if type(value) is expected else None
