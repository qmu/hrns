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
        _ => None,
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
            if brokered && declared.is_none() { *image = Value::String(format!("data:{mime};base64,{data}")); }
        }
        fields.insert("images".into(), Value::Array(images));
    }
    Ok(serde_json::to_vec(request)?.len())
}
