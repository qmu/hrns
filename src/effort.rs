//! One effort vocabulary shared by the interactive binary and native broker.

pub(crate) const DEFAULT: &str = "low";
pub(crate) const CHOICES: &str = "default, low, medium, high, xhigh, max, or a lowercase provider level";

pub(crate) fn valid(value: &str) -> bool {
    !value.is_empty() && value.len()<=32 && value.bytes().next().is_some_and(|b|b.is_ascii_lowercase())
        && value.bytes().all(|b|b.is_ascii_lowercase() || b.is_ascii_digit() || b==b'_' || b==b'-')
}
