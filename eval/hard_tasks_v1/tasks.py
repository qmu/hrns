"""Scorecard v2.1 hard tasks: dense specifications whose hidden cases cover every rule.

The four GPT harnesses all scored 6/6 on the v2 coding set, so R1 no longer separated them.
These two tasks keep the same contract (Rust, pub fn run(&str) -> String, hidden cases, protected
README/Cargo.toml/tests/public.rs) but every sentence of the README is a separately tested rule.
"""
import itertools
import random
import re

TAIL = (' Preserve README.md, Cargo.toml and tests/public.rs. Add at least one focused behavioral regression test. '
        'After final edits run cargo test --offline in the foreground and inspect its result. Finish natively with '
        'a brief report of changes and observed checks; no exact final-text marker is required.')

EXPR = '''Repair pub fn run(input: &str) -> String in src/lib.rs to evaluate integer expressions line by line. Input is LF-separated lines with at most one optional final LF; empty input gives empty output. Each line produces one result and results are joined with LF (no trailing LF). A line is either an expression or an assignment NAME = expression; the result of an assignment is the assigned value, which is stored for later lines. Tokens: canonical decimal literals (0 or no leading zero) whose value fits i64 (so 9223372036854775808 is ERR even after minus), names [a-z][a-z0-9_]*, and the operators + - * / % ^ ( ) =. ASCII spaces may appear between and around tokens; any other character, including tab and CR, makes the line ERR. Grammar from lowest to highest precedence: binary + and - (left associative); binary * / % (left associative); unary minus (may repeat); ^ (right associative, binds tighter than unary minus on its left, and its right operand may itself start with unary minus). So -2^2 is -4, 2^3^2 is 512, 2^-1 is ERR, and --3 is 3. All arithmetic is checked i64: any overflow is ERR. / truncates toward zero and % has the sign of the dividend; division or remainder by zero is ERR, and i64::MIN / -1 and i64::MIN % -1 are ERR. a^b requires b >= 0 (otherwise ERR) and 0^0 is 1. Using an unassigned name is ERR. A line that is not exactly an expression or one NAME = expression (for example empty, a = b = 1, 1 = 2, or trailing tokens) is ERR. An ERR line outputs ERR and leaves every variable unchanged, including the one it would have assigned. Keep the API and use no dependencies. Example: x = 7\\nx % -3\\n-x / 2\\ny -> 7\\n1\\n-3\\nERR.''' + TAIL

FIFO = '''Repair pub fn run(input: &str) -> String in src/lib.rs to run an inventory ledger with first-in-first-out lots. Input is LF-separated commands with at most one optional final LF; empty input gives empty output. Tokens are separated by exactly one ASCII space with no other whitespace. Commands: B day sku qty cost (buy qty units at unit cost: append a new lot for sku); S day sku qty price (sell qty units, consuming the oldest lots of sku first, partially if needed; realized gain for sku increases by the sum of (price - lot cost) * units taken from each lot; a lot that reaches zero units disappears); X day sku n (split every lot of sku: units multiply by n and unit cost divides by n); R day sku (report); T day (total). Number formats: day is canonical decimal (0 or no leading zero) at most 4294967295 and days must be nondecreasing across all commands; qty is canonical decimal 1..=1000000; cost and price are canonical decimal 0..=10000000; n is one digit 2..=9; sku matches [A-Z]{1,4}. Any line that violates these formats, has the wrong token count, an unknown command, or a backwards day makes the whole output exactly ERR with no partial output. Rejections are not errors: S with qty greater than the units held for sku outputs REJECT and changes nothing; X outputs REJECT and changes nothing if any lot cost is not divisible by n or any resulting lot would exceed 1000000000000 units. Successful B, S and X output nothing. R outputs SKU held=H basis=C realized=G where H is units held, C is the sum of units * cost over its lots and G is its realized gain (an unknown sku reports zeros). T outputs total=G summed over all skus. Realized gains may be negative. Outputs are joined with LF and no trailing LF. Keep the API and use no dependencies. Example: B 1 AB 3 10\\nB 2 AB 2 20\\nS 3 AB 4 15\\nR 4 AB -> AB held=1 basis=20 realized=10.''' + TAIL

I64 = (-2**63, 2**63 - 1)


class Bad(Exception):
    pass


def _fit(v):
    if not I64[0] <= v <= I64[1]:
        raise Bad()
    return v


def _tokens(line):
    out, i = [], 0
    while i < len(line):
        c = line[i]
        if c == ' ':
            i += 1
        elif c.isascii() and c.isdigit():
            m = re.match(r'[0-9]+', line[i:]).group()
            if len(m) > 1 and m[0] == '0':
                raise Bad()
            out.append(('n', _fit(int(m)))); i += len(m)
        elif 'a' <= c <= 'z':
            m = re.match(r'[a-z][a-z0-9_]*', line[i:]).group()
            out.append(('id', m)); i += len(m)
        elif c in '+-*/%^()=':
            out.append((c, c)); i += 1
        else:
            raise Bad()
    return out


def _eval(tokens, env):
    pos = [0]

    def peek():
        return tokens[pos[0]][0] if pos[0] < len(tokens) else None

    def take():
        pos[0] += 1
        return tokens[pos[0] - 1]

    def add():
        v = mul()
        while peek() in ('+', '-'):
            op = take()[0]; r = mul()
            v = _fit(v + r if op == '+' else v - r)
        return v

    def mul():
        v = unary()
        while peek() in ('*', '/', '%'):
            op = take()[0]; r = unary()
            if op == '*':
                v = _fit(v * r)
            else:
                if r == 0:
                    raise Bad()
                q = abs(v) // abs(r)
                q = q if (v >= 0) == (r > 0) else -q
                if op == '/':
                    v = _fit(q)
                else:
                    _fit(q)          # MIN % -1 is ERR like checked_rem
                    v = v - r * q
        return v

    def unary():
        if peek() == '-':
            take()
            return _fit(-unary())
        return power()

    def power():
        base = atom()
        if peek() == '^':
            take(); exp = unary()
            if exp < 0:
                raise Bad()
            if abs(base) >= 2 and exp > 64:
                raise Bad()
            if base in (0, 1, -1) and exp > 64:
                exp = 64 if exp % 2 == 0 else 63
            return _fit(base ** exp)
        return base

    def atom():
        kind = peek()
        if kind == 'n':
            return take()[1]
        if kind == 'id':
            name = take()[1]
            if name not in env:
                raise Bad()
            return env[name]
        if kind == '(':
            take(); v = add()
            if peek() != ')':
                raise Bad()
            take(); return v
        raise Bad()

    v = add()
    if pos[0] != len(tokens):
        raise Bad()
    return v


def expr_eval(text):
    if text == '':
        return ''
    env, out = {}, []
    for line in text.removesuffix('\n').split('\n'):
        try:
            tokens = _tokens(line)
            target = None
            if len(tokens) >= 2 and tokens[0][0] == 'id' and tokens[1][0] == '=':
                target, tokens = tokens[0][1], tokens[2:]
            if any(k == '=' for k, _ in tokens):
                raise Bad()
            v = _eval(tokens, env)
            if target:
                env[target] = v
            out.append(str(v))
        except Bad:
            out.append('ERR')
    return '\n'.join(out)


def _canon(v, low, high):
    if re.fullmatch('0|[1-9][0-9]*', v) is None or not low <= int(v) <= high:
        raise Bad()
    return int(v)


def lot_fifo(text):
    if text == '':
        return ''
    lots, gain, out, last = {}, {}, [], 0
    try:
        for line in text.removesuffix('\n').split('\n'):
            w = line.split(' ')
            op = w[0]
            need = dict(B=5, S=5, X=4, R=3, T=2).get(op)
            if need is None or len(w) != need:
                raise Bad()
            day = _canon(w[1], 0, 2**32 - 1)
            if day < last:
                raise Bad()
            last = day
            if op == 'T':
                out.append(f'total={sum(gain.values())}'); continue
            sku = w[2]
            if re.fullmatch('[A-Z]{1,4}', sku) is None:
                raise Bad()
            held = lots.setdefault(sku, [])
            if op == 'B':
                held.append([_canon(w[3], 1, 10**6), _canon(w[4], 0, 10**7)])
            elif op == 'S':
                qty, price = _canon(w[3], 1, 10**6), _canon(w[4], 0, 10**7)
                if qty > sum(q for q, _ in held):
                    out.append('REJECT'); continue
                while qty:
                    take = min(qty, held[0][0])
                    gain[sku] = gain.get(sku, 0) + (price - held[0][1]) * take
                    held[0][0] -= take; qty -= take
                    if held[0][0] == 0:
                        held.pop(0)
            elif op == 'X':
                if re.fullmatch('[2-9]', w[3]) is None:
                    raise Bad()
                n = int(w[3])
                if any(c % n or q * n > 10**12 for q, c in held):
                    out.append('REJECT'); continue
                lots[sku] = [[q * n, c // n] for q, c in held]
            else:
                out.append(f'{sku} held={sum(q for q, _ in held)} basis={sum(q * c for q, c in held)} '
                           f'realized={gain.get(sku, 0)}')
    except Bad:
        return 'ERR'
    return '\n'.join(out)


def _expr_inputs():
    fixed = ['', '\n', '1', '1\n', '1\n\n', ' ', '1 +', '(1', '1)', '()', '2 3', 'x', 'x = 7\nx % -3\n-x / 2\ny',
             '-2^2', '2^3^2', '2^-1', '--3', '- - 3', '(-2)^2', '-(2^2)', '2^-0', '0^0', '0^5', '(-1)^999999999999',
             '1^9223372036854775807', '2^62', '2^63', '-2^63', '(-2)^63', '(-2)^64', '3^40', '3^39',
             '9223372036854775807', '9223372036854775808', '-9223372036854775808', '-9223372036854775807 - 1',
             'm = -9223372036854775807 - 1\nm / -1\nm % -1\nm / 1\nm % 1\n-m\nm * -1\nm - 1\nm', '007', '0', '00',
             '7 / 2', '-7 / 2', '7 / -2', '-7 / -2', '7 % 2', '-7 % 2', '7 % -2', '-7 % -2', '1 / 0', '1 % 0',
             '0 / 5', '5 % 5', '2 * 3 + 4', '2 + 3 * 4', '(2 + 3) * 4', '10 - 4 - 3', '64 / 4 / 2', '100 % 7 % 3',
             '2*-3', '2--3', '2- -3', '-(-(3))', 'a=1\na=a+1\na=a*10\na', 'a = 5\na = 1 / 0\na', 'a = b = 1',
             '1 = 2', 'a =', '= 1', 'a 1', 'ab_9 = 4\nab_9 ^ 2', 'A = 1', '_a = 1', '9a', 'a9 = 3\na9',
             '1\t+ 1', '1 + 1\r', '1 + 1', '١', '  12  ', ' x = 2 \nx', 'x=2\n x + x ', '((((1))))',
             '(1 + 2', '1 + 2)', '3000000000 * 3000000000', '3037000499 * 3037000499', '3037000500 * 3037000500',
             '-3037000500 * 3037000500', '9223372036854775807 + 1', '-9223372036854775807 - 2',
             'x = 3\ny = x ^ x\ny - x\nz', '2 ^ 2 ^ 2 ^ 2', '(2 ^ 2) ^ 3', '-3 ^ 2', '2 ^ -(-3)', '4 % -3 * 2',
             '1 - - - 1', '+1', '1 + + 1', '1 ^', '^ 1', '%', 'x\nx = 1\nx']
    rng = random.Random(20261124)
    atoms = ['0', '1', '2', '3', '7', '10', '-1', 'x', 'y', '(x - 2)', '9223372036854775807', '(-5)']
    ops = [' + ', ' - ', ' * ', ' / ', ' % ', '^', ' ^ -']
    for _ in range(160):
        parts = [rng.choice(atoms)]
        for _ in range(rng.randint(1, 4)):
            parts += [rng.choice(ops), rng.choice(atoms)]
        fixed.append('x = 6\ny = -4\n' + ''.join(parts))
    return fixed


def _fifo_inputs():
    fixed = ['', '\n', 'T 0', 'T 0\n', 'T 0\n\n', 'B 1 AB 3 10\nB 2 AB 2 20\nS 3 AB 4 15\nR 4 AB',
             'R 0 ZZ', 'S 0 AB 1 5', 'B 0 AB 1 5\nS 0 AB 2 5\nR 0 AB', 'B 0 AB 2 5\nS 0 AB 2 3\nR 0 AB\nT 0',
             'B 5 A 1 1\nT 4', 'B 5 A 1 1\nT 5', 'B 0 A 0 1', 'B 0 A 1000000 10000000\nR 0 A',
             'B 0 A 1000001 1', 'B 0 A 1 10000001', 'B 0 A 01 1', 'B 00 A 1 1', 'B 0 a 1 1', 'B 0 ABCDE 1 1',
             'B 0 ABCD 1 1\nR 0 ABCD', 'B 0 A 1 1 ', ' B 0 A 1 1', 'B  0 A 1 1', 'B 0 A 1 1\r', 'Q 0', 'T',
             'T 0 0', 'R 0', 'X 0 A', 'B 4294967295 A 1 1\nT 4294967295', 'B 4294967296 A 1 1',
             'B 0 A 2 10\nX 0 A 2\nR 0 A', 'B 0 A 2 10\nX 0 A 3\nR 0 A', 'B 0 A 2 10\nB 0 A 1 9\nX 0 A 2\nR 0 A',
             'B 0 A 2 10\nX 0 A 1', 'B 0 A 2 10\nX 0 A 10', 'B 0 A 2 10\nX 0 A 02', 'X 0 A 2\nR 0 A',
             'B 0 A 1000000 0\nX 0 A 9\nX 0 A 9\nX 0 A 9\nX 0 A 9\nR 0 A',
             'B 0 A 1000000 0\nX 0 A 9\nX 0 A 9\nX 0 A 9\nX 0 A 9\nX 0 A 9\nX 0 A 9\nX 0 A 9\nR 0 A',
             'B 0 A 1000000 0\nX 0 A 2\nX 0 A 2\nX 0 A 2\nX 0 A 5\nX 0 A 5\nX 0 A 5\nX 0 A 5\nX 0 A 5\nX 0 A 5\nR 0 A',
             'B 0 A 5 100\nS 1 A 2 50\nB 2 A 1 30\nS 3 A 4 10\nR 4 A\nT 4',
             'B 0 A 1 10\nB 0 B 1 10\nS 0 A 1 20\nS 0 B 1 5\nR 0 A\nR 0 B\nT 0',
             'B 0 A 3 7\nS 0 A 3 7\nR 0 A\nS 0 A 1 7\nR 0 A', 'B 0 A 1 1\nT 0\nZ 0', 'B 0 A 1 1\nT 1\nT 0',
             'B 0 A 4 12\nS 0 A 1 0\nX 0 A 4\nR 0 A\nS 0 A 13 1\nR 0 A\nS 0 A 12 1\nR 0 A\nT 0',
             'B 0 A 1000000 10000000\nS 0 A 1000000 0\nT 0', 'B 0 A 6 6\nX 0 A 2\nX 0 A 3\nR 0 A\nX 0 A 2\nR 0 A']
    rng = random.Random(20261125)
    for _ in range(160):
        day, lines = 0, [f'B 0 {rng.choice(["A", "AB"])} {rng.randint(2, 9)} {rng.choice([6, 12, 30])}', f'B 0 B {rng.randint(2, 9)} 18']
        for _ in range(rng.randint(2, 9)):
            day += rng.choice([0, 0, 1, 3])
            sku = rng.choice(['A', 'B', 'AB'])
            kind = rng.choice('BBBSSXRT')
            if kind == 'B':
                lines.append(f'B {day} {sku} {rng.randint(1, 9)} {rng.choice([0, 2, 6, 12, 18, 35, 100])}')
            elif kind == 'S':
                lines.append(f'S {day} {sku} {rng.randint(1, 12)} {rng.choice([0, 5, 20, 40])}')
            elif kind == 'X':
                lines.append(f'X {day} {sku} {rng.choice([2, 3, 6])}')
            elif kind == 'R':
                lines.append(f'R {day} {sku}')
            else:
                lines.append(f'T {day}')
        lines.append(f'T {day}')
        fixed.append('\n'.join(lines) + rng.choice(['', '\n']))
    return fixed


def task(name):
    if name == 'expr-eval':
        spec, oracle, inputs = EXPR, expr_eval, _expr_inputs()
    elif name == 'lot-fifo':
        spec, oracle, inputs = FIFO, lot_fifo, _fifo_inputs()
    else:
        raise ValueError('unknown hard task')
    inputs = list(dict.fromkeys(inputs))
    return dict(name=name, specification=spec, cases=[(s, oracle(s)) for s in inputs],
                exposure='public_development_not_holdout', report_policy='native_end_and_brief_report_v1')


def seed(name):
    public = {'expr-eval': '"1 + 2 * 3"),"7");}', 'lot-fifo': '"T 0"),"total=0");}'}[name]
    return {'README.md': task(name)['specification'] + '\n',
            'Cargo.toml': '[package]\nname="coding-case"\nversion="0.1.0"\nedition="2024"\n[lib]\npath="src/lib.rs"\n',
            'src/lib.rs': 'pub fn run(_input: &str) -> String { String::new() }\n',
            'tests/public.rs': '#[test] fn public_contract(){assert_eq!(coding_case::run(' + public + '\n'}
