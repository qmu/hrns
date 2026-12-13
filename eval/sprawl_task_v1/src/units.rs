//! Integer arithmetic shared by reports. All callers provide nonnegative
//! bounded input, so neither floating point nor saturation is needed.

/// Round a nonnegative numerator to the closest multiple of the denominator,
/// returning the quotient. A remainder exactly halfway rounds upward.
pub(crate) fn nearest(numerator: i64, denominator: i64) -> i64 {
    let quotient = numerator / denominator;
    let remainder = numerator % denominator;
    quotient + i64::from(remainder * 2 >= denominator)
}

/// Count whole packages required to cover a nonnegative amount.
pub(crate) fn packages(amount: i64, size: i64) -> i64 {
    let whole = amount / size;
    whole + i64::from(amount % size != 0)
}
