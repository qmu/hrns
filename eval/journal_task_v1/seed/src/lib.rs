mod parser;
mod engine;
pub fn run(input:&str)->String { parser::parse(input).and_then(engine::execute).unwrap_or_else(|_|"ERR".into()) }
