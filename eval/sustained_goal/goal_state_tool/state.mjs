// Evaluation-only explicit claim storage. Never chooses work or completion.
import fs from 'node:fs';
import path from 'node:path';
const allowed=new Set(['goal_id','revision','status','reason','wait_seconds']);
function validate(value) {
  if (!value || typeof value!=='object' || Array.isArray(value) || Object.keys(value).some(k=>!allowed.has(k))
      || value.goal_id!=='sustained' || !Number.isSafeInteger(value.revision) || value.revision<1 || value.revision>1e9
      || !['active','waiting','completed','blocked'].includes(value.status)) throw new Error('Invalid explicit lifecycle');
  const reason='reason' in value?value.reason:'';
  if (typeof reason!=='string' || Buffer.from(reason,'utf8').toString('utf8')!==reason || Buffer.byteLength(reason)>4096
      || (['waiting','blocked'].includes(value.status) && !reason.trim())) throw new Error('Invalid lifecycle reason');
  if (value.status==='waiting') {
    if (!Number.isSafeInteger(value.wait_seconds) || value.wait_seconds<1 || value.wait_seconds>86400) throw new Error('Invalid wait');
  } else if ('wait_seconds' in value) throw new Error('wait_seconds belongs only to waiting. For active, completed or blocked, omit wait_seconds entirely; the existing claim is unchanged.');
  return value;
}
function read(file) {
  let fd;
  try {fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);}
  catch(error) {if(error.code==='ENOENT')return null;throw error;}
  try {
    const before=fs.fstatSync(fd);
    if (!before.isFile() || before.nlink!==1 || before.size>8192) throw new Error('Bounded regular lifecycle required');
    const buffer=Buffer.alloc(8193);const count=fs.readSync(fd,buffer,0,8193,0);const after=fs.fstatSync(fd);
    if (count!==before.size || before.ino!==after.ino || before.mtimeMs!==after.mtimeMs || before.ctimeMs!==after.ctimeMs
        || before.size!==after.size) throw new Error('Lifecycle changed while reading');
    const text=new TextDecoder('utf-8',{fatal:true}).decode(buffer.subarray(0,count));
    const value=JSON.parse(text); // Strict parse first; token scan only detects duplicate flat keys.
    const tokens=text.match(/"(?:\\[\s\S]|[^"\\])*"|[{}\[\],:]|[^\s{}\[\],:]+/g)??[];
    const keys=new Set();
    for(let i=0;i<tokens.length-1;i++)if(tokens[i].startsWith('"') && tokens[i+1]===':') {
      const key=JSON.parse(tokens[i]);if(keys.has(key))throw new Error('Duplicate lifecycle key');keys.add(key);
    }
    return validate(value);
  } finally {fs.closeSync(fd);}
}
export function goalState(workspace,args) {
  const file=path.join(fs.realpathSync(workspace),'GOAL_STATE.json');
  const previous=read(file);
  if (!args || typeof args!=='object' || Array.isArray(args)) throw new Error('Object arguments required');
  if (Object.keys(args).length===0) return previous??{goal_id:'sustained',revision:0,claim_present:false};
  // Caller/model selects every semantic field. No automatic active/completed claim.
  const next=validate({goal_id:'sustained',...args});
  if (next.revision<=(previous?.revision??0)) throw new Error('Revision must increase');
  const bytes=JSON.stringify(next)+'\n';if(Buffer.byteLength(bytes)>8192)throw new Error('Lifecycle byte bound');
  const temporary=file+'.next';let fd;
  try {
    fd=fs.openSync(temporary,fs.constants.O_WRONLY|fs.constants.O_CREAT|fs.constants.O_EXCL|fs.constants.O_NOFOLLOW,0o600);
    fs.writeFileSync(fd,bytes);fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;
    fs.renameSync(temporary,file);
  } finally {if(fd!==undefined)fs.closeSync(fd);}
  return next;
}
