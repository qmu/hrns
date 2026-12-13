//! Native client wire passthrough exists only in evaluation-compat builds.
use crate::error::Result;
use serde_json::Value;

pub const RESPONSE_LIMIT: usize = 256 * 1024;
pub fn selected(_: &Value) -> bool { false }
pub fn validate_policy(_: &Value) -> Result<()> { bail!("native client Messages profile is not compiled in") }
pub fn validate(_: &Value, _: &Value) -> Result<()> { bail!("native client Messages profile is not compiled in") }

pub struct Wire {
    pub body: Vec<u8>,
    pub value: Value,
    pub path: String,
    pub beta: Option<String>,
    pub browser: Option<String>,
}
impl Wire {
    pub fn new(_: Vec<u8>, _: String, _: Option<String>, _: Option<String>, _: Option<String>, _: &Value) -> Result<Self> {
        bail!("native client Messages profile is not compiled in")
    }
    pub fn receipt(&self) -> Value { Value::Null }
}
pub fn reflection_view(_: &[u8]) -> Result<Value> { bail!("native client Messages profile is not compiled in") }
