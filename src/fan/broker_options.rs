//! Parent-selected Responses policy shared by direct fan calls and Full children.
use crate::{config::Config,error::{Context,Result}};
use serde_json::{Value,json};
pub fn parse(value:&Value,model:&str)->Result<Config> {
    if value.as_object().is_none_or(|o|o.len()!=2 || !o.contains_key("max_output_tokens") || !o.contains_key("model_options")) {bail!("invalid fan broker options");}
    let mut config=Config::default();config.model=model.to_owned();
    config.max_output_tokens=value["max_output_tokens"].as_u64().and_then(|n|usize::try_from(n).ok()).context("invalid fan output limit")?;
    config.model_options=value["model_options"].clone();
    crate::responses::request(&json!({"messages":[]}),&config)?;
    Ok(config)
}
pub fn child(config:&mut Value,selected:&Value)->Result<()> {
    let object=config.as_object_mut().context("agent config must be object")?;
    object.insert("max_output_tokens".into(),selected["max_output_tokens"].clone());
    object.insert("model_options".into(),selected["model_options"].clone());Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn preserves_selected_policy_and_refuses_unregistered_options() {
        let selected=json!({"max_output_tokens":32,"model_options":{"reasoning_effort":"low","reasoning_summary":"auto","verbosity":"low"}});
        let config=parse(&selected,"claude-fixture").unwrap();
        let request=crate::responses::request(&json!({"messages":[{"role":"user","content":"bounded"}]}),&config).unwrap();
        assert_eq!(request["reasoning"],json!({"effort":"low","summary":"auto"}));assert_eq!(request["include"],json!(["reasoning.encrypted_content"]));assert_eq!(request["max_output_tokens"],32);
        let mut child_config=json!({"max_output_tokens":2048,"model_options":{"reasoning_effort":"high"},"max_requests":3});child(&mut child_config,&selected).unwrap();
        assert_eq!(child_config["model_options"],selected["model_options"]);assert_eq!(child_config["max_requests"],3);
        for invalid in [json!({"max_output_tokens":15,"model_options":{}}),json!({"max_output_tokens":32,"model_options":{"api_key":"forbidden"}}),json!({"max_output_tokens":32,"model_options":{},"extra":true})] {assert!(parse(&invalid,"claude-fixture").is_err());}
    }
}
