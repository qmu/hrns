// Evaluation-only lexical line inventory. Parse text; never import counted files.
const ts = require(process.env.HRNS_TS_PARSER);
if (ts.version !== '5.9.3') throw new Error('pinned TypeScript 5.9.3 required');
const kinds = {ts:ts.ScriptKind.TS,tsx:ts.ScriptKind.TSX,js:ts.ScriptKind.JS,
  jsx:ts.ScriptKind.JSX,mjs:ts.ScriptKind.JS,cjs:ts.ScriptKind.JS};
function count(path, text) {
  const kind = kinds[path.split('.').pop()];
  if (!kind || typeof text !== 'string' || Buffer.byteLength(text)>16*1024*1024)
    throw new Error('unsupported source or size');
  const source = ts.createSourceFile(path,text,ts.ScriptTarget.Latest,true,kind);
  if (source.parseDiagnostics.length) return {status:'parse_error',codes:source.parseDiagnostics.map(d=>d.code)};
  const lines=text.split('\n'),starts=[0];
  for(let i=0;i<lines.length-1;i++) starts.push(starts[i]+lines[i].length+1);
  const touched=new Set();
  function mark(start,end) {
    if(start>=end)return;
    let lo=0,hi=starts.length;
    while(lo<hi){const mid=(lo+hi)>>>1;if(starts[mid]<=start)lo=mid+1;else hi=mid;}
    for(let i=lo-1;i<starts.length && starts[i]<end;i++)
      if(lines[i].trim())touched.add(i+1);
  }
  function walk(node) {
    if(node.kind>=ts.SyntaxKind.FirstJSDocNode && node.kind<=ts.SyntaxKind.LastJSDocNode)return;
    const children=node.getChildren(source);
    if(children.length){for(const child of children)walk(child);return;}
    if(node.kind>=ts.SyntaxKind.FirstToken && node.kind<=ts.SyntaxKind.LastToken)
      mark(node.getStart(source,false),node.end);
  }
  walk(source);
  return {status:'parsed',all_token_lines:touched.size,lines:[...touched].sort((a,b)=>a-b)};
}
const readline=require('node:readline').createInterface({input:process.stdin,crlfDelay:Infinity});
readline.on('line',line=>{
  try{const input=JSON.parse(line);process.stdout.write(JSON.stringify(count(input.path,input.source))+'\n');}
  catch{process.stdout.write(JSON.stringify({status:'unsupported_input'})+'\n');}
});
