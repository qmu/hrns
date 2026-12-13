pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;

pub trait Context<T> {
    fn context(self, message: &str) -> Result<T>;
}
impl<T, E: std::fmt::Display> Context<T> for std::result::Result<T, E> {
    fn context(self, message: &str) -> Result<T> {
        self.map_err(|e| format!("{message}: {e}").into())
    }
}
impl<T> Context<T> for Option<T> {
    fn context(self, message: &str) -> Result<T> {
        self.ok_or_else(|| message.to_owned().into())
    }
}
#[macro_export]
macro_rules! err {
    ($($arg:tt)*) => { Box::<dyn std::error::Error + Send + Sync>::from(format!($($arg)*)) };
}
#[macro_export]
macro_rules! bail {
    ($($arg:tt)*) => { return Err($crate::err!($($arg)*)) };
}
