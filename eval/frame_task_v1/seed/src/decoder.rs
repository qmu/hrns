pub struct Decoder { pending: Vec<u8> }
impl Decoder {
    pub fn new() -> Self { Self { pending: Vec::new() } }
    pub fn push(&mut self, bytes: &[u8]) -> Result<Vec<String>, ()> {
        self.pending.extend_from_slice(bytes);
        let mut output = Vec::new();
        while self.pending.len() >= 2 {
            let size = u16::from_le_bytes([self.pending[0], self.pending[1]]) as usize;
            if self.pending.len() < size + 2 { break; }
            let text = String::from_utf8_lossy(&self.pending[2..size + 2]);
            output.push(text.into_owned());
            self.pending.drain(..size + 2);
        }
        Ok(output)
    }
    pub fn finish(&self) -> Result<(), ()> { Ok(()) }
}
