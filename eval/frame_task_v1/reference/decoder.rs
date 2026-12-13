pub struct Decoder { pending: Vec<u8> }
impl Decoder {
    pub fn new() -> Self { Self { pending: Vec::new() } }
    pub fn push(&mut self, bytes: &[u8]) -> Result<Vec<String>, ()> {
        self.pending.extend_from_slice(bytes);
        let mut output = Vec::new();
        while self.pending.len() >= 2 {
            let size = u16::from_be_bytes([self.pending[0], self.pending[1]]) as usize;
            if size > 64 { return Err(()); }
            if self.pending.len() < size + 2 { break; }
            let payload = &self.pending[2..size + 2];
            std::str::from_utf8(payload).map_err(|_| ())?;
            output.push(payload.iter().map(|byte| format!("{byte:02x}")).collect::<String>());
            self.pending.drain(..size + 2);
        }
        Ok(output)
    }
    pub fn finish(&self) -> Result<(), ()> {
        if self.pending.is_empty() { Ok(()) } else { Err(()) }
    }
}
