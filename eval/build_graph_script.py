"""Supplied-reference synthetic workflow for the prospective graph family."""
import json
from pathlib import Path


class BuildGraphScript:
    def __init__(self):
        self.calls = 0

    def complete(self, _body):
        self.calls += 1
        if self.calls == 1:
            name, arguments = 'read', dict(path='README.md')
        elif self.calls == 2:
            source = (Path(__file__).parent / 'coding_reference_v2/build_graph.rs').read_text()
            source += '''
#[cfg(test)] mod tests {
    use super::run;
    #[test] fn rounds() { assert_eq!(run("c:a,b\\na:\\nb:"), "a,b;c"); }
    #[test] fn cycle() { assert_eq!(run("a:b\\nb:a"), "ERR"); }
}
'''
            name, arguments = 'write', dict(path='src/lib.rs', content=source)
        elif self.calls == 3:
            name, arguments = 'exec', dict(argv=['cargo', 'test', '--offline'])
        else:
            raise ValueError('script exhausted; completion belongs to protocol fixture')
        return dict(output=[dict(call_id=f'call{self.calls}', name=name, arguments=json.dumps(arguments))])
