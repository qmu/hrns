//! Portable contracts exist only in evaluation-compat builds.
use crate::error::Result;
use serde_json::Value;

pub fn selected(_: &Value) -> bool { false }
pub fn validate_policy(_: &Value) -> Result<()> { bail!("portable evaluation profile is not compiled in") }
pub fn validate(_: &Value, _: &Value) -> Result<()> { bail!("portable evaluation profile is not compiled in") }
pub fn prepare(_: &mut Value, _: &Value) -> Result<()> { bail!("portable evaluation profile is not compiled in") }
pub fn project(_: &mut Value, _: &Value) -> Result<()> { bail!("portable evaluation profile is not compiled in") }
pub fn rejection_code(_: &str) -> &'static str { "portable_profile_unavailable" }
pub fn rejection_shape(_: &Value, _: &Value) -> Value { Value::Null }
