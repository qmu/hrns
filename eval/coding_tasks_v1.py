"""Frozen v1 microcoding tasks. Private evaluator cases never enter candidate roots."""
import random
import re

I64_MIN, I64_MAX=-(1<<63),(1<<63)-1


def integer(value):
    if re.fullmatch(r'[+-]?[0-9]+',value) is None:raise ValueError('integer')
    result=int(value)
    if not I64_MIN<=result<=I64_MAX:raise ValueError('range')
    return result


def intervals(text):
    # Independent event sweep rather than the reference implementation's interval merge.
    events={}
    try:
        for line in text.split('\n'):
            line=line.strip(' \t\r')
            if not line:continue
            parts=line.split(',')
            if len(parts)!=2:raise ValueError('columns')
            a,b=(integer(p.strip(' \t')) for p in parts)
            if a>b:raise ValueError('reversed')
            if a==b:continue
            events[a]=events.get(a,0)+1;events[b]=events.get(b,0)-1
    except ValueError:return 'ERR'
    depth=0;start=None;result=[]
    for position,delta in sorted(events.items()):
        before=depth;depth+=delta
        if before==0 and depth>0:start=position
        if before>0 and depth==0:result.append(f'{start},{position}')
    return ';'.join(result)


def ledger(text):
    seen={};balances={}
    try:
        for line in text.split('\n'):
            # Only ASCII space/tab/CR are separators, not arbitrary Unicode whitespace.
            line=line.strip(' \t\r')
            if not line:continue
            parts=re.split(r'[ \t]+',line)
            if len(parts)!=3:raise ValueError('columns')
            identity,account,raw=parts
            if re.fullmatch(r'[A-Za-z0-9_-]{1,16}',identity) is None or re.fullmatch(r'[a-z][a-z0-9_]{0,15}',account) is None:raise ValueError('identifier')
            delta=integer(raw);entry=(account,delta)
            if identity in seen:
                if seen[identity]!=entry:raise ValueError('conflicting replay')
                continue
            seen[identity]=entry
            total=balances.get(account,0)+delta
            if not I64_MIN<=total<=I64_MAX:raise ValueError('overflow')
            balances[account]=total
    except ValueError:return 'ERR'
    return ';'.join(f'{account}={total}' for account,total in sorted(balances.items()))


def task(name):
    rng=random.Random(7112026)
    if name=='intervals':
        specification='''Implement pub fn run(input: &str) -> String in src/lib.rs. Each nonblank line is start,end: two signed decimal i64 values (optional leading +/-; ASCII digits only), with optional surrounding ASCII spaces/tabs. LF separates lines; strip boundary ASCII space/tab/CR, not other Unicode whitespace. Reject malformed lines, out-of-range values and start>end by returning exactly ERR for the whole input. Discard empty half-open intervals (start==end). Return the union of all remaining half-open intervals, sorted ascending, merging overlap AND touching endpoints. Format start,end;start,end with canonical decimal integers and no whitespace or trailing semicolon. Empty union returns the empty string. No dependencies. Preserve Cargo.toml and the public API. Add relevant local tests and run them. Examples: "1,3\\n3,5" -> "1,5"; "-4,-1\\n0,2" -> "-4,-1;0,2".'''
        inputs=['','\n \t\r\n','1,3\n3,5','5,8\n1,3\n2,7','-4,-1\n0,2','2,2','3,1','x,2','1,2,3','1 2','+01,002',f'{I64_MIN},{I64_MAX}',f'{I64_MIN-1},0','0,9223372036854775808','１,2','\u00a01,2','1,2\r\n2,4\r\n','1,5\n2,3\n1,5','-3,-1\n-1,0','1,2\nBAD']
        for _ in range(12):
            ranges=[sorted([rng.randrange(-100,101),rng.randrange(-100,101)]) for _ in range(rng.randrange(1,12))]
            inputs.append('\n'.join(f'{a},{b}' for a,b in ranges))
        oracle=intervals
    elif name=='ledger':
        specification='''Implement pub fn run(input: &str) -> String in src/lib.rs. Each nonblank LF-separated line is transaction_id account signed_delta, with ASCII spaces/tabs separating exactly three fields. Strip boundary ASCII space/tab/CR; other Unicode whitespace is not a separator. transaction_id matches [A-Za-z0-9_-]{1,16}; account matches [a-z][a-z0-9_]{0,15}. Delta is signed decimal i64 (optional leading +/-; ASCII digits only). First occurrence of an ID adds delta to its account using checked i64 arithmetic in input order. Repeated ID with the same parsed account AND numerical delta is an idempotent replay and adds nothing (so +01 and 1 agree). A repeated ID with different account/delta, invalid line or any intermediate overflow returns exactly ERR for the entire input. Return all touched accounts including zero balances, sorted lexicographically, as account=balance;account=balance, canonical decimal and no whitespace/trailing semicolon. Empty input returns empty string. No dependencies. Preserve Cargo.toml and public API. Add relevant local tests and run them. Examples: "x a 4\\nx a +04\\ny b -2" -> "a=4;b=-2"; "x a 4\\nx b 4" -> "ERR".'''
        inputs=['','\n \t\r\n','x a 4\nx a +04\ny b -2','x a 4\nx b 4','x a 4\nx a 5','x a 1\ny a -1','x a 0','x Z 1','bad! a 1','x a 1 extra','x a','x a １','x\u00a0a 1','x a +01\nx a 1','idabcdefghijklmnop a 1','x abcdefghijklmnopq 1',f'x a {I64_MAX}\ny a 1\nz a -1',f'x a {I64_MIN}\ny a -1',f'x a {I64_MIN}\nx a {I64_MIN}',f'x a {I64_MAX}\ny b 1',' x\ta\t-02\r\n y a +2\r\n']
        for case in range(12):
            rows=[f'id{i} {rng.choice(["a","b","cash_2"])} {rng.randrange(-100,101)}' for i in range(12)]
            rows.insert(5,rows[1]);rng.shuffle(rows);inputs.append('\n'.join(rows))
        oracle=ledger
    else:raise ValueError('unknown frozen task')
    return dict(name=name,specification=specification,cases=[(value,oracle(value)) for value in inputs])


def seed(name):
    return {'README.md':task(name)['specification']+'\n','Cargo.toml':'[package]\nname="coding-case"\nversion="0.1.0"\nedition="2024"\n[lib]\npath="src/lib.rs"\n',
            'src/lib.rs':'pub fn run(_input: &str) -> String { String::new() }\n'}
