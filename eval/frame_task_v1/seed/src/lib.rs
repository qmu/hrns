mod decoder;
mod transport;

pub fn run(input: &str) -> String {
    transport::decode_chunks(input)
}
