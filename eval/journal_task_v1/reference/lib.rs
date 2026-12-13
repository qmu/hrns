mod parser;
mod engine;
pub fn run(input:&str)->String { parser::parse(input).and_then(engine::execute).unwrap_or_else(|_|"ERR".into()) }

#[cfg(test)] mod regression {
    #[test] fn replay_after_rename_and_delete_is_noop() {
        assert_eq!(super::run("BEGIN a\nPUT x 1\nCOMMIT a\nBEGIN b\nRENAME x y\nCOMMIT b\nBEGIN c\nDEL y\nCOMMIT c\nBEGIN b\nRENAME x y\nCOMMIT b\nDUMP"),"-");
    }
}
