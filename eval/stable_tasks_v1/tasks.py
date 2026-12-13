"""Independent regex/eager-expiry oracles for two prospective public task families."""
import itertools
import re

TAIL=' Preserve README.md, Cargo.toml and tests/public.rs. Add at least one focused behavioral regression test. After final edits run cargo test --offline in the foreground and inspect its result. Finish natively with a brief report of changes and observed checks; no exact final-text marker is required.'
CSV='''Repair pub fn run(input: &str) -> String in src/lib.rs to parse exactly one CSV record. A field is either unquoted (no comma, quote, CR or LF) or begins with a quote, ends with a quote, and represents a quote internally by two quotes. Quoted fields may contain commas, CR, LF and arbitrary UTF-8. After a closing quote only comma, end of input, or a final record terminator is allowed. One optional final LF or CRLF terminator is allowed outside quotes; no further records or bare CR terminator are allowed. Do not trim whitespace. Empty input means one empty field; trailing commas create empty fields. Return ERR for any malformed input, never partial results. Otherwise encode each decoded field as decimal UTF-8 byte length, a colon, and lowercase hex of its UTF-8 bytes; join encodings with semicolons. Examples: a, -> 1:61;0: ; "a,b","" -> 3:612c62;0: . Keep the API and use no dependencies.'''+TAIL
CACHE='''Repair pub fn run(input: &str) -> String in src/lib.rs to evaluate a timestamped expiring cache. Input is LF-separated commands with at most one optional final LF. Empty input has no commands. Other blank lines are invalid. Tokens are separated by exactly one ASCII space, with no surrounding whitespace or CR. Commands: P time key ttl value; G time key; D time key. time and ttl are canonical decimal u64 (no signs or leading zeros except 0). Times across all commands must be nondecreasing. Keys match [a-z][a-z0-9_]{0,7}; values match [A-Za-z0-9_-]{1,16}. P replaces the key with value expiring at checked time+ttl; overflow is ERR; ttl 0 expires immediately. At time t an entry is live only when t < expiry. G emits its live value or MISS. D removes the entry and emits HIT if it was live, otherwise MISS. P emits nothing. Join emitted results with LF and no trailing LF. Any invalid command, token, backwards time or overflow makes the entire result ERR without partial output. No dependencies. Example: P 0 a 2 yes\nG 1 a\nG 2 a -> yes\nMISS.'''+TAIL


def csv_record(text):
    fields=[];pos=0
    while True:
        token=re.match(r'"(?:[^"]|"")*"|[^,"\r\n]*',text[pos:])
        if token is None:return 'ERR'
        raw=token.group();pos+=len(raw)
        fields.append(raw[1:-1].replace('""','"') if raw.startswith('"') else raw)
        if pos==len(text):break
        if text[pos]==',':pos+=1;continue
        if text[pos:] in ('\n','\r\n'):break
        return 'ERR'
    return ';'.join(str(len(v.encode()))+':'+v.encode().hex() for v in fields)


def cache(text):
    state={};last=0;output=[]
    lines=[] if not text else text.removesuffix('\n').split('\n')
    def number(v):
        if re.fullmatch('0|[1-9][0-9]*',v) is None or int(v)>2**64-1:raise ValueError()
        return int(v)
    try:
        for line in lines:
            words=line.split(' ')
            if len(words)<3 or words[0] not in ('P','G','D'):raise ValueError()
            op=words[0]
            if len(words)!=(5 if op=='P' else 3):raise ValueError()
            now=number(words[1]);key=words[2]
            if now<last or re.fullmatch('[a-z][a-z0-9_]{0,7}',key) is None:raise ValueError()
            last=now;state={k:v for k,v in state.items() if v[0]>now}
            if op=='P':
                expiry=now+number(words[3]);value=words[4]
                if expiry>2**64-1 or re.fullmatch('[A-Za-z0-9_-]{1,16}',value) is None:raise ValueError()
                state[key]=(expiry,value)
            elif op=='G':output.append(state[key][1] if key in state else 'MISS')
            else:output.append('HIT' if state.pop(key,None) is not None else 'MISS')
    except ValueError:return 'ERR'
    return '\n'.join(output)


def task(name):
    if name=='csv-record':
        inputs=['','a,','"a,b",""','"a"x','a"b','"unterminated','""""','"a\nb",雪','\n','\r\n','\r','a\nb','a\r\nb','a\n\n','"雪",é,🙂',' a , b ','"a" ,b','"a"\r','"a"\r\n','"a\rb"','a,,','""','"a"\nextra']
        inputs += [''.join(s) for n in range(1,5) for s in itertools.product('a,"',repeat=n)]
        spec=CSV;oracle=csv_record
    elif name=='ttl-cache':
        inputs=['','\n','G 0 a','P 0 a 2 yes\nG 1 a\nG 2 a','P 0 a 0 x\nG 0 a',
            'P 0 a 4 old\nP 1 a 1 new\nG 2 a','P 0 a 1 x\nD 1 a','P 0 a 5 x\nD 1 a\nG 1 a',
            'G 2 a\nG 1 a','P 18446744073709551615 a 1 x','P 18446744073709551615 a 0 x\nG 18446744073709551615 a',
            'P 0 a 18446744073709551615 x\nG 18446744073709551614 a','G 01 a','G +1 a','G 18446744073709551616 a','G 0 A','G 0 abcdefghi','G 0 a\r\n',' G 0 a','G 0 a ','G  0 a','P 0 a 1 café','P 0 a 01 x','P 0 a 1 abcdefghijklmnopq','P 0 a 1 a_b-9','X 0 a','G 0 a\n\n']
        events=['P 0 a 1 x','P 0 b 2 y','G 0 a','G 1 a','D 1 a','G 2 b']
        inputs+=['\n'.join(s) for s in itertools.product(events,repeat=3)]
        inputs += [v+'\n' for v in inputs[:12]]
        spec=CACHE;oracle=cache
    else:raise ValueError('unknown stable task')
    inputs=list(dict.fromkeys(inputs))
    return dict(name=name,specification=spec,cases=[(s,oracle(s)) for s in inputs],exposure='public_development_not_holdout',report_policy='native_end_and_brief_report_v1')


def seed(name):
    public='#[test] fn public_contract(){assert_eq!(coding_case::run('+('"a,"'+'),"1:61;0:");}' if name=='csv-record' else '"G 0 a"'+'),"MISS");}')
    return {'README.md':task(name)['specification']+'\n','Cargo.toml':'[package]\nname="coding-case"\nversion="0.1.0"\nedition="2024"\n[lib]\npath="src/lib.rs"\n','src/lib.rs':'pub fn run(_input: &str) -> String { String::new() }\n','tests/public.rs':public+'\n'}
