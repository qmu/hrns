const ALPHABET: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

fn encode(bytes: &[u8]) -> String {
    let mut out = String::new();
    for chunk in bytes.chunks(3) {
        let a = chunk[0];
        let b = chunk.get(1).copied().unwrap_or(0);
        let c = chunk.get(2).copied().unwrap_or(0);
        let indices = [
            a >> 2,
            ((a & 3) << 4) | (b >> 4),
            ((b & 15) << 2) | (c >> 6),
            c & 63,
        ];
        for (i, index) in indices.into_iter().enumerate() {
            out.push(if i <= chunk.len() {
                ALPHABET[index as usize] as char
            } else {
                '='
            });
        }
    }
    out
}

fn decode(text: &str) -> Option<String> {
    let mut bytes = Vec::new();
    let mut bits = 0;
    let mut buffer = 0u8;
    for b in text.bytes().take_while(|&b| b != b'=') {
        let value = ALPHABET.iter().position(|&c| c == b)? as u8;
        if bits >= 2 {
            bytes.push((buffer << (8 - bits)) | (value >> (bits - 2)));
            bits -= 2;
        } else {
            bits += 6;
        }
        buffer = value;
    }
    (encode(&bytes) == text).then_some(())?;
    String::from_utf8(bytes).ok()
}

pub(super) fn run(input: &str) -> String {
    match input.split_once(' ') {
        Some(("enc", text)) => encode(text.as_bytes()),
        Some(("dec", text)) => decode(text).unwrap_or_else(|| "ERR".into()),
        _ => "ERR".into(),
    }
}
