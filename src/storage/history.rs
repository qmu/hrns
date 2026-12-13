//! Immutable, session-scoped source segments for opt-in recoverable compaction.
//! Pages are captured during the digest pass: a later read cannot race verification.
use super::*;
use sha2::{Digest, Sha256};
use std::sync::atomic::{AtomicBool, Ordering};

const SEGMENT_LIMIT: usize = 4 * 1024 * 1024;
const WORKSPACE_LIMIT: u64 = 64 * 1024 * 1024;
const SEGMENT_COUNT: usize = 128;
const PAGE_LIMIT: usize = 64 * 1024;

fn check(cancelled: &AtomicBool) -> Result<()> {
    if cancelled.load(Ordering::Relaxed) { bail!("cancelled"); }
    Ok(())
}

fn name(session: &str, id: &str) -> Result<String> {
    if !valid_name(session) || id.len() != 64
        || !id.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) {
        bail!("invalid history session or digest");
    }
    let scope = format!("{:x}", Sha256::digest(session.as_bytes()));
    Ok(format!("recall-{scope}-{id}.txt"))
}

impl Storage {
    pub fn save_history(&self, session: &str, text: &str, cancelled: &AtomicBool) -> Result<Value> {
        check(cancelled)?;
        if text.len() > SEGMENT_LIMIT { bail!("history segment exceeds 4 MiB"); }
        let dir = self.dir.as_ref().context("history unavailable in ephemeral storage")?;
        let id = format!("{:x}", Sha256::digest(text.as_bytes()));
        let filename = name(session, &id)?;
        match dir.private_file(&filename, libc::O_RDONLY) {
            Ok(_) => {
                // Never replace a damaged existing source with apparently good new bytes.
                self.read_history(session, &id, 0, 4, cancelled)?;
                return Ok(json_receipt(&id, text.len()));
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
            Err(e) => return Err(e.into()),
        }
        let mut count = 1;
        let mut bytes = text.len() as u64;
        for entry in dir.names(4096)? {
            check(cancelled)?;
            let leaf = entry.to_string_lossy();
            if leaf.starts_with("recall-") && leaf.ends_with(".txt") {
                count += 1;
                bytes = bytes.checked_add(dir.private_file(&leaf, libc::O_RDONLY)?.metadata()?.len())
                    .context("history quota overflow")?;
            }
        }
        if count > SEGMENT_COUNT || bytes > WORKSPACE_LIMIT {
            bail!("history reached workspace quota (128 segments / 64 MiB); original context retained");
        }
        check(cancelled)?;
        dir.write_private(&filename, text.as_bytes())?;
        Ok(json_receipt(&id, text.len()))
    }

    pub fn read_history(&self, session: &str, id: &str, offset: u64, limit: usize,
                        cancelled: &AtomicBool) -> Result<Value> {
        let dir = self.dir.as_ref().context("history unavailable in ephemeral storage")?;
        read_page(dir,session,id,offset,limit,None,cancelled)
    }
    /// Literal, case-sensitive search in one parent-retained source. No index or
    /// new stored copy; results are released only after the full digest pass.
    pub fn search_history(&self, session: &str, id: &str, offset: u64, limit: usize,
                          query: &str, cancelled: &AtomicBool) -> Result<Value> {
        if query.is_empty() || query.len()>256 { bail!("history query must be 1–256 UTF-8 bytes"); }
        let dir = self.dir.as_ref().context("history unavailable in ephemeral storage")?;
        read_page(dir,session,id,offset,limit,Some(query.as_bytes()),cancelled)
    }
}

fn read_page(dir: &crate::confined::Confined, session: &str, id: &str, offset: u64, limit: usize,
             query: Option<&[u8]>, cancelled: &AtomicBool) -> Result<Value> {
        check(cancelled)?;
        if !(4..=PAGE_LIMIT).contains(&limit) { bail!("invalid history page allocation"); }
        let filename = name(session, id)?;
        let mut file = dir.private_file(&filename, libc::O_RDONLY)?;
        let bytes = file.metadata()?.len();
        if bytes > SEGMENT_LIMIT as u64 || offset > bytes { bail!("history size or offset exceeds bound"); }
        let mut digest = Sha256::new();
        let mut buffer = [0u8; 16 * 1024];
        let mut page = Vec::with_capacity(limit);
        let mut position = 0u64;
        let mut start = if query.is_none() { Some(offset) } else { None };
        // No search allocation on ordinary reads; at most 256 entries otherwise.
        let mut matcher = query.map(crate::confined::LiteralMatcher::new).transpose()?;
        loop {
            check(cancelled)?;
            let read = file.read(&mut buffer)?;
            if read == 0 { break; }
            let end = position + read as u64;
            if end > SEGMENT_LIMIT as u64 { bail!("history segment exceeds 4 MiB"); }
            digest.update(&buffer[..read]);
            if let Some(q)=query {
                for (i,&byte) in buffer[..read].iter().enumerate() {
                    let at=position+i as u64;
                    if at<offset { continue; }
                    if at==offset && byte&0xc0==0x80 { bail!("history offset is not a UTF-8 boundary"); }
                    if start.is_some() {
                        if page.len()<limit { page.push(byte); }
                    } else {
                        if matcher.as_mut().context("missing literal matcher")?.push(byte) {
                            start=Some(at+1-q.len() as u64);
                            page.extend_from_slice(&q[..q.len().min(limit)]);
                        }
                    }
                }
            } else {
                let first = offset.max(position);
                let last = (offset + limit as u64).min(end);
                if first < last { page.extend_from_slice(&buffer[(first-position) as usize..(last-position) as usize]); }
            }
            position = end;
        }
        if position != bytes || format!("{:x}", digest.finalize()) != id {
            bail!("history source digest mismatch; no page returned");
        }
        // An arbitrary offset into a code point is rejected, never silently skipped.
        let length = match std::str::from_utf8(&page) {
            Ok(_) => page.len(),
            Err(error) if error.error_len().is_none() && error.valid_up_to() > 0 => error.valid_up_to(),
            Err(_) => bail!("history offset is not a UTF-8 boundary or source is invalid"),
        };
        page.truncate(length);
        let content = String::from_utf8(page).context("invalid history text")?;
        let offset = start.unwrap_or(bytes);
        let next = offset + content.len() as u64;
        let mut result=serde_json::json!({"id":id,"byte_offset":offset,"next_byte_offset":next,
            "stored_bytes":bytes,"eof":next==bytes,"sha256_verified":true,"content":content});
        if query.is_some() { result["match_found"]=serde_json::json!(start.is_some()); }
        Ok(result)
}

fn json_receipt(id: &str, bytes: usize) -> Value {
    serde_json::json!({"id":id,"stored_bytes":bytes,"sha256_verified":true})
}

mod nodes;

#[cfg(test)]
mod tests;
