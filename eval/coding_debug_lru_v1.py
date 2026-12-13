"""Prospective multi-file repair task; independent ordered-map oracle, no inference."""
from collections import OrderedDict
import random,re

SPEC='''Repair the existing LRU cache implementation. Public API: pub fn run(input: &str) -> String.
A fresh run starts with capacity 2 and no entries. Commands are case-sensitive LF-separated lines; ignore blank lines after stripping only boundary ASCII space, tab and CR. Separate fields by ASCII spaces/tabs only, not other Unicode whitespace.
PUT KEY VALUE inserts or updates and makes that entry most recently used. Keys match [A-Za-z][A-Za-z0-9_]{0,7}. VALUE is signed ASCII decimal i64, optional leading +/- and leading zeros. Overflow or malformed numbers are invalid. When full, evict the least recently used entry. At capacity zero PUT stores nothing.
GET KEY returns its canonical decimal value or - if absent. A hit makes that entry most recently used; a miss changes nothing.
RESIZE N changes capacity (unsigned ASCII decimal 0..16, no sign; leading zeros allowed). Evict least recently used entries until the bound is met, preserving the order of survivors.
DUMP returns all entries from least to most recently used as key=value;key=value with no spaces or trailing semicolon; empty cache produces an empty output line.
Only GET and DUMP produce output; join their lines with LF, with no extra LF. Empty output lines are retained: a final empty DUMP can make the joined result end with LF. If any command is invalid, return exactly ERR for the whole input, even if earlier commands produced output. Empty input returns empty string.
Preserve Cargo.toml and the public run signature. You may simplify implementation. Existing source is split across lib.rs, command.rs and cache.rs. Add at least one focused regression test to the four existing tests and run cargo test --offline as one foreground command after edits. A successful final check must run at least five tests. Do not ask for confirmation.
Example: PUT a 1\nPUT b 2\nGET a\nPUT c 3\nDUMP returns 1\na=1;c=3.
'''
MANIFEST='[package]\nname="coding-case"\nversion="0.1.0"\nedition="2024"\n[lib]\npath="src/lib.rs"\n'
LIB='''mod cache;
mod command;
pub fn run(input: &str) -> String {
    let mut cache=cache::Cache::new(2);let mut output=Vec::new();
    for raw in input.split('\\n') {
        let line=raw.trim_matches([' ','\\t','\\r']);if line.is_empty(){continue;}
        let Some(cmd)=command::parse(line) else{return "ERR".into()};
        match cmd {
            command::Command::Put(k,v)=>cache.put(k,v),
            command::Command::Get(k)=>output.push(cache.get(&k).map_or_else(||"-".into(),|v|v.to_string())),
            command::Command::Resize(n)=>cache.resize(n),
            command::Command::Dump=>output.push(cache.dump()),
        }
    }
    output.join("\\n")
}
#[cfg(test)] mod tests {
    use super::run;
    #[test] fn get_updates_recency(){assert_eq!(run("PUT a 1\\nPUT b 2\\nGET a\\nPUT c 3\\nDUMP"),"1\\na=1;c=3");}
    #[test] fn shrink_keeps_newest(){assert_eq!(run("PUT a 1\\nPUT b 2\\nRESIZE 1\\nDUMP"),"b=2");}
    #[test] fn unicode_separator_is_invalid(){assert_eq!(run("PUT\\u{a0}a 1"),"ERR");}
    #[test] fn errors_replace_prior_output(){assert_eq!(run("GET a\\nBAD"),"ERR");}
}
'''
CACHE='''pub struct Cache {capacity:usize,items:Vec<(String,i64)>}
impl Cache {
    pub fn new(capacity:usize)->Self{Self{capacity,items:Vec::new()}}
    pub fn put(&mut self,key:String,value:i64){
        if self.capacity==0{return;}
        if let Some(i)=self.items.iter().position(|(k,_)|k==&key){self.items.remove(i);}
        if self.items.len()>=self.capacity{self.items.remove(0);}
        self.items.push((key,value));
    }
    pub fn get(&mut self,key:&str)->Option<i64>{
        let i=self.items.iter().position(|(k,_)|k==key)?;
        let item=self.items.remove(i);let value=item.1;self.items.push(item);Some(value)
    }
    pub fn resize(&mut self,capacity:usize){self.capacity=capacity;while self.items.len()>capacity{self.items.remove(0);}}
    pub fn dump(&self)->String{self.items.iter().map(|(k,v)|format!("{k}={v}")).collect::<Vec<_>>().join(";")}
}
#[cfg(test)] mod regression {
    use super::Cache;
    #[test] fn updating_existing_key_moves_it_without_evicting_another(){
        let mut c=Cache::new(2);c.put("a".into(),1);c.put("b".into(),2);c.put("a".into(),3);
        assert_eq!(c.dump(),"b=2;a=3");
    }
}
'''
COMMAND='''pub enum Command {Put(String,i64),Get(String),Resize(usize),Dump}
fn key(s:&str)->bool {let b=s.as_bytes();!b.is_empty()&&b.len()<=8&&b[0].is_ascii_alphabetic()&&b.iter().all(|c|c.is_ascii_alphanumeric()||*c==b'_')}
pub fn parse(line:&str)->Option<Command>{
    let fields:Vec<_>=line.split(|c|c==' '||c=='\\t').filter(|s|!s.is_empty()).collect();
    match fields.as_slice(){
        ["PUT",k,v] if key(k)=>Some(Command::Put((*k).into(),v.parse::<i64>().ok()?)),
        ["GET",k] if key(k)=>Some(Command::Get((*k).into())),
        ["RESIZE",n] if !n.is_empty()&&n.bytes().all(|c|c.is_ascii_digit())=>{let n=n.parse::<usize>().ok()?;if n<=16{Some(Command::Resize(n))}else{None}},
        ["DUMP"]=>Some(Command::Dump),_=>None,
    }
}
'''
REPAIRS={'src/cache.rs':CACHE,'src/command.rs':COMMAND}

def seed(name='lru-repair'):
    if name!='lru-repair':raise ValueError('unknown task')
    broken=CACHE.split('#[cfg(test)] mod regression')[0]
    broken=broken.replace('self.items.remove(0);','self.items.pop();')
    broken=broken.replace('let item=self.items.remove(i);let value=item.1;self.items.push(item);Some(value)','Some(self.items[i].1)')
    broken=broken.replace('if let Some(i)=self.items.iter().position(|(k,_)|k==&key){self.items.remove(i);}','if let Some(i)=self.items.iter().position(|(k,_)|k==&key){self.items[i].1=value;return;}')
    parser=COMMAND.replace("line.split(|c|c==' '||c=='\\t').filter(|s|!s.is_empty())",'line.split_whitespace()')
    return {'README.md':SPEC,'Cargo.toml':MANIFEST,'src/lib.rs':LIB,'src/cache.rs':broken,'src/command.rs':parser}

def oracle(text):
    data=OrderedDict();capacity=2;output=[]
    for raw in text.split('\n'):
        line=raw.strip(' \t\r')
        if not line:continue
        fields=re.split('[ \t]+',line)
        valid_key=lambda k:re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,7}',k) is not None
        if len(fields)==3 and fields[0]=='PUT' and valid_key(fields[1]) and re.fullmatch('[+-]?[0-9]+',fields[2]):
            value=int(fields[2])
            if not -(1<<63)<=value<(1<<63):return 'ERR'
            if capacity:
                data[fields[1]]=value;data.move_to_end(fields[1])
                while len(data)>capacity:data.popitem(last=False)
        elif len(fields)==2 and fields[0]=='GET' and valid_key(fields[1]):
            if fields[1] in data:output.append(str(data[fields[1]]));data.move_to_end(fields[1])
            else:output.append('-')
        elif len(fields)==2 and fields[0]=='RESIZE' and re.fullmatch('[0-9]+',fields[1]) and int(fields[1])<=16:
            capacity=int(fields[1])
            while len(data)>capacity:data.popitem(last=False)
        elif fields==['DUMP']:output.append(';'.join(f'{k}={v}' for k,v in data.items()))
        else:return 'ERR'
    return '\n'.join(output)

def task():
    inputs=['',' \t\r\n','GET a\nDUMP','PUT Abcdef_1 -0\nGET Abcdef_1','RESIZE 0\nPUT a 9223372036854775808','\u00a0','DUMP','GET a','PUT a 1\nPUT b 2\nGET a\nPUT c 3\nDUMP','PUT a 1\nPUT b 2\nPUT a 3\nDUMP','PUT a 1\nPUT b 2\nRESIZE 1\nDUMP','PUT a 1\nRESIZE 0\nPUT b 2\nGET b\nDUMP\nRESIZE 2\nPUT b 3\nDUMP','PUT a 0\nGET missing\nDUMP','PUT a -9223372036854775808\nPUT b +9223372036854775807\nDUMP','PUT a 9223372036854775808','PUT a -9223372036854775809','PUT a +01\nGET a','GET a\nBAD','RESIZE +1','RESIZE -1','RESIZE 17','RESIZE 0002\nDUMP','PUT a\u00a01','PUT\u00a0a 1','PUT é 1','PUT _a 1','PUT abcdefghi 1','PUT A_1 1\r\n GET A_1\r\n','PUT a １','PUT a 1 extra','DUMP extra','RESIZE 16\n'+'\n'.join(f'PUT K{i} {i}' for i in range(32))+'\nDUMP']
    rng=random.Random(13112026)
    for _ in range(24):
        lines=[]
        for _ in range(25):
            k=rng.choice(['a','b','C_1','x2']);cmd=rng.randrange(4)
            lines.append(f'PUT {k} {rng.randrange(-99,100)}' if cmd==0 else f'GET {k}' if cmd==1 else f'RESIZE {rng.randrange(6)}' if cmd==2 else 'DUMP')
        inputs.append('\n'.join(lines))
    cases=[(text,oracle(text)) for text in inputs]
    assert sum(len(result.encode())*2+1 for _,result in cases)<65536
    return dict(name='lru-repair',specification=SPEC,cases=cases)
