//! Opt-in durable snapshots. Payload and seal are synced separately. The
//! writer touches only the slot that does not hold the latest committed seal.
use super::STATE_LIMIT;
use crate::error::{Context, Result};
use sha2::{Digest, Sha256};
use std::{fs::File, io::ErrorKind, os::unix::fs::FileExt};

pub(super) const MAGIC: &[u8; 8] = b"HRNSCP02";
const SEAL_BYTES: u64 = 16;
const META_BYTES: usize = 36;
const HEADER_BYTES: u64 = 12;
pub(super) const FILE_LIMIT: u64 = HEADER_BYTES + 2 * (SEAL_BYTES + META_BYTES as u64 + STATE_LIMIT as u64);
const MIN_CAPACITY: usize = 16 * 1024;

fn offset(slot: usize, capacity: usize) -> u64 {
    HEADER_BYTES + slot as u64 * (SEAL_BYTES + META_BYTES as u64 + capacity as u64)
}

fn capacity_for(bytes: usize) -> usize {
    bytes.max(MIN_CAPACITY).next_power_of_two()
}

fn header(capacity: usize) -> [u8; HEADER_BYTES as usize] {
    let mut bytes = [0; HEADER_BYTES as usize];
    bytes[..8].copy_from_slice(MAGIC);
    bytes[8..].copy_from_slice(&(capacity as u32).to_le_bytes());
    bytes
}

pub(super) fn capacity(file: &File) -> Result<usize> {
    let mut bytes = [0; 4];
    file.read_exact_at(&mut bytes, 8)?;
    let capacity = u32::from_le_bytes(bytes) as usize;
    if !(MIN_CAPACITY..=STATE_LIMIT).contains(&capacity) || !capacity.is_power_of_two() {
        bail!("invalid checkpoint capacity");
    }
    Ok(capacity)
}

pub(super) fn recognized(file: &File) -> Result<bool> {
    let mut prefix = [0; MAGIC.len()];
    match file.read_exact_at(&mut prefix, 0) {
        Ok(()) => Ok(&prefix == MAGIC),
        Err(error) if error.kind() == ErrorKind::UnexpectedEof => Ok(false),
        Err(error) => Err(error.into()),
    }
}

fn seal(file: &File, slot: usize, capacity: usize) -> Result<Option<u64>> {
    let mut bytes = [0; SEAL_BYTES as usize];
    match file.read_exact_at(&mut bytes, offset(slot, capacity)) {
        Ok(()) => {}
        Err(error) if error.kind() == ErrorKind::UnexpectedEof => return Ok(None),
        Err(error) => return Err(error.into()),
    }
    let generation = u64::from_le_bytes(bytes[..8].try_into().unwrap());
    let complement = u64::from_le_bytes(bytes[8..].try_into().unwrap());
    Ok((generation != 0 && generation == !complement).then_some(generation))
}

fn latest(file: &File, capacity: usize) -> Result<Option<(u64, usize)>> {
    let first=seal(file,0,capacity)?;let second=seal(file,1,capacity)?;
    if first.is_some() && first==second {bail!("ambiguous checkpoint generations");}
    Ok(first.map(|generation|(generation,0)).max(second.map(|generation|(generation,1))))
}

fn checksum(generation: u64, data: &[u8]) -> [u8; 32] {
    let mut hash = Sha256::new();
    hash.update(generation.to_le_bytes());
    hash.update(data);
    hash.finalize().into()
}

pub(super) fn initialize(file: &File, directory: &crate::confined::Confined, payload_bytes: usize) -> Result<()> {
    file.write_all_at(&header(capacity_for(payload_bytes)), 0)?;
    file.sync_all()?;
    directory.sync_directory()
}

fn next_generation(file: &File, capacity: usize) -> Result<(u64, usize)> {
    match latest(file, capacity)? {
        Some((generation, slot)) => Ok((generation.checked_add(1).context("checkpoint generation exhausted")?, 1 - slot)),
        None => Ok((1, 0)),
    }
}

fn metadata(generation: u64, data: &[u8]) -> [u8; META_BYTES] {
    let mut bytes = [0; META_BYTES];
    bytes[..4].copy_from_slice(&(data.len() as u32).to_le_bytes());
    bytes[4..].copy_from_slice(&checksum(generation, data));
    bytes
}

fn committed_seal(generation: u64) -> [u8; SEAL_BYTES as usize] {
    let mut bytes = [0; SEAL_BYTES as usize];
    bytes[..8].copy_from_slice(&generation.to_le_bytes());
    bytes[8..].copy_from_slice(&(!generation).to_le_bytes());
    bytes
}

pub(super) fn save(file: &File, data: &[u8], capacity: usize) -> Result<()> {
    let (generation, slot) = next_generation(file, capacity)?;
    let at = offset(slot, capacity);
    file.write_all_at(&metadata(generation, data), at + SEAL_BYTES)?;
    file.write_all_at(data, at + SEAL_BYTES + META_BYTES as u64)?;
    file.sync_all()?;
    file.write_all_at(&committed_seal(generation), at)?;
    file.sync_all()?;
    Ok(())
}

pub(super) fn grow(file: &File, data: &[u8], old_capacity: usize) -> Result<Vec<u8>> {
    let (generation, _) = next_generation(file, old_capacity)?;
    let mut replacement = Vec::with_capacity(HEADER_BYTES as usize + SEAL_BYTES as usize + META_BYTES + data.len());
    replacement.extend_from_slice(&header(capacity_for(data.len())));
    replacement.extend_from_slice(&committed_seal(generation));
    replacement.extend_from_slice(&metadata(generation, data));
    replacement.extend_from_slice(data);
    Ok(replacement)
}

fn read_payload(file: &File, slot: usize, generation: u64, capacity: usize,
    decode: &impl Fn(&[u8]) -> Result<serde_json::Value>) -> Result<serde_json::Value> {
    let at = offset(slot, capacity) + SEAL_BYTES;
    let mut meta = [0; META_BYTES];
    file.read_exact_at(&mut meta, at)?;
    let len = u32::from_le_bytes(meta[..4].try_into().unwrap()) as usize;
    if len == 0 || len > capacity {
        bail!("invalid checkpoint payload length");
    }
    let mut data = vec![0; len];
    file.read_exact_at(&mut data, at + META_BYTES as u64)?;
    if meta[4..] != checksum(generation, &data) {
        bail!("checkpoint checksum mismatch");
    }
    decode(&data)
}

pub(super) fn load(file: &File) -> Result<Option<serde_json::Value>> {
    load_with(file, crate::json_bounds::parse)
}

pub(super) fn load_with(file: &File, decode: impl Fn(&[u8]) -> Result<serde_json::Value>) -> Result<Option<serde_json::Value>> {
    let capacity = capacity(file)?;
    for _ in 0..4 {
        let Some((generation, slot)) = latest(file, capacity)? else { return Ok(None) };
        let result = read_payload(file, slot, generation, capacity, &decode);
        if latest(file, capacity)? == Some((generation, slot)) {
            return result.map(Some);
        }
    }
    bail!("checkpoint changed during read");
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn torn_inactive_slot_keeps_the_previous_seal_and_committed_corruption_fails_closed() {
        let tree = super::super::tests::Tree::new();
        let directory = crate::confined::Confined::private_state(&tree.0).unwrap();
        let file = directory.private_file("state", libc::O_RDWR | libc::O_CREAT | libc::O_EXCL).unwrap();
        initialize(&file, &directory, 1024).unwrap();
        assert_eq!(load(&file).unwrap(), None);
        save(&file, b"{\"step\":1}", MIN_CAPACITY).unwrap();
        save(&file, b"{\"step\":2}", MIN_CAPACITY).unwrap();
        file.write_all_at(&committed_seal(2),offset(0,MIN_CAPACITY)).unwrap();
        assert!(load(&file).unwrap_err().to_string().contains("ambiguous checkpoint"));
        file.write_all_at(&committed_seal(1),offset(0,MIN_CAPACITY)).unwrap();
        file.write_all_at(b"torn", offset(0, MIN_CAPACITY) + SEAL_BYTES).unwrap();
        assert_eq!(load(&file).unwrap(), Some(json!({"step": 2})));
        file.write_all_at(&3u64.to_le_bytes(), offset(0, MIN_CAPACITY)).unwrap();
        assert_eq!(load(&file).unwrap(), Some(json!({"step": 2})));
        save(&file, b"{\"step\":3}", MIN_CAPACITY).unwrap();
        assert_eq!(load(&file).unwrap(), Some(json!({"step": 3})));
        file.write_all_at(b"invalid", offset(0, MIN_CAPACITY) + SEAL_BYTES + META_BYTES as u64).unwrap();
        assert!(load(&file).is_err());
    }
}
