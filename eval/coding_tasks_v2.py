"""New prospective coding families; frozen v1 tasks remain unchanged."""
import random
import re

SPEC = '''Implement pub fn run(input: &str) -> String in src/lib.rs. Input describes a build dependency graph. Each nonblank LF-separated line is job:dependency,dependency. Strip only ASCII space/tab/CR at line boundaries, and ASCII space/tab around each name. Names match [a-z][a-z0-9_]{0,7}. Exactly one colon is required per nonblank line. An empty right side declares no dependencies; empty comma-separated names are invalid. Every job must be declared exactly once, even repeated identical declarations are invalid. Every dependency must name a declared job. Repeated dependencies on one line are idempotent. Return exactly ERR for any malformed input, undeclared dependency or cycle, including a self-cycle; do not return partial work. Otherwise return synchronous build rounds: in each round include ALL remaining jobs whose prerequisites finished in earlier rounds, sorted lexicographically, comma-separated; separate rounds with semicolons, no extra whitespace or trailing separator. Empty graph returns empty string. Declaration order is irrelevant. Do not trim other Unicode whitespace. No dependencies. Preserve Cargo.toml and the public API. Add relevant local behavioral tests and run them. Example: "deploy:test\\ntest:build\\nbuild:\\ndocs:" -> "build,docs;test;deploy". Example: "a:b\\nb:a" -> "ERR".'''


def build_graph(text):
    # Independent DFS longest-prerequisite depth, not the Rust reference's round sweep.
    graph = {}
    try:
        for row in text.split('\n'):
            row = row.strip(' \t\r')
            if not row:
                continue
            if row.count(':') != 1:
                raise ValueError('colon')
            name, raw = (part.strip(' \t') for part in row.split(':'))
            deps = [] if not raw else [part.strip(' \t') for part in raw.split(',')]
            if any(re.fullmatch('[a-z][a-z0-9_]{0,7}', part) is None for part in [name, *deps]):
                raise ValueError('name')
            if name in graph:
                raise ValueError('duplicate declaration')
            graph[name] = set(deps)
        if any(dep not in graph for deps in graph.values() for dep in deps):
            raise ValueError('undeclared')
        depths, active = {}, set()
        def visit(name):
            if name in active:
                raise ValueError('cycle')
            if name not in depths:
                active.add(name)
                depths[name] = max((visit(dep) + 1 for dep in graph[name]), default=0)
                active.remove(name)
            return depths[name]
        for name in graph:
            visit(name)
    except ValueError:
        return 'ERR'
    levels = {}
    for name, depth in depths.items():
        levels.setdefault(depth, []).append(name)
    return ';'.join(','.join(sorted(levels[depth])) for depth in sorted(levels))


def task(name='build_graph'):
    if name != 'build_graph':
        raise ValueError('unknown v2 family')
    inputs = ['', '\n \t\r\n', 'deploy:test\ntest:build\nbuild:\ndocs:', 'a:b\nb:a',
              'a:a', 'a:b', 'a:\na:', 'a:\na:b\nb:', 'b:a,a\na:', 'z:\na:\nm:',
              'a::', ':', 'a', 'a:,', 'a:b,\nb:', 'a:,b\nb:', 'a: b,,c\nb:\nc:',
              'A:', 'a: B\nb:', 'abcdefgh:', 'abcdefghi:', 'a-b:', 'a:ｂ\nb:',
              '\u00a0a:', 'a:\u00a0', 'a\u2003:', ' a : \tb , b \r\n b:\r\n',
              'a:b\nb:c\nc:\nx:y\ny:x', 'a:b\nb:c\nc:\nz:', 'a0:_x\n_x:']
    # All 64 directed simple graphs on three declared nodes (no self edges).
    edges = [(a, b) for a in 'abc' for b in 'abc' if a != b]
    for mask in range(1 << len(edges)):
        inputs.append('\n'.join(a + ':' + ','.join(b for i, (x, b) in enumerate(edges) if x == a and mask & (1 << i)) for a in 'cba'))
    rng = random.Random(20261115)
    for _ in range(24):
        nodes = [f'j{i}' for i in range(rng.randrange(4, 15))]
        rows = [a + ':' + ','.join(b for b in nodes[:i] if rng.random() < .3) for i, a in enumerate(nodes)]
        rng.shuffle(rows)
        inputs.append('\n'.join(rows))
    return dict(name=name, specification=SPEC, cases=[(value, build_graph(value)) for value in inputs])


def seed(name='build_graph'):
    return {'README.md': task(name)['specification'] + '\n',
            'Cargo.toml': '[package]\nname="coding-case"\nversion="0.1.0"\nedition="2024"\n[lib]\npath="src/lib.rs"\n',
            'src/lib.rs': 'pub fn run(_input: &str) -> String { String::new() }\n'}
