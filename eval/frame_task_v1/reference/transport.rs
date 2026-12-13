use super::decoder::Decoder;

pub fn decode_chunks(input: &str) -> String {
    let mut decoder = Decoder::new();
    let mut output = Vec::new();
    for chunk in input.split('|') {
        if chunk.len() % 2 != 0 || !chunk.bytes().all(|b| b.is_ascii_hexdigit()) { return "ERR".into(); }
        let mut bytes = Vec::new();
        for pair in chunk.as_bytes().chunks(2) {
            let Ok(text) = std::str::from_utf8(pair) else { return "ERR".into(); };
            let Ok(byte) = u8::from_str_radix(text, 16) else { return "ERR".into(); };
            bytes.push(byte);
        }
        match decoder.push(&bytes) {
            Ok(frames) => output.extend(frames),
            Err(()) => return "ERR".into(),
        }
    }
    if decoder.finish().is_err() { return "ERR".into(); }
    output.join(";")
}
