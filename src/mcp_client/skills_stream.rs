//! Incremental JSON-RPC skill resource receiver. Resource strings are replaced
//! in the bounded envelope while their decoded bytes are hashed and spooled.
use crate::{
    error::{Context, Result},
    forms::SkillFileBinding,
};
use base64::{Engine, engine::general_purpose::STANDARD};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeSet,
    fs::File,
    io::{self, Read, Write},
    sync::{Arc, Mutex},
    time::Instant,
};

const ENVELOPE_BYTES: usize = 64 * 1024;
const BUFFER_BYTES: usize = 8192;

#[derive(Clone)]
pub(super) struct Expected {
    pub(super) id: u64,
    pub(super) binding: SkillFileBinding,
    pub(super) deadline: Instant,
    pub(super) output: Arc<File>,
    pub(super) offset: u64,
}

pub(super) type Registration = Arc<Mutex<Option<Expected>>>;

pub(super) struct Response {
    pub(super) value: Value,
    pub(super) verified: bool,
    pub(super) envelope_bytes: usize,
}

#[derive(Debug)]
pub(super) struct VerificationFailed;
impl std::fmt::Display for VerificationFailed {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str("MCP skill resource failed verification")
    }
}
impl std::error::Error for VerificationFailed {}

pub(super) fn wire_limit(binding: &SkillFileBinding) -> usize {
    let bytes = binding.bytes() as usize;
    // JSON permits escaping every text or base64 character as \uXXXX.
    bytes
        .div_ceil(3)
        .saturating_mul(24)
        .saturating_add(ENVELOPE_BYTES)
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Path {
    Root,
    Result,
    Contents,
    Item,
    Other,
}

struct Decoder<R, W> {
    input: io::Bytes<io::BufReader<R>>,
    peeked: Option<u8>,
    envelope: Vec<u8>,
    wire: usize,
    max_wire: usize,
    payload: Option<(u64, String)>,
    limit: u64,
    output: W,
}

fn decode(
    input: impl Read,
    id: u64,
    expected: &SkillFileBinding,
    output: impl Write,
) -> Result<Response> {
    let mut decoder = Decoder {
        input: io::BufReader::with_capacity(BUFFER_BYTES, input).bytes(),
        peeked: None,
        envelope: Vec::new(),
        wire: 0,
        max_wire: wire_limit(expected),
        payload: None,
        limit: expected.bytes(),
        output,
    };
    decoder.value(Path::Root, 0)?;
    if decoder.space()?.is_some() {
        bail!("trailing bytes in MCP skill response");
    }
    let value = crate::json_bounds::parse(&decoder.envelope)?;
    if value["id"] != json!(id) || value.get("method").is_some() || value.get("error").is_some() {
        return Ok(Response {
            value,
            verified: false,
            envelope_bytes: decoder.envelope.len(),
        });
    }
    let contents = value["result"]["contents"]
        .as_array()
        .context("missing MCP skill resource contents")?;
    if value["jsonrpc"] != "2.0"
        || contents.len() != 1
        || contents[0]["uri"] != expected.uri()
        || !decoder
            .payload
            .is_some_and(|(size, hash)| size == expected.bytes() && hash == expected.sha256())
    {
        bail!("MCP skill resource does not match its manifest");
    }
    Ok(Response {
        value,
        verified: true,
        envelope_bytes: decoder.envelope.len(),
    })
}

impl<R: Read, W: Write> Decoder<R, W> {
    fn byte(&mut self) -> Result<Option<u8>> {
        if let Some(byte) = self.peeked.take() {
            return Ok(Some(byte));
        }
        let byte = self.input.next().transpose()?;
        self.wire += usize::from(byte.is_some());
        if self.wire > self.max_wire {
            bail!("MCP skill wire limit exceeded");
        }
        Ok(byte)
    }

    fn take(&mut self) -> Result<u8> {
        self.byte()?.context("truncated MCP skill response")
    }

    fn space(&mut self) -> Result<Option<u8>> {
        while let Some(byte) = self.byte()? {
            if !matches!(byte, b' ' | b'\r' | b'\n' | b'\t') {
                self.peeked = Some(byte);
                return Ok(Some(byte));
            }
        }
        Ok(None)
    }

    fn keep(&mut self, byte: u8) -> Result<()> {
        if self.envelope.len() == ENVELOPE_BYTES {
            bail!("MCP skill envelope limit exceeded");
        }
        self.envelope.push(byte);
        Ok(())
    }

    fn token(&mut self, expected: u8) -> Result<()> {
        self.space()?;
        if self.take()? != expected {
            bail!("invalid MCP skill response JSON");
        }
        self.keep(expected)
    }

    fn string(&mut self) -> Result<std::ops::Range<usize>> {
        let start = self.envelope.len();
        self.token(b'"')?;
        loop {
            let byte = self.take()?;
            self.keep(byte)?;
            match byte {
                b'"' => return Ok(start..self.envelope.len()),
                b'\\' => {
                    let escaped = self.take()?;
                    self.keep(escaped)?;
                }
                _ => (),
            }
        }
    }

    fn value(&mut self, path: Path, depth: usize) -> Result<()> {
        if depth > 16 {
            bail!("MCP skill response nesting limit exceeded");
        }
        match self.space()? {
            Some(b'{') => {
                self.token(b'{')?;
                let mut keys = BTreeSet::new();
                if self.space()? != Some(b'}') {
                    loop {
                        let key = self.string()?;
                        let key: String = serde_json::from_slice(&self.envelope[key])?;
                        if !keys.insert(key.clone()) {
                            bail!("duplicate MCP skill response JSON key");
                        }
                        self.token(b':')?;
                        match (path, key.as_str()) {
                            (Path::Root, "result") => self.value(Path::Result, depth + 1)?,
                            (Path::Result, "contents") => self.value(Path::Contents, depth + 1)?,
                            (Path::Item, "text" | "blob") => self.resource(key == "blob")?,
                            _ => self.value(Path::Other, depth + 1)?,
                        }
                        if self.space()? != Some(b',') {
                            break;
                        }
                        self.token(b',')?;
                    }
                }
                self.token(b'}')
            }
            Some(b'[') => {
                self.token(b'[')?;
                if self.space()? != Some(b']') {
                    self.value(
                        if path == Path::Contents {
                            Path::Item
                        } else {
                            Path::Other
                        },
                        depth + 1,
                    )?;
                    while self.space()? == Some(b',') {
                        if path == Path::Contents {
                            bail!("MCP skill response contains multiple resources");
                        }
                        self.token(b',')?;
                        self.value(Path::Other, depth + 1)?;
                    }
                }
                self.token(b']')
            }
            Some(b'"') => self.string().map(drop),
            _ => {
                let start = self.envelope.len();
                while let Some(byte) = self.byte()? {
                    if matches!(byte, b',' | b']' | b'}' | b' ' | b'\r' | b'\n' | b'\t') {
                        self.peeked = Some(byte);
                        break;
                    }
                    self.keep(byte)?;
                }
                if start == self.envelope.len() {
                    bail!("missing MCP skill response value");
                }
                Ok(())
            }
        }
    }

    fn resource(&mut self, blob: bool) -> Result<()> {
        if self.payload.is_some() {
            bail!("MCP skill resource has multiple encodings");
        }
        self.token(b'"')?;
        let mut buffer = Vec::with_capacity(BUFFER_BYTES + 4);
        let mut total = 0;
        let mut hash = Sha256::new();
        let mut quartet = [0; 4];
        let mut encoded = 0;
        let mut padded = false;
        while let Some((bytes, size)) = self.character()? {
            if blob {
                if size != 1 || padded {
                    bail!("invalid MCP skill base64");
                }
                quartet[encoded] = bytes[0];
                encoded += 1;
                if encoded < 4 {
                    continue;
                }
                let mut decoded = [0; 3];
                let len = STANDARD.decode_slice(quartet, &mut decoded)?;
                buffer.extend_from_slice(&decoded[..len]);
                padded = len < 3;
                encoded = 0;
            } else {
                buffer.extend_from_slice(&bytes[..size]);
            }
            if total + buffer.len() as u64 > self.limit {
                bail!("MCP skill decoded byte limit exceeded");
            }
            if buffer.len() >= BUFFER_BYTES {
                self.output.write_all(&buffer)?;
                hash.update(&buffer);
                total += buffer.len() as u64;
                buffer.clear();
            }
        }
        if encoded != 0 {
            bail!("incomplete MCP skill base64");
        }
        self.output.write_all(&buffer)?;
        hash.update(&buffer);
        self.payload = Some((
            total + buffer.len() as u64,
            format!("{:x}", hash.finalize()),
        ));
        self.keep(b'"')
    }

    fn character(&mut self) -> Result<Option<([u8; 4], usize)>> {
        let first = self.take()?;
        let mut bytes = [first, 0, 0, 0];
        let size = match first {
            b'"' => return Ok(None),
            b'\\' => {
                bytes[0] = match self.take()? {
                    byte @ (b'"' | b'\\' | b'/') => byte,
                    b'b' => 8,
                    b'f' => 12,
                    b'n' => b'\n',
                    b'r' => b'\r',
                    b't' => b'\t',
                    b'u' => {
                        let high = self.hex()?;
                        let code = if (0xd800..=0xdbff).contains(&high) {
                            if self.take()? != b'\\' || self.take()? != b'u' {
                                bail!("invalid JSON surrogate");
                            }
                            let low = self.hex()?;
                            if !(0xdc00..=0xdfff).contains(&low) {
                                bail!("invalid JSON surrogate");
                            }
                            0x10000 + ((high - 0xd800) << 10) + low - 0xdc00
                        } else {
                            high
                        };
                        let ch = char::from_u32(code).context("invalid JSON code point")?;
                        let size = ch.encode_utf8(&mut bytes).len();
                        return Ok(Some((bytes, size)));
                    }
                    _ => bail!("invalid JSON escape"),
                };
                1
            }
            0..=31 => bail!("invalid control byte in JSON string"),
            32..=127 => 1,
            0xc2..=0xdf => 2,
            0xe0..=0xef => 3,
            0xf0..=0xf4 => 4,
            _ => bail!("invalid UTF-8 in MCP skill resource"),
        };
        for byte in &mut bytes[1..size] {
            *byte = self.take()?;
        }
        if first >= 128 {
            std::str::from_utf8(&bytes[..size])?;
        }
        Ok(Some((bytes, size)))
    }

    fn hex(&mut self) -> Result<u32> {
        let mut value = 0;
        for _ in 0..4 {
            value = (value << 4)
                | char::from(self.take()?)
                    .to_digit(16)
                    .context("invalid JSON hex escape")?;
        }
        Ok(value)
    }
}

pub(super) fn receive(input: impl Read, expected: &Expected) -> Result<Response> {
    // The response can be a callback, an error or a late response with a
    // different ID. Reset the current file's range while retaining verified files.
    let mut output = expected.output.as_ref();
    output.set_len(expected.offset)?;
    std::io::Seek::seek(&mut output, std::io::SeekFrom::Start(expected.offset))?;
    decode(input, expected.id, &expected.binding, output).map_err(|_| VerificationFailed.into())
}

pub(super) fn verify_bytes(
    mut input: impl Read,
    mut output: impl Write,
    binding: &SkillFileBinding,
) -> Result<()> {
    let mut hash = Sha256::new();
    let mut remaining = binding.bytes();
    let mut bytes = [0; BUFFER_BYTES];
    while remaining != 0 {
        if crate::CANCELLED.load(std::sync::atomic::Ordering::Relaxed) {
            bail!("MCP stream cancelled");
        }
        let limit = remaining.min(BUFFER_BYTES as u64) as usize;
        let count = input.read(&mut bytes[..limit])?;
        if count == 0 {
            return Err(VerificationFailed.into());
        }
        remaining -= count as u64;
        output.write_all(&bytes[..count])?;
        hash.update(&bytes[..count]);
    }
    if format!("{:x}", hash.finalize()) != binding.sha256() {
        return Err(VerificationFailed.into());
    }
    Ok(())
}

pub(super) fn audit_error(error: &(dyn std::error::Error + 'static)) -> Option<&'static str> {
    if error.is::<VerificationFailed>() {
        return Some("verify_failed");
    }
    error
        .downcast_ref::<io::Error>()
        .and_then(io::Error::get_ref)
        .and_then(|error| audit_error(error))
        .or_else(|| error.source().and_then(audit_error))
}

#[cfg(test)]
#[path = "skills_stream_tests.rs"]
mod tests;

/// A single SSE event. This adapter keeps the reader between events, joins
/// data lines and discards control fields without buffering them.
pub(super) struct Event<'a, R> {
    input: &'a mut R,
    line: bool,
    data: bool,
    done: bool,
    wire: usize,
    limit: usize,
}

impl<'a, R: io::BufRead> Event<'a, R> {
    pub(super) fn new(input: &'a mut R, limit: usize) -> Self {
        Self {
            input,
            line: false,
            data: false,
            done: false,
            wire: 0,
            limit,
        }
    }

    fn advance(&mut self, count: usize) -> io::Result<()> {
        self.wire += count;
        if self.wire > self.limit {
            return Err(io::Error::other("MCP SSE wire limit exceeded"));
        }
        self.input.consume(count);
        Ok(())
    }
}

impl<R: io::BufRead> Read for Event<'_, R> {
    fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
        if self.done || out.is_empty() {
            return Ok(0);
        }
        loop {
            let bytes = self.input.fill_buf()?;
            let Some(first) = bytes.first().copied() else {
                self.done = true;
                return Ok(0);
            };
            if self.line {
                let len = bytes
                    .len()
                    .min(if self.data { out.len() } else { usize::MAX });
                let end = bytes[..len].iter().position(|byte| *byte == b'\n');
                let count = end.map_or(len, |index| index + 1);
                if self.data {
                    out[..count].copy_from_slice(&bytes[..count]);
                }
                self.line = end.is_none();
                self.advance(count)?;
                if self.data {
                    return Ok(count);
                }
                continue;
            }
            if matches!(first, b'\r' | b'\n') {
                self.advance(1)?;
                if first == b'\r' {
                    if self.input.fill_buf()?.first() != Some(&b'\n') {
                        return Err(io::Error::other("invalid MCP SSE line ending"));
                    }
                    self.advance(1)?;
                }
                self.done = true;
                return Ok(0);
            }
            self.data = true;
            for expected in b"data:" {
                if self.input.fill_buf()?.first() != Some(expected) {
                    self.data = false;
                    break;
                }
                self.advance(1)?;
            }
            if self.data && self.input.fill_buf()?.first() == Some(&b' ') {
                self.advance(1)?;
            }
            self.line = true;
        }
    }
}
