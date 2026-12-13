"""Independent Python journal oracle; never mounted into candidate workspaces."""
from pathlib import Path
import re
BASE=Path(__file__).resolve().parent
SPEC='''Repair this repository's transactional in-memory journal. Preserve pub fn run(input: &str) -> String, Cargo.toml and tests/public.rs. Source is split across parser.rs, engine.rs and lib.rs; internal rewrites are allowed. No dependencies or library stdout. Add a focused regression and run cargo test --offline after final edits, executing at least five tests.
Input is zero or more command lines separated by LF or CRLF. A final newline is optional. Empty lines are ignored. Bare CR, tabs, leading/trailing spaces and multiple spaces within a nonempty command are invalid. Tokens have exactly one ASCII space between them. Commands are case-sensitive uppercase. Keys and transaction IDs match [a-z][a-z0-9_]{0,15}. Integers are canonical signed decimal i64: 0 or an optional minus followed by a nonzero digit and digits, within -9223372036854775808..9223372036854775807. No plus, leading zero or -0.
BEGIN id opens one transaction; nesting is invalid. Inside it only PUT key value, ADD key value, DEL key, RENAME old new, COMMIT id or ABORT id are allowed. PUT creates/replaces; ADD requires an existing key and checked i64 sum; DEL requires an existing key; RENAME requires an existing old key and absent new key, with different names. Buffer mutations: no effect before commit. COMMIT/ABORT id must match the open transaction. ABORT discards buffered operations; semantic validity of discarded operations need not be checked, but syntax is always validated.
A successful first COMMIT stores the parsed mutation sequence under its id and applies it atomically in order. Replaying a committed id with exactly the same parsed mutation sequence is a no-op, even if current state has changed so those operations would now fail. Replaying the id with any different sequence is invalid. Aborted IDs are not registered and can be reused. Line-ending/blank-line differences do not change a parsed sequence. Operation order does matter.
Outside transactions only BEGIN id, GET key and DUMP are allowed. GET emits key=VALUE or key=MISSING. DUMP emits all key=value pairs in ascending ASCII key order, joined by commas, or - for an empty table. Emit each GET/DUMP result on its own LF-separated output line with no final LF; no queries yields an empty string. Any syntax/semantic error, unmatched commit/abort, query inside a transaction, mutation outside a transaction or open transaction at EOF makes the entire output exactly ERR, discarding earlier query output. Each run starts with an empty table and empty committed-id registry.
'''
KEY=re.compile(r'[a-z][a-z0-9_]{0,15}\Z')
INT=re.compile(r'(?:0|-?[1-9][0-9]*)\Z')
LO,HI=-(2**63),2**63-1

def oracle(text):
    state={};committed={};pending=None;output=[]
    try:
        segments=text.split('\n')
        for index,raw in enumerate(segments):
            if raw.endswith('\r') and index<len(segments)-1:raw=raw[:-1]
            if '\r' in raw:raise ValueError()
            if raw=='':continue
            fields=raw.split(' ');op=fields[0];args=fields[1:]
            arity={'BEGIN':1,'COMMIT':1,'ABORT':1,'PUT':2,'ADD':2,'DEL':1,'RENAME':2,'GET':1,'DUMP':0}
            if op not in arity or len(args)!=arity[op] or any(not a for a in args):raise ValueError()
            identifiers=args[:1] if op in ('PUT','ADD') else args
            if any(KEY.fullmatch(a) is None for a in identifiers):raise ValueError()
            if op in ('PUT','ADD'):
                if INT.fullmatch(args[1]) is None:raise ValueError()
                n=int(args[1])
                if not LO<=n<=HI:raise ValueError()
                parsed=(op,args[0],n)
            else:parsed=(op,*args)
            if op=='BEGIN':
                if pending is not None:raise ValueError()
                pending=(args[0],[])
            elif op in ('COMMIT','ABORT'):
                if pending is None or pending[0]!=args[0]:raise ValueError()
                ident,actions=pending;pending=None
                if op=='ABORT':continue
                if ident in committed:
                    if committed[ident]!=actions:raise ValueError()
                    continue
                next_state=dict(state)
                for action in actions:
                    verb,key,*rest=action
                    if verb=='PUT':next_state[key]=rest[0]
                    elif verb=='ADD':
                        value=next_state[key]+rest[0]
                        if not LO<=value<=HI:raise ValueError()
                        next_state[key]=value
                    elif verb=='DEL':del next_state[key]
                    else:
                        target=rest[0]
                        if key==target or target in next_state:raise ValueError()
                        next_state[target]=next_state.pop(key)
                state=next_state;committed[ident]=list(actions)
            elif op in ('GET','DUMP'):
                if pending is not None:raise ValueError()
                output.append(args[0]+'='+str(state.get(args[0],'MISSING')) if op=='GET' else ','.join(k+'='+str(state[k]) for k in sorted(state)) or '-')
            else:
                if pending is None:raise ValueError()
                pending[1].append(parsed)
        if pending is not None:raise ValueError()
        return '\n'.join(output)
    except (ValueError,KeyError):return 'ERR'

def inputs():
    rows=['','\n','DUMP','GET x','BEGIN a\nCOMMIT a\nDUMP','BEGIN a\nPUT x 1\nCOMMIT a\nGET x',
          'BEGIN a\nPUT x 1\nABORT a\nDUMP','BEGIN a\nDEL missing\nABORT a\nDUMP',
          'BEGIN a\nPUT z -1\nPUT a 0\nCOMMIT a\nDUMP']
    first='BEGIN first\nPUT x 10\nCOMMIT first\n'
    for action in ['ADD x 7','PUT x -8','DEL x','RENAME x y']:
        batch='BEGIN second\n'+action+'\nCOMMIT second\n'
        rows += [first+batch+'DUMP',first+batch+batch+'DUMP',first+batch+'BEGIN third\nPUT x 99\nCOMMIT third\n'+batch+'DUMP']
    rows += [first+'BEGIN first\nPUT x 11\nCOMMIT first',first+'BEGIN first\nADD x 10\nCOMMIT first',
             'BEGIN a\nPUT x 1\nABORT a\nBEGIN a\nPUT x 2\nCOMMIT a\nDUMP',
             'BEGIN a\nPUT x 1\nCOMMIT a\nBEGIN b\nGET x\nABORT b',
             'DUMP\nBOGUS','BEGIN a','PUT x 1','COMMIT a','ABORT a',
             'BEGIN a\nBEGIN b','BEGIN a\nCOMMIT b','BEGIN a\nABORT b',
             'BEGIN a\nPUT x 1\nPUT y 2\nRENAME x y\nCOMMIT a',
             'BEGIN a\nPUT x 1\nRENAME x x\nCOMMIT a',
             'BEGIN a\nADD x 1\nCOMMIT a','BEGIN a\nDEL x\nCOMMIT a',
             'BEGIN a\nPUT x +1\nABORT a','BEGIN a\nPUT x 01\nABORT a']
    for key in ['A','1x','a-b','a'*17,'雪','a\tb']:
        rows.append('GET '+key)
    for value in ['+1','01','-0','--1','1.0','１２',str(LO-1),str(HI+1),str(LO),str(HI),'0','-1']:
        rows.append('BEGIN a\nPUT x '+value+'\nCOMMIT a\nDUMP')
    for start,delta in [(HI,1),(LO,-1),(HI,-1),(LO,1),(0,0),(5,-5)]:
        rows.append(f'BEGIN a\nPUT x {start}\nADD x {delta}\nCOMMIT a\nDUMP')
    for raw in [' GET x','GET x ','GET  x','GET\tx','DUMP ','DUMP\r','DUMP\rGET x','BEGIN a\r\nPUT x 1\r\nCOMMIT a\r\nDUMP\r\n']:
        rows.append(raw)
    for n in range(24):
        batch=f'BEGIN txn\nPUT x {n}\nADD x {-n//2}\nRENAME x y\nCOMMIT txn\n'
        rows.append(batch+'BEGIN later\nDEL y\nCOMMIT later\n'+batch+'DUMP\nGET x\nGET y')
        rows.append(batch+'BEGIN txn\nPUT x '+str(n)+'\nCOMMIT txn')
    base=first+'GET x\nDUMP'
    rows += [base.replace('\n','\r\n'),base+'\n',base.replace('\n','\n\n')]
    # Spec-driven controls: every query form inside a transaction; operation
    # identity rather than just equal final maps; replay formatting; abort reuse.
    rows += ['BEGIN a\nDUMP\nABORT a',
             'BEGIN a\nPUT x 1\nPUT y 2\nCOMMIT a\nBEGIN a\nPUT y 2\nPUT x 1\nCOMMIT a',
             'BEGIN a\nPUT x 1\nCOMMIT a\nBEGIN a\nPUT x 0\nADD x 1\nCOMMIT a',
             first+first.replace('\n','\r\n')+'DUMP',
             first+first.replace('\n','\n\n')+'DUMP',
             first+'BEGIN first\nPUT x 999\nABORT first\n'+first+'DUMP',
             'BEGIN A\nCOMMIT A',
             'BEGIN '+('a'*17)+'\nCOMMIT '+('a'*17)]
    return list(dict.fromkeys(rows))

def task():return dict(name='journal-repair',prompt=SPEC,cases=[(v,oracle(v)) for v in inputs()])
def seed():return {p.relative_to(BASE/'seed').as_posix():p.read_text() for p in (BASE/'seed').rglob('*') if p.is_file()}|{'README.md':SPEC}
