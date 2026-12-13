//! Parent-selected external Lua code receipts. No capability is granted by a receipt.
use crate::{confined::Confined,error::{Context,Result}};
use serde_json::Value;
use std::{path::{Path,PathBuf},sync::atomic::AtomicBool};

pub(crate) fn load(paths:&[PathBuf],bindings:&Value,cancelled:&AtomicBool)->Result<Option<Vec<String>>> {
    if bindings.is_null() {return Ok(None);}
    let rows=bindings.as_array().filter(|v|v.len()<=256).context("plugin_bindings must be a bounded ordered array")?;
    if rows.len()!=paths.len() {bail!("plugin selection differs from parent bindings");}
    let mut selected=std::collections::BTreeSet::new();let mut sources=Vec::new();
    for (path,row) in paths.iter().zip(rows) {
        if row.as_object().is_none_or(|v|v.len()!=3 || ["path","bytes","sha256"].iter().any(|key|!v.contains_key(*key))) {
            bail!("invalid plugin binding fields");
        }
        let declared=Path::new(row["path"].as_str().context("plugin binding path missing")?);
        if !declared.is_absolute() || declared.as_os_str().len()>4096 || declared.canonicalize()?!=declared
            || path.canonicalize()?!=declared || !selected.insert(declared.to_path_buf()) {bail!("plugin order/path differs from parent binding");}
        let count=row["bytes"].as_u64().filter(|v|*v<=256*1024).context("plugin binding exceeds byte limit")?;
        let digest=row["sha256"].as_str().filter(|s|s.len()==64 && s.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
            .context("invalid plugin digest")?;
        let hash:Vec<u8>=(0..64).step_by(2).map(|i|u8::from_str_radix(&digest[i..i+2],16).unwrap()).collect();
        let hash:[u8;32]=hash.try_into().unwrap();
        let parent=Confined::open(declared.parent().context("plugin parent missing")?)?;
        let name=declared.file_name().and_then(|v|v.to_str()).context("plugin name is not UTF-8")?;
        let bytes=parent.with_verified_reader(name,256*1024,(count,&hash),cancelled,|reader| {
            let mut bytes=Vec::new();reader.read_to_end(&mut bytes)?;Ok(bytes)
        })?;
        sources.push(String::from_utf8(bytes)?);
    }
    Ok(Some(sources))
}
