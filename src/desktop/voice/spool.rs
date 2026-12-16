//! The steer file can survive a crash. Only the TUI and its current interactive
//! worker have the ephemeral key sent over the verified launch pipe. Unrouted
//! microphone text must never become a saved prompt or a second transcript.
use crate::error::{Context, Result};
use aws_lc_rs::aead::{AES_256_GCM, Aad, Nonce, RandomizedNonceKey};
use base64::{Engine, engine::general_purpose::STANDARD};
use std::sync::Mutex;

struct Channel {
    key: RandomizedNonceKey,
    accepted: Vec<String>,
}
static CHANNEL: Mutex<Option<Channel>> = Mutex::new(None);

pub(crate) fn start() -> Result<[u8; 32]> {
    let mut bytes = [0; 32];
    getrandom::getrandom(&mut bytes).context("voice channel unavailable")?;
    receive(&bytes)?;
    Ok(bytes)
}

pub(crate) fn receive(bytes: &[u8; 32]) -> Result<()> {
    let key = RandomizedNonceKey::new(&AES_256_GCM, bytes)
        .ok()
        .context("voice channel unavailable")?;
    *CHANNEL.lock().unwrap() = Some(Channel {
        key,
        accepted: vec![],
    });
    Ok(())
}

pub(crate) fn seal(session: &str, text: &str) -> Result<String> {
    let channel = CHANNEL.lock().unwrap();
    let channel = channel.as_ref().context("missing voice channel")?;
    let mut body = text.as_bytes().to_vec();
    let nonce = channel
        .key
        .seal_in_place_append_tag(Aad::from(session.as_bytes()), &mut body)
        .ok()
        .context("voice note unavailable")?;
    Ok(STANDARD.encode([nonce.as_ref(), body.as_slice()].concat()))
}

pub(crate) fn read(session: &str, encoded: &str, take: bool) -> Option<String> {
    let mut channel = CHANNEL.lock().ok()?;
    let channel = channel.as_mut()?;
    if take {
        let i = channel.accepted.iter().position(|s| s == encoded)?;
        channel.accepted.swap_remove(i);
    }
    let mut data = STANDARD.decode(encoded).ok()?;
    let (nonce, body) = data.split_at_mut_checked(12)?;
    let clear = channel
        .key
        .open_in_place(
            Nonce::try_assume_unique_for_key(nonce).ok()?,
            Aad::from(session.as_bytes()),
            body,
        )
        .ok()?;
    String::from_utf8(clear.to_vec())
        .ok()
        .filter(|s| s.len() <= 4096)
}

pub(crate) fn accept(encoded: String) -> Result<()> {
    let mut channel = CHANNEL.lock().unwrap();
    let list = &mut channel.as_mut().context("missing voice channel")?.accepted;
    if !list.contains(&encoded) {
        if list.len() >= crate::steer::MAX_NOTES {
            bail!("too many voice notes")
        }
        list.push(encoded);
    }
    Ok(())
}
