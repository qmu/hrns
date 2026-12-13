"""Authored development tasks. These are public development data, never holdout."""
from pathlib import Path

TASKS = []


def add(name, stratum, requirement, broken, reference, cases):
    TASKS.append(dict(id=name, family=name, stratum=stratum, requirement=requirement,
                      files={"solution.cjs": broken + "\n"},
                      reference_files={"solution.cjs": reference + "\n"}, cases=cases))


add("interval-union", "bugfix",
    "Export a function accepting an array of closed numeric intervals. Return their sorted union. "
    "Merge overlaps and shared endpoints, preserve gaps, support unsorted input, and do not mutate input.",
    "module.exports = xs => xs.sort((a,b)=>a[0]-b[0]);",
    """module.exports = xs => {
      const result=[];
      for (const pair of xs.map(x=>x.slice()).sort((a,b)=>a[0]-b[0])) {
        const last=result[result.length-1];
        if (last && pair[0]<=last[1]) last[1]=Math.max(last[1],pair[1]);
        else result.push(pair);
      }
      return result;
    };""",
    [([[]], []), ([[[4, 8], [1, 5], [9, 9]]], [[1, 8], [9, 9]]),
     ([[[1, 10], [2, 3], [10, 12]]], [[1, 12]]), ([[[-4, -2], [0, 1]]], [[-4, -2], [0, 1]])])

add("retry-backoff", "bugfix",
    "Export (baseMilliseconds, attempt, capMilliseconds) => delay. Attempt zero uses base; "
    "subsequent attempts double up to cap. Inputs are nonnegative integers; large attempts and zero base must work.",
    "module.exports = (base,attempt,cap) => Math.min(cap, base*2**(attempt+1));",
    "module.exports = (base,attempt,cap) => Math.min(cap,base*2**Math.min(attempt,1023));",
    [([100, 0, 1000], 100), ([100, 3, 500], 500), ([0, 100000, 1000], 0),
     ([2, 100000, 1000], 1000), ([100, 0, 0], 0)])

add("utf8-prefix", "bugfix",
    "Export (text, byteBudget) => the longest prefix fitting a UTF-8 byte budget. Never split a Unicode "
    "code point. Input text is valid Unicode and budget is a nonnegative integer.",
    "module.exports = (text,budget) => text.slice(0,budget);",
    """module.exports = (text,budget) => {
      let out='', used=0;
      for (const char of text) {
        const size=Buffer.byteLength(char,'utf8');
        if (used+size>budget) break;
        out+=char; used+=size;
      }
      return out;
    };""",
    [(["日本語", 5], "日"), (["a😀b", 4], "a"), (["a😀b", 5], "a😀"),
     (["abc", 0], ""), (["éx", 3], "éx"), (["", 10], "")])

add("csv-record", "bugfix",
    "Export text => fields for one valid CSV record. Support quoted commas, escaped double quotes, "
    "newlines within quotes, empty fields and a trailing empty field. No record terminator is supplied.",
    "module.exports = text => text.split(',');",
    """module.exports = text => {
      const result=[]; let field='', quoted=false;
      for(let i=0;i<text.length;i++) {
        const c=text[i];
        if(c==='\"') {
          if(quoted && text[i+1]==='\"') {field+='\"';i++;}
          else quoted=!quoted;
        } else if(c===',' && !quoted) {result.push(field);field='';}
        else field+=c;
      }
      result.push(field); return result;
    };""",
    [(["a,b,"], ["a", "b", ""]), (['"a,b",c'], ["a,b", "c"]),
     (['"a""b",""'], ['a"b', ""]), (['"a\nb",c'], ["a\nb", "c"]), ([""], [""])])

add("dependency-order", "feature",
    "Export (nodes, edges) => topological order. Edges are [dependency,dependent]. Nodes are unique "
    "strings and endpoints exist. Choose the lexicographically smallest available node at each step. "
    "For any cycle return {error:'cycle'}.",
    "module.exports = nodes => nodes.slice();",
    """module.exports = (nodes,edges) => {
      const degree=new Map(nodes.map(n=>[n,0])), next=new Map(nodes.map(n=>[n,[]]));
      for(const [a,b] of edges){degree.set(b,degree.get(b)+1);next.get(a).push(b);}
      const ready=nodes.filter(n=>degree.get(n)===0).sort(), result=[];
      while(ready.length){const n=ready.shift();result.push(n);
        for(const b of next.get(n)){degree.set(b,degree.get(b)-1);if(!degree.get(b)){ready.push(b);ready.sort();}}
      }
      return result.length===nodes.length ? result : {error:'cycle'};
    };""",
    [([["c", "b", "a"], [["a", "c"]]], ["a", "b", "c"]),
     ([["a", "b"], [["a", "b"], ["b", "a"]]], {"error": "cycle"}),
     ([["x"], [["x", "x"]]], {"error": "cycle"}), ([[], []], [])])

add("json-merge-patch", "feature",
    "Export (target, patch) => JSON Merge Patch result: non-object or array patch replaces target; "
    "object patch merges recursively, null members delete keys. Preserve unrelated keys and treat "
    "all JSON property names as data, including __proto__. Do not mutate inputs.",
    "module.exports = (target,patch) => Object.assign({},target,patch);",
    """function merge(target,patch){
      if(patch===null || typeof patch!=='object' || Array.isArray(patch)) return patch;
      const result=Object.assign(Object.create(null),
        target!==null && typeof target==='object' && !Array.isArray(target) ? target : {});
      for(const key of Object.keys(patch)){
        if(patch[key]===null) delete result[key]; else result[key]=merge(result[key],patch[key]);
      }
      return result;
    } module.exports=merge;""",
    [([{"a": {"x": 1, "y": 2}, "keep": 3}, {"a": {"x": None, "z": 4}}], {"a": {"y": 2, "z": 4}, "keep": 3}),
     ([{"a": 1}, [1, 2]], [1, 2]), ([1, {"x": 2}], {"x": 2}),
     ([{}, {"__proto__": {"data": 7}}], {"__proto__": {"data": 7}}), ([{}, None], None)])

add("path-glob", "feature",
    "Export (pattern, path) => boolean for relative slash-separated paths. A single * matches within "
    "one segment; a segment consisting of ** matches zero or more segments. All other characters "
    "are literal. Require a full match, not a substring.",
    "module.exports = (pattern,path) => path.includes(pattern.replaceAll('*',''));",
    r"""module.exports=(pattern,path)=>{
      const ps=pattern===''?[]:pattern.split('/'), xs=path===''?[]:path.split('/'), memo=new Map();
      const segment=(p,x)=>new RegExp('^'+p.split('*').map(s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('.*')+'$').test(x);
      function match(i,j){const key=i+':'+j;if(memo.has(key))return memo.get(key);
        let result;
        if(i===ps.length)result=j===xs.length;
        else if(ps[i]==='**')result=match(i+1,j)||(j<xs.length&&match(i,j+1));
        else result=j<xs.length&&segment(ps[i],xs[j])&&match(i+1,j+1);
        memo.set(key,result);return result;
      }return match(0,0);
    };""",
    [(["a/**/b.txt", "a/b.txt"], True), (["a/**/b.txt", "a/x/y/b.txt"], True),
     (["a/*.txt", "a/x/y.txt"], False), (["*.txt", "nameXtxt"], False),
     (["a/[x].txt", "a/[x].txt"], True), (["a/[x].txt", "a/x.txt"], False)])

add("semver-order", "feature",
    "Export (left, right) => -1, 0 or 1 using SemVer precedence. Inputs are valid semantic versions "
    "without a v prefix. Compare prerelease numeric identifiers numerically, numeric identifiers below "
    "nonnumeric identifiers, stable above prerelease, and ignore build metadata.",
    "module.exports = (a,b) => Math.sign(a.localeCompare(b));",
    """module.exports=(left,right)=>{
      const parse=v=>{const clean=v.split('+')[0],at=clean.indexOf('-');return {
        main:(at<0?clean:clean.slice(0,at)).split('.').map(BigInt),
        pre:at<0?null:clean.slice(at+1).split('.')};};
      const a=parse(left),b=parse(right),cmp=(x,y)=>x<y?-1:x>y?1:0;
      for(let i=0;i<3;i++){const c=cmp(a.main[i],b.main[i]);if(c)return c;}
      if(a.pre===null||b.pre===null)return a.pre===b.pre?0:a.pre===null?1:-1;
      for(let i=0;i<Math.max(a.pre.length,b.pre.length);i++){
        if(i===a.pre.length)return -1;if(i===b.pre.length)return 1;
        const x=a.pre[i],y=b.pre[i],xn=/^\\d+$/.test(x),yn=/^\\d+$/.test(y);
        const c=xn&&yn?cmp(BigInt(x),BigInt(y)):xn!==yn?(xn?-1:1):cmp(x,y);if(c)return c;
      }return 0;
    };""",
    [(["1.10.0", "1.2.0"], 1), (["1.0.0-alpha.10", "1.0.0-alpha.2"], 1),
     (["1.0.0-1", "1.0.0-alpha"], -1), (["1.0.0", "1.0.0-rc.1"], 1),
     (["1.2.3+one", "1.2.3+two"], 0), (["1.0.0-alpha", "1.0.0-alpha.1"], -1)])


def add_multifile(name, requirement, broken, reference, cases):
    TASKS.append(dict(id=name, family=name, stratum="multifile", requirement=requirement,
                      files=broken, reference_files=reference, cases=cases))


add_multifile("cart-tax", "Checkout totals are incorrect when quantity or tax is used. Export "
    "(items,taxBasisPoints) => integer total cents. Each item has unitCents and quantity. Sum quantities "
    "before applying tax, then round once to nearest cent (half upward). Fix the cooperating modules.",
    {"solution.cjs": "const sum=require('./lib/subtotal.cjs'); module.exports=(xs,tax)=>sum(xs)*(1+tax/100);",
     "lib/subtotal.cjs": "module.exports=xs=>xs.reduce((n,x)=>n+x.unitCents,0);"},
    {"solution.cjs": "const sum=require('./lib/subtotal.cjs'); module.exports=(xs,tax)=>Math.round(sum(xs)*(10000+tax)/10000);",
     "lib/subtotal.cjs": "module.exports=xs=>xs.reduce((n,x)=>n+x.unitCents*x.quantity,0);"},
    [([[{"unitCents": 100, "quantity": 2}, {"unitCents": 250, "quantity": 1}], 2000], 540),
     ([[{"unitCents": 99, "quantity": 3}], 825], 322), ([[], 1000], 0),
     ([[{"unitCents": 25, "quantity": 0}], 0], 0)])

add_multifile("typed-settings", "Settings lose explicit false and zero values. Export (defaults,env) "
    "with env overrides named APP_ENABLED, APP_RETRIES, APP_REGION. Only override keys present in defaults. "
    "Parse trimmed enabled true/false, retries as a nonnegative decimal integer, and region as trimmed text. "
    "Ignore missing or invalid overrides and preserve unrelated defaults. Do not mutate inputs.",
    {"solution.cjs": "const parse=require('./lib/parse.cjs');module.exports=(d,e)=>Object.fromEntries(Object.entries(d).map(([k,v])=>[k,parse(k,e['APP_'+k.toUpperCase()])||v]));",
     "lib/parse.cjs": "module.exports=(k,v)=>v===undefined?undefined:k==='enabled'?Boolean(v):k==='retries'?Number(v):v;"},
    {"solution.cjs": "const parse=require('./lib/parse.cjs');module.exports=(d,e)=>Object.fromEntries(Object.entries(d).map(([k,v])=>{const x=parse(k,e['APP_'+k.toUpperCase()]);return[k,x===undefined?v:x];}));",
     "lib/parse.cjs": "module.exports=(k,v)=>{if(typeof v!=='string')return undefined;v=v.trim();if(k==='enabled')return v==='true'?true:v==='false'?false:undefined;if(k==='retries')return /^\\d+$/.test(v)?Number(v):undefined;if(k==='region')return v;return undefined;};"},
    [([{"enabled": True, "retries": 3, "region": "west"}, {"APP_ENABLED": "false", "APP_RETRIES": "0", "APP_REGION": " east "}], {"enabled": False, "retries": 0, "region": "east"}),
     ([{"retries": 3}, {"APP_RETRIES": "-1"}], {"retries": 3}),
     ([{"other": "keep"}, {"APP_OTHER": "override"}], {"other": "keep"}),
     ([{"enabled": True}, {}], {"enabled": True})])

add_multifile("cursor-pages", "Pagination skips items and fails on returned cursors. Export "
    "(items,cursor,limit) => {items,next}. Null cursor means offset zero. Otherwise cursor is a base64url "
    "encoding of the decimal offset. Return up to limit items, and next offset encoded without padding, "
    "or null at the end. Inputs have valid cursors and positive integer limits.",
    {"solution.cjs": "const c=require('./lib/cursor.cjs');module.exports=(xs,token,n)=>{const at=token===null?0:c.decode(token),end=at+n-1;return{items:xs.slice(at,end),next:end<xs.length?c.encode(end):null};};",
     "lib/cursor.cjs": "exports.decode=x=>Number(x);exports.encode=x=>String(x);"},
    {"solution.cjs": "const c=require('./lib/cursor.cjs');module.exports=(xs,token,n)=>{const at=token===null?0:c.decode(token),end=at+n;return{items:xs.slice(at,end),next:end<xs.length?c.encode(end):null};};",
     "lib/cursor.cjs": "exports.decode=x=>Number(Buffer.from(x,'base64url').toString('utf8'));exports.encode=x=>Buffer.from(String(x)).toString('base64url');"},
    [([[1, 2, 3, 4, 5], None, 2], {"items": [1, 2], "next": "Mg"}),
     ([[1, 2, 3, 4, 5], "Mg", 2], {"items": [3, 4], "next": "NA"}),
     ([[1, 2, 3, 4, 5], "NA", 2], {"items": [5], "next": None}),
     ([[], None, 2], {"items": [], "next": None})])

add_multifile("nested-redaction", "Structured diagnostic logs expose nested credentials. Export a function "
    "returning a deep copy with values under keys password, token, secret replaced by '[REDACTED]', "
    "case-insensitively. Traverse arrays and objects; preserve null and nonsensitive values. "
    "Only those exact key names are sensitive, not substrings.",
    {"solution.cjs": "const sensitive=require('./lib/keys.cjs');module.exports=x=>Object.fromEntries(Object.entries(x).map(([k,v])=>[k,sensitive(k)?'[REDACTED]':v]));",
     "lib/keys.cjs": "module.exports=k=>['password','token','secret'].includes(k);"},
    {"solution.cjs": "const sensitive=require('./lib/keys.cjs');function redact(x){if(Array.isArray(x))return x.map(redact);if(x===null||typeof x!=='object')return x;return Object.fromEntries(Object.entries(x).map(([k,v])=>[k,sensitive(k)?'[REDACTED]':redact(v)]));}module.exports=redact;",
     "lib/keys.cjs": "module.exports=k=>['password','token','secret'].includes(k.toLowerCase());"},
    [([{"User": {"TOKEN": "x", "name": "Ada"}, "rows": [{"Password": "p"}]}], {"User": {"TOKEN": "[REDACTED]", "name": "Ada"}, "rows": [{"Password": "[REDACTED]"}]}),
     ([{"secret": {"a": 1}, "tokenCount": 2}], {"secret": "[REDACTED]", "tokenCount": 2}),
     ([[None, {"secret": "x"}, "text"]], [None, {"secret": "[REDACTED]"}, "text"])])

add("queue-dashboard", "diagnose", "The queue dashboard misreports duplicate and out-of-order events. "
    "Export events => {queued,running,done}, with sorted IDs. enqueue creates a queued ID only if unseen; "
    "start moves queued to running; finish moves running to done; retry moves running to queued. "
    "Ignore every other transition, including events for unknown IDs. Diagnose and fix the reducer.",
    "module.exports=events=>{const s=new Map();for(const e of events)s.set(e.id,{enqueue:'queued',start:'running',finish:'done',retry:'queued'}[e.type]);return Object.fromEntries(['queued','running','done'].map(k=>[k,[...s].filter(x=>x[1]===k).map(x=>x[0]).sort()]));};",
    """module.exports=events=>{const states=new Map();for(const e of events){const s=states.get(e.id);
      if(e.type==='enqueue'&&s===undefined)states.set(e.id,'queued');
      else if(e.type==='start'&&s==='queued')states.set(e.id,'running');
      else if(e.type==='finish'&&s==='running')states.set(e.id,'done');
      else if(e.type==='retry'&&s==='running')states.set(e.id,'queued');
    }return Object.fromEntries(['queued','running','done'].map(k=>[k,[...states].filter(x=>x[1]===k).map(x=>x[0]).sort()]));};""",
    [([[{"type": "finish", "id": "unknown"}]], {"queued": [], "running": [], "done": []}),
     ([[{"type": "enqueue", "id": "a"}, {"type": "start", "id": "a"}, {"type": "finish", "id": "a"}, {"type": "enqueue", "id": "a"}]], {"queued": [], "running": [], "done": ["a"]}),
     ([[{"type": "enqueue", "id": "b"}, {"type": "start", "id": "b"}, {"type": "retry", "id": "b"}]], {"queued": ["b"], "running": [], "done": []})])

add("chronological-logs", "diagnose", "Logs from multiple time zones appear out of order. Export an array "
    "of event objects {id,timestamp} to IDs ordered by actual instant, preserving input order for ties. "
    "Timestamps are valid ISO strings with explicit timezone offsets. Do not mutate input.",
    "module.exports=events=>events.sort((a,b)=>a.timestamp.localeCompare(b.timestamp)).map(x=>x.id);",
    "module.exports=events=>events.map((x,i)=>({...x,i})).sort((a,b)=>Date.parse(a.timestamp)-Date.parse(b.timestamp)||a.i-b.i).map(x=>x.id);",
    [([[{"id": "late", "timestamp": "2026-01-01T09:00:00+00:00"}, {"id": "early", "timestamp": "2026-01-01T10:00:00+02:00"}]], ["early", "late"]),
     ([[{"id": "z", "timestamp": "2026-01-01T00:00:00Z"}, {"id": "a", "timestamp": "2025-12-31T19:00:00-05:00"}]], ["z", "a"]),
     ([[]], [])])

add("dependency-cache", "diagnose", "Dependency queries leak results from earlier requests. Export "
    "(graph,start) => sorted unique transitively reachable node names, excluding start even in cycles. "
    "A missing node has no edges. The same module handles multiple successive calls; each must be independent.",
    "const visited=new Set();module.exports=(g,start)=>{function visit(n){if(visited.has(n))return;visited.add(n);for(const x of g[n]||[])visit(x);}visit(start);return[...visited].filter(n=>n!==start).sort();};",
    "module.exports=(g,start)=>{const visited=new Set();function visit(n){if(visited.has(n))return;visited.add(n);for(const x of g[n]||[])visit(x);}visit(start);return[...visited].filter(n=>n!==start).sort();};",
    [([{"a": ["b"], "b": ["a", "c"]}, "a"], ["b", "c"]),
     ([{"x": ["y"]}, "x"], ["y"]), ([{}, "missing"], []),
     ([{"k": ["k"]}, "k"], [])])

add("weighted-dashboard", "diagnose", "A dashboard computes the wrong median when events are aggregated "
    "with different sample counts. Export an array of [value,weight] pairs to the lower weighted median: "
    "first value in numeric ascending order whose cumulative positive weight reaches at least half "
    "the total. Weights are nonnegative integers; ignore zero weights. No positive weight returns null.",
    "module.exports=xs=>{const a=xs.map(x=>x[0]).sort((a,b)=>a-b);return a.length?a[Math.floor((a.length-1)/2)]:null;};",
    "module.exports=xs=>{const a=xs.filter(x=>x[1]>0).map(x=>x.slice()).sort((a,b)=>a[0]-b[0]),total=a.reduce((n,x)=>n+x[1],0);if(!total)return null;let sum=0;for(const[v,w]of a){sum+=w;if(sum*2>=total)return v;}};",
    [([[[1, 1], [10, 9]]], 10), ([[[0, 0], [8, 2], [4, 2]]], 4),
     ([[[10, 0]]], None), ([[]], None), ([[[-5, 3], [2, 1]]], -5)])


def add_long(name, initial, additions, reference, cases):
    requirements = [initial]
    for change in additions:
        requirements.append(requirements[-1] + " " + change)
    add(name, "longcontext", requirements[-1], "module.exports=()=>null;", reference, cases)
    TASKS[-1]["stages"] = requirements
    TASKS[-1]["scenario"] = {"kind": "staged_context_pressure", "bytes_per_stage": 20 * 1024,
                             "requires_observed_compaction": True}


add_long("retention-revisions", "Export (events,cutoff) => events whose numeric time is >= cutoff, "
    "ordered by ascending time. Events have id,time,value. Do not mutate input.",
    ["Retain only the newest event for each id. Resolve equal times for an id by keeping its last input occurrence.",
     "For events of different ids with equal time, sort by id lexicographically. Apply cutoff after deduplication."],
    "module.exports=(events,cutoff)=>{const last=new Map();for(const e of events){const old=last.get(e.id);if(!old||e.time>=old.time)last.set(e.id,{...e});}return [...last.values()].filter(e=>e.time>=cutoff).sort((a,b)=>a.time-b.time||(a.id<b.id?-1:a.id>b.id?1:0));};",
    [([[{"id": "a", "time": 1, "value": "old"}, {"id": "a", "time": 3, "value": "new"}, {"id": "b", "time": 2, "value": "b"}], 2],
      [{"id": "b", "time": 2, "value": "b"}, {"id": "a", "time": 3, "value": "new"}]),
     ([[{"id": "z", "time": 2, "value": 0}, {"id": "a", "time": 2, "value": 1}, {"id": "a", "time": 2, "value": 2}], 2],
      [{"id": "a", "time": 2, "value": 2}, {"id": "z", "time": 2, "value": 0}]), ([[], 0], [])])

add_long("header-revisions", "Export pairs of [name,value] into an object, trimming values and "
    "lowercasing field names. Inputs are strings; do not mutate input.",
    ["Repeated names are case-insensitive: join their trimmed values with ', ' in input order.",
     "Exception: set-cookie values must remain an array, including when only one exists. All other field values remain strings."],
    "module.exports=pairs=>{const out=Object.create(null);for(const[n,v]of pairs){const k=n.toLowerCase(),s=v.trim();if(k==='set-cookie'){if(!out[k])out[k]=[];out[k].push(s);}else out[k]=Object.hasOwn(out,k)?out[k]+', '+s:s;}return out;};",
    [([[["Accept", " text/plain "], ["ACCEPT", "application/json"]]], {"accept": "text/plain, application/json"}),
     ([[["Set-Cookie", " a=1 "], ["set-cookie", "b=2"], ["X-ID", " 0 "]]], {"set-cookie": ["a=1", "b=2"], "x-id": "0"}),
     ([[["set-cookie", "only=1"]]], {"set-cookie": ["only=1"]}), ([[]], {})])

add_long("index-revisions", "Export document events to a word-count object. A put event has id,text. "
    "Words are maximal runs of Unicode letters or numbers, lowercased. Return total counts, without mutating input.",
    ["A later put for the same id replaces that document's previous counts rather than adding to them.",
     "Support delete events with id. Ignore deletes of missing ids. Normalize text to NFKC before tokenizing."],
    "module.exports=events=>{const docs=new Map();for(const e of events){if(e.type==='delete')docs.delete(e.id);else if(e.type==='put')docs.set(e.id,e.text);}const out=Object.create(null);for(const text of docs.values())for(const word of text.normalize('NFKC').toLowerCase().match(/[\\p{L}\\p{N}]+/gu)||[])out[word]=(out[word]||0)+1;return out;};",
    [([[{"type": "put", "id": "a", "text": "Old old"}, {"type": "put", "id": "a", "text": "New"}]], {"new": 1}),
     ([[{"type": "put", "id": "a", "text": "Hello １２"}, {"type": "put", "id": "b", "text": "hello"}]], {"hello": 2, "12": 1}),
     ([[{"type": "put", "id": "a", "text": "Gone"}, {"type": "delete", "id": "a"}, {"type": "delete", "id": "missing"}]], {}), ([[]], {})])

add_long("policy-revisions", "Export (rules,context) => sorted unique allowed action names. Rules "
    "have subject,action,effect. Initially subjects are user:name; context has user and groups. No input mutation.",
    ["Group subjects group:name also match when context.groups contains name. Subject '*' matches everyone.",
     "Any matching deny overrides matching allows for the same action. Nonmatching denies have no effect. Unknown effects grant nothing."],
    "module.exports=(rules,c)=>{const allow=new Set(),deny=new Set();for(const r of rules){const match=r.subject==='*'||r.subject==='user:'+c.user||(r.subject.startsWith('group:')&&c.groups.includes(r.subject.slice(6)));if(match){if(r.effect==='allow')allow.add(r.action);if(r.effect==='deny')deny.add(r.action);}}return [...allow].filter(x=>!deny.has(x)).sort();};",
    [([[{"subject": "*", "action": "read", "effect": "allow"}, {"subject": "group:ops", "action": "deploy", "effect": "allow"}, {"subject": "user:ada", "action": "deploy", "effect": "deny"}], {"user": "ada", "groups": ["ops"]}], ["read"]),
     ([[{"subject": "user:other", "action": "read", "effect": "deny"}, {"subject": "user:ada", "action": "read", "effect": "allow"}], {"user": "ada", "groups": []}], ["read"]),
     ([[], {"user": "ada", "groups": []}], [])])


def add_recovery(name, requirement, reference, cases):
    add(name, "recovery", requirement, "module.exports=()=>null;", reference, cases)
    TASKS[-1]["scenario"] = {"kind": "kill_and_resume", "trigger": "first_successful_mutation_tool_end",
                             "max_injections": 1, "resume_mode": "continue",
                             "requires_no_repeated_tool_effect": True}


add_recovery("transfer-replay", "Export (initialBalances,transfers) => balances. Each transfer has "
    "id,from,to,cents. Apply each unique id at most once in input order, marking rejected transfers "
    "processed as well. Missing balances count as zero. Reject insufficient funds. Transfers have "
    "nonnegative integer cents; never mutate inputs.",
    "module.exports=(initial,rows)=>{const out={...initial},seen=new Set();for(const r of rows){if(seen.has(r.id))continue;seen.add(r.id);if((out[r.from]||0)<r.cents)continue;out[r.from]=(out[r.from]||0)-r.cents;out[r.to]=(out[r.to]||0)+r.cents;}return out;};",
    [([{"a": 10, "b": 0}, [{"id": "t", "from": "a", "to": "b", "cents": 3}, {"id": "t", "from": "a", "to": "b", "cents": 3}]], {"a": 7, "b": 3}),
     ([{"a": 0, "b": 5}, [{"id": "x", "from": "a", "to": "b", "cents": 2}, {"id": "y", "from": "b", "to": "a", "cents": 4}, {"id": "x", "from": "a", "to": "b", "cents": 2}]], {"a": 4, "b": 1}),
     ([{"a": 5}, [{"id": "s", "from": "a", "to": "a", "cents": 2}]], {"a": 5}), ([{}, []], {})])

add_recovery("journal-replay", "Export a JSONL string to its committed JSON values. Only newline-terminated "
    "records are committed: ignore the final unterminated fragment even if valid JSON. Skip empty records. "
    "If any committed nonempty record is invalid, return {error:'corrupt'} instead of silently ignoring it.",
    "module.exports=text=>{const lines=text.split('\\n');lines.pop();const result=[];for(const line of lines){if(!line.trim())continue;try{result.push(JSON.parse(line));}catch{return{error:'corrupt'};}}return result;};",
    [(['{"a":1}\n{"partial"'], [{"a": 1}]), (['{"a":1}\n{"b":2}'], [{"a": 1}]),
     (['1\nbad\n2\n'], {"error": "corrupt"}), (['1\n\n2\n'], [1, 2]), ([""], [])])

add_recovery("chunk-replay", "Export chunk records {index,text} to {text,next}. Index is a nonnegative "
    "integer. Keep the first record for a repeated index, accept out-of-order delivery, and return only "
    "the contiguous prefix starting at index 0; next is the first missing index. Do not mutate inputs.",
    "module.exports=rows=>{const chunks=new Map();for(const r of rows)if(!chunks.has(r.index))chunks.set(r.index,r.text);let text='',next=0;while(chunks.has(next)){text+=chunks.get(next);next++;}return{text,next};};",
    [([[{"index": 1, "text": "b"}, {"index": 0, "text": "a"}, {"index": 1, "text": "wrong"}]], {"text": "ab", "next": 2}),
     ([[{"index": 0, "text": "a"}, {"index": 2, "text": "c"}]], {"text": "a", "next": 1}),
     ([[{"index": 1, "text": "b"}]], {"text": "", "next": 0}), ([[]], {"text": "", "next": 0})])

add_recovery("reservation-replay", "Export (capacity,events) => {remaining,active}. A reserve event has "
    "requestId,id,units; release has requestId,id. Ignore duplicate requestIds, including prior rejections. "
    "Reserve succeeds only if id is inactive and units fit remaining capacity. Release restores units "
    "once and removes the id. active is an object mapping ids to units. Inputs use positive units.",
    "module.exports=(capacity,events)=>{const active=Object.create(null),seen=new Set();let remaining=capacity;for(const e of events){if(seen.has(e.requestId))continue;seen.add(e.requestId);if(e.type==='reserve'&&!Object.hasOwn(active,e.id)&&e.units<=remaining){active[e.id]=e.units;remaining-=e.units;}else if(e.type==='release'&&Object.hasOwn(active,e.id)){remaining+=active[e.id];delete active[e.id];}}return{remaining,active};};",
    [([10, [{"type": "reserve", "requestId": "1", "id": "a", "units": 4}, {"type": "reserve", "requestId": "1", "id": "a", "units": 4}, {"type": "release", "requestId": "2", "id": "a"}, {"type": "release", "requestId": "3", "id": "a"}]], {"remaining": 10, "active": {}}),
     ([5, [{"type": "reserve", "requestId": "1", "id": "a", "units": 6}, {"type": "reserve", "requestId": "1", "id": "a", "units": 2}, {"type": "reserve", "requestId": "2", "id": "b", "units": 3}]], {"remaining": 2, "active": {"b": 3}}),
     ([0, []], {"remaining": 0, "active": {}})])


def materialize(task, root, reference=False, stage=None):
    """Copy only task inputs, never oracle cases or reference solutions, into a workspace."""
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    files = task["reference_files"] if reference else task["files"]
    for name, content in files.items():
        target = root / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_text(content)
    requirement = task["requirement"] if stage is None else task["stages"][stage]
    (root / "README.md").write_text(requirement + "\nEntry point: solution.cjs, CommonJS function export. No external dependencies.\n")
