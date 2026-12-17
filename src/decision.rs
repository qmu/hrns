//! Shared by the Full worker and the standalone controller. Neither trusts the other
//! to validate the image envelope on its behalf.
use crate::error::{Context, Result};
use base64::Engine;
use serde_json::Value;

pub(crate) fn image_extension(bytes: &[u8]) -> Option<&'static str> {
    if bytes.starts_with(&[0x89, b'P', b'N', b'G']) { Some("png") }
    else if bytes.starts_with(&[0xff, 0xd8, 0xff]) { Some("jpg") }
    else if bytes.starts_with(b"GIF8") { Some("gif") }
    else if bytes.len() >= 12 && &bytes[..4] == b"RIFF" && &bytes[8..12] == b"WEBP" { Some("webp") }
    else { None }
}

const IMAGE_BYTES: usize = 512 * 1024;

pub(crate) fn backend(model: &str) -> Option<&'static str> {
    match model {
        "clef-2" | "clef" | "clef-flash" => Some("cloudflare"),
        "jev" => Some("openrouter"),
        _ => None,
    }
}

// The desktop capture is a 1024 x 576 JPEG. Check the header even on broker
// frames from other callers, without allocating a decoded pixel buffer.
fn jev_dimensions(bytes: &[u8]) -> Option<(u32, u32)> {
    if bytes.starts_with(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR") {
        let width = u32::from_be_bytes(bytes.get(16..20)?.try_into().ok()?);
        let height = u32::from_be_bytes(bytes.get(20..24)?.try_into().ok()?);
        return Some((width, height));
    }
    let mut rest = bytes.strip_prefix(&[0xff, 0xd8])?;
    loop {
        rest = rest.strip_prefix(&[0xff])?;
        while rest.first() == Some(&0xff) { rest = &rest[1..]; }
        let (&marker, segment) = rest.split_first()?;
        if matches!(marker, 0 | 0xd8..=0xda) { return None; }
        let len = u16::from_be_bytes(segment.get(..2)?.try_into().ok()?) as usize;
        let data = segment.get(2..len)?;
        if matches!(marker, 0xc0..=0xc2) {
            let height = u16::from_be_bytes(data.get(1..3)?.try_into().ok()?);
            let width = u16::from_be_bytes(data.get(3..5)?.try_into().ok()?);
            return Some((width.into(), height.into()));
        }
        rest = &segment[len..];
    }
}

fn has_inline_image(value: &Value) -> bool {
    match value {
        Value::Object(obj) => value["type"] == "image_url" || obj.values().any(has_inline_image),
        Value::Array(items) => items.iter().any(has_inline_image),
        _ => false,
    }
}

/// Validate before decoding, then account for actual bytes including base64 padding.
/// Workers AI receives embedded data URIs in the same order as the input frames: it
/// refuses bare base64 with HTTP 422.
pub(crate) fn validate(request: &mut Value, brokered: bool) -> Result<usize> {
    let fields = request.as_object_mut().context("invalid decision request")?;
    if brokered && (fields.keys().any(|k| !matches!(k.as_str(), "model" | "state" | "questions" | "images"))
        || !fields.get("model").is_some_and(Value::is_string) || !fields.contains_key("state") || !fields.get("questions").is_some_and(Value::is_object)) {
        bail!("expected decision model, state, questions and optional images");
    }
    let jev = fields.get("model").is_some_and(|v| v == "jev");
    if jev {
        let state = fields.get("state").context("missing Jev state")?;
        // Only the controller may construct image parts from validated images.
        if !(state.is_string() || state.is_object() || state.is_array()) || has_inline_image(state) {
            bail!("invalid Jev state or embedded image");
        }
    }
    let images = fields.remove("images");
    let model = if brokered { fields.remove("model") } else { None };
    if serde_json::to_vec(&fields)?.len() > 64 * 1024 {
        bail!("decision request exceeds 64 KiB");
    }
    if let Some(model) = model { fields.insert("model".into(), model); }
    if let Some(images) = images {
        let Value::Array(mut images) = images else { bail!("decision images must be an array") };
        if images.len() > 4 { bail!("at most four decision images"); }
        let mut remaining = IMAGE_BYTES;
        for image in &mut images {
            let raw = image.as_str().context("expected base64 decision image")?;
            let (declared, data) = match raw.strip_prefix("data:") {
                Some(url) => {
                    let (mime, data) = url.split_once(";base64,").context("invalid decision data URL")?;
                    (Some(mime), data)
                }
                None => (None, raw),
            };
            if data.len() > remaining.div_ceil(3) * 4 { bail!("decision images exceed 512 KiB"); }
            let bytes = base64::engine::general_purpose::STANDARD.decode(data)
                .map_err(|_| crate::err!("invalid decision image base64"))?;
            remaining = remaining.checked_sub(bytes.len()).context("decision images exceed 512 KiB")?;
            let mime = match image_extension(&bytes) {
                Some("png") => "image/png",
                Some("jpg") => "image/jpeg",
                Some("webp") => "image/webp",
                _ => bail!("expected PNG, JPEG or WebP decision image"),
            };
            if declared.is_some_and(|d| d != mime) { bail!("decision image type mismatch"); }
            if jev {
                let (w, h) = jev_dimensions(&bytes).context("Jev requires PNG or JPEG dimensions")?;
                if !(256..=1568).contains(&w) || !(256..=1568).contains(&h)
                    || !(78_400..=2_458_624).contains(&(w * h)) {
                    bail!("image outside Jev dimension limits");
                }
            }
            if brokered && declared.is_none() { *image = Value::String(format!("data:{mime};base64,{data}")); }
        }
        fields.insert("images".into(), Value::Array(images));
    }
    Ok(serde_json::to_vec(request)?.len())
}
