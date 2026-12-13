//! The ordinary controller accepts only the native HRNS request contract.
use crate::error::Result;
use serde_json::Value;

pub const CODEX: &str = "codex-native-v1";
pub const CODEX_MCP: &str = "codex-common-mcp-v1";
#[cfg(test)]
pub const NATIVE: &str = "opencode-native-v1";

pub fn select(policy: &mut Value, profile: &str) -> Result<()> {
    if profile != "hrns-strict-v1" {
        bail!("evaluation request profiles are not compiled in; rebuild with evaluation-compat");
    }
    policy.as_object_mut().ok_or_else(|| err!("policy object required"))?.remove("request_profile");
    Ok(())
}

pub fn validate(_: &Value, _: &Value) -> Result<()> {
    bail!("evaluation request profiles are not compiled in")
}

pub fn message_only(body: &Value, response: &Value) -> bool {
    body["tool_choice"] != "none"
        || response["output"].as_array().is_some_and(|items| items.iter().all(|item| {
            matches!(item["type"].as_str(), Some("message" | "reasoning"))
        }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn ordinary_controller_accepts_only_its_own_request_contract() {
        let mut policy = json!({"model":"fixture"});
        select(&mut policy,"hrns-strict-v1").unwrap();
        assert!(policy.get("request_profile").is_none());
        for profile in ["opencode-mcp-v2", "codex-native-v1", "claude-messages-v1"] {
            assert!(select(&mut policy,profile).is_err());
            assert!(policy.get("request_profile").is_none());
        }
    }
}
