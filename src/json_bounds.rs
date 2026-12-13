//! Allocation-free structural budget before JSON tree deserialization.
use crate::error::{Context,Result};
pub(crate) const MAX_NODES:usize=65536;
pub(crate) const MAX_DEPTH:usize=64;

/// This is a resource preflight, not a second JSON grammar implementation.
/// The existing parser still validates syntax, numbers, UTF-8 and key policy.
pub(crate) fn preflight(bytes:&[u8],limit:usize)->Result<()> {
    if bytes.len()>limit {bail!("JSON decode byte bound exceeded");}
    let mut stack=[0u8;MAX_DEPTH+1];let mut depth=0usize;
    let mut nodes=MAX_NODES;let mut index=0usize;
    while index<bytes.len() {
        match bytes[index] {
            b' '|b'\t'|b'\r'|b'\n'|b':'|b','=>index+=1,
            b'}'|b']'=>{
                let opening=if bytes[index]==b'}' {b'{'} else {b'['};
                if depth==0 || stack[depth-1]!=opening {bail!("invalid JSON container boundary");}
                depth-=1;index+=1;
            },
            byte=>{
                if depth>MAX_DEPTH {bail!("JSON decode depth bound exceeded");}
                // Each array item consumes an entry and a value; object keys
                // themselves account for the entry, matching the Lua snapshot.
                let count=if depth>0 && stack[depth-1]==b'[' {2}else{1};
                nodes=nodes.checked_sub(count).context("JSON decode node bound exceeded")?;
                match byte {
                    b'{'|b'['=>{stack[depth]=byte;depth+=1;index+=1;},
                    b'"'=>{
                        index+=1;let mut closed=false;
                        while index<bytes.len() {
                            match bytes[index] {
                                b'"'=>{index+=1;closed=true;break;},
                                b'\\'=>{
                                    if index+1>=bytes.len() {bail!("invalid JSON string boundary");}
                                    index+=2;
                                },
                                _=>index+=1,
                            }
                        }
                        if !closed {bail!("invalid JSON string boundary");}
                    },
                    _=>{
                        while index<bytes.len() && !matches!(bytes[index],b' '|b'\t'|b'\r'|b'\n'|b':'|b','|b'{'|b'}'|b'['|b']'|b'"') {index+=1;}
                    },
                }
            },
        }
    }
    if depth!=0 {bail!("invalid JSON container boundary");}
    Ok(())
}

/// Generic native JSON trees use the shared work/depth budget as well.
/// Callers retain their tighter protocol/file byte limits before this entry.
#[allow(dead_code)] // OAuth-only control binary uses its strict visitor instead.
pub(crate) fn parse(bytes:&[u8])->Result<serde_json::Value> {
    preflight(bytes,8*1024*1024)?;
    Ok(serde_json::from_slice(bytes)?)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn preflight_preserves_valid_json_escapes_scalars_and_exact_edges() {
        for value in [serde_json::json!({"[{\\\"":"} ] [ 日本\n\u{0000}","a":[{},[],true,false,null,-1,1.5,1e100]}),serde_json::json!([]),serde_json::json!("\\\\\"[]{}"),serde_json::json!(null)] {
            let source=serde_json::to_vec(&value).unwrap();
            preflight(&source,source.len()).unwrap();
            assert!(preflight(&source,source.len()-1).is_err());
        }
        let exact=format!("{}null{}","[".repeat(MAX_DEPTH),"]".repeat(MAX_DEPTH));
        preflight(exact.as_bytes(),4096).unwrap();
        let over=format!("[{exact}]");assert!(preflight(over.as_bytes(),4096).unwrap_err().to_string().contains("depth bound"));
        let exact=format!("[{}]",vec!["false";32767].join(","));preflight(exact.as_bytes(),1024*1024).unwrap();
        let over=format!("[{}]",vec!["false";32768].join(","));assert!(preflight(over.as_bytes(),1024*1024).unwrap_err().to_string().contains("node bound"));
    }
}
