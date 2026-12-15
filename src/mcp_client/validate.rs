//! The accepted JSON Schema subset. Check the whole schema before evaluating
//! any branch, so an unsupported keyword can never turn into a successful match.
use crate::error::{Context, Result};
use serde_json::{Number, Value};
use std::{cmp::Ordering, collections::BTreeSet};

const REF_DEPTH: usize = 8;
const ARG_DEPTH: usize = 12;
const ARG_BYTES: usize = 64 * 1024;
const EVALUATIONS: usize = 4096;

pub(crate) fn check_schema(schema: &Value) -> Result<()> {
    SchemaCheck {
        root: schema,
        active: BTreeSet::new(),
        checked: BTreeSet::new(),
    }
    .visit(schema, 0)
}

fn reference<'a>(root: &'a Value, target: &Value) -> Result<&'a Value> {
    let target = target
        .as_str()
        .context("MCP schema reference must be a string")?;
    if !(target.starts_with("#/$defs/") || target.starts_with("#/definitions/")) {
        bail!("MCP schema reference must address a local definition");
    }
    root.pointer(&target[1..])
        .context("MCP schema reference does not resolve")
}

fn schema_type(value: &Value) -> bool {
    matches!(
        value.as_str(),
        Some("object" | "array" | "string" | "boolean" | "null" | "number" | "integer")
    )
}

struct SchemaCheck<'a> {
    root: &'a Value,
    active: BTreeSet<usize>,
    checked: BTreeSet<(usize, usize)>,
}

impl SchemaCheck<'_> {
    fn visit(&mut self, schema: &Value, refs: usize) -> Result<()> {
        if schema.is_boolean() {
            return Ok(());
        }
        let fields = schema
            .as_object()
            .context("MCP schema must be an object or boolean")?;
        let id = schema as *const Value as usize;
        if refs > REF_DEPTH || self.active.contains(&id) {
            bail!("MCP schema reference reaches a cycle or depth limit");
        }
        if self.checked.contains(&(id, refs)) {
            return Ok(());
        }
        self.active.insert(id);
        for (key, value) in fields {
            match key.as_str() {
                "title" | "description" | "$comment" | "default" | "examples" | "deprecated"
                | "readOnly" | "writeOnly" | "const" => {}
                "$schema" if value == "https://json-schema.org/draft/2020-12/schema" => {}
                "type"
                    if schema_type(value)
                        || value.as_array().is_some_and(|types| {
                            !types.is_empty() && types.len() <= 7 && types.iter().all(schema_type)
                        }) => {}
                "required"
                    if value
                        .as_array()
                        .is_some_and(|names| names.iter().all(Value::is_string)) => {}
                "enum" if value.as_array().is_some_and(|values| !values.is_empty()) => {}
                "minItems" | "maxItems" | "minLength" | "maxLength" | "minProperties"
                | "maxProperties"
                    if value.as_u64().is_some() => {}
                "minimum" | "maximum" | "exclusiveMinimum" | "exclusiveMaximum"
                    if value.is_number() => {}
                "properties" | "$defs" | "definitions" => {
                    for child in value
                        .as_object()
                        .context("MCP schema needs a property or definition map")?
                        .values()
                    {
                        self.visit(child, refs)?;
                    }
                }
                "additionalProperties" | "items" | "not" => self.visit(value, refs)?,
                "allOf" | "anyOf" | "oneOf" | "prefixItems" => {
                    let list = value
                        .as_array()
                        .filter(|list| !list.is_empty() && list.len() <= 16)
                        .context("MCP schema needs 1 to 16 branches or prefix items")?;
                    for child in list {
                        self.visit(child, refs)?;
                    }
                }
                "$ref" => self.visit(reference(self.root, value)?, refs + 1)?,
                _ => bail!("MCP schema has an unsupported or invalid keyword"),
            }
        }
        self.active.remove(&id);
        self.checked.insert((id, refs));
        Ok(())
    }
}

pub(crate) fn validate_arguments(schema: &Value, arguments: &Value) -> Result<()> {
    if !arguments.is_object() || serde_json::to_vec(arguments)?.len() > ARG_BYTES {
        bail!("MCP arguments must be an object within 64 KiB");
    }
    argument_depth(arguments, 1)?;
    check_schema(schema)?;
    let mut validator = Validator {
        root: schema,
        remaining: EVALUATIONS,
    };
    if !validator.matches(schema, arguments)? {
        bail!("MCP arguments do not match the input schema");
    }
    Ok(())
}

fn argument_depth(value: &Value, depth: usize) -> Result<()> {
    if depth > ARG_DEPTH {
        bail!("MCP arguments exceed the depth limit");
    }
    match value {
        Value::Array(items) => {
            for item in items {
                argument_depth(item, depth + 1)?;
            }
        }
        Value::Object(items) => {
            for item in items.values() {
                argument_depth(item, depth + 1)?;
            }
        }
        _ => {}
    }
    Ok(())
}

fn integer(number: &Number) -> Option<i128> {
    number
        .as_i64()
        .map(i128::from)
        .or_else(|| number.as_u64().map(i128::from))
}

fn integer_against_real(integer: i128, real: f64) -> Ordering {
    // All serde_json integer representations fit in i128 with room to spare.
    match integer.cmp(&(real.trunc() as i128)) {
        Ordering::Equal if real.fract() > 0. => Ordering::Less,
        Ordering::Equal if real.fract() < 0. => Ordering::Greater,
        order => order,
    }
}

fn compare(left: &Number, right: &Number) -> Ordering {
    match (integer(left), integer(right)) {
        (Some(left), Some(right)) => left.cmp(&right),
        (Some(left), None) => integer_against_real(left, right.as_f64().unwrap()),
        (None, Some(right)) => integer_against_real(right, left.as_f64().unwrap()).reverse(),
        (None, None) => left
            .as_f64()
            .unwrap()
            .partial_cmp(&right.as_f64().unwrap())
            .unwrap(),
    }
}

fn number(value: &Value) -> Option<&Number> {
    match value {
        Value::Number(n) => Some(n),
        _ => None,
    }
}

fn accepts_type(kind: &Value, argument: &Value) -> bool {
    match kind.as_str() {
        Some("object") => argument.is_object(),
        Some("array") => argument.is_array(),
        Some("string") => argument.is_string(),
        Some("boolean") => argument.is_boolean(),
        Some("null") => argument.is_null(),
        Some("number") => argument.is_number(),
        Some("integer") => number(argument).is_some_and(|num| {
            integer(num).is_some() || num.as_f64().is_some_and(|num| num.fract() == 0.)
        }),
        _ => false,
    }
}

struct Validator<'a> {
    root: &'a Value,
    remaining: usize,
}

impl Validator<'_> {
    fn step(&mut self) -> Result<()> {
        self.remaining = self
            .remaining
            .checked_sub(1)
            .context("MCP schema evaluation budget exhausted")?;
        Ok(())
    }

    fn equal(&mut self, a: &Value, b: &Value) -> Result<bool> {
        self.step()?;
        match (a, b) {
            (Value::Number(a), Value::Number(b)) => return Ok(compare(a, b).is_eq()),
            (Value::Array(a), Value::Array(b)) if a.len() == b.len() => {
                for (a, b) in a.iter().zip(b) {
                    if !self.equal(a, b)? {
                        return Ok(false);
                    }
                }
                return Ok(true);
            }
            (Value::Object(a), Value::Object(b)) if a.len() == b.len() => {
                for (key, a) in a {
                    if let Some(b) = b.get(key) {
                        if self.equal(a, b)? {
                            continue;
                        }
                    }
                    return Ok(false);
                }
                return Ok(true);
            }
            _ => {}
        }
        Ok(a == b)
    }

    fn matches(&mut self, schema: &Value, arg: &Value) -> Result<bool> {
        self.step()?;
        if let Some(allowed) = schema.as_bool() {
            return Ok(allowed);
        }
        for (key, value) in schema.as_object().unwrap() {
            let accepted = match key.as_str() {
                "$ref" => self.matches(reference(self.root, value)?, arg)?,
                "type" => value.as_array().map_or_else(
                    || accepts_type(value, arg),
                    |kinds| kinds.iter().any(|kind| accepts_type(kind, arg)),
                ),
                "const" => self.equal(value, arg)?,
                "enum" => {
                    let mut found = false;
                    for case in value.as_array().unwrap() {
                        if self.equal(case, arg)? {
                            found = true;
                            break;
                        }
                    }
                    found
                }
                "allOf" | "anyOf" | "oneOf" => {
                    let list = value.as_array().unwrap();
                    let mut count = 0;
                    for branch in list {
                        count += usize::from(self.matches(branch, arg)?);
                    }
                    match key.as_str() {
                        "allOf" => count == list.len(),
                        "anyOf" => count > 0,
                        _ => count == 1,
                    }
                }
                "not" => !self.matches(value, arg)?,
                "required" => arg.as_object().is_none_or(|object| {
                    value
                        .as_array()
                        .unwrap()
                        .iter()
                        .all(|key| object.contains_key(key.as_str().unwrap()))
                }),
                "properties" | "additionalProperties" if arg.is_object() => {
                    self.object_children(schema, key == "properties", arg)?
                }
                "items" | "prefixItems" if arg.is_array() => {
                    self.array_children(schema, key == "prefixItems", arg)?
                }
                "minLength" | "maxLength" => arg
                    .as_str()
                    .is_none_or(|text| size_matches(key, value, text.chars().count())),
                "minItems" | "maxItems" => arg
                    .as_array()
                    .is_none_or(|items| size_matches(key, value, items.len())),
                "minProperties" | "maxProperties" => arg
                    .as_object()
                    .is_none_or(|items| size_matches(key, value, items.len())),
                "minimum" | "maximum" | "exclusiveMinimum" | "exclusiveMaximum" => number(arg)
                    .is_none_or(|arg| {
                        let order = compare(arg, number(value).unwrap());
                        match key.as_str() {
                            "minimum" => !order.is_lt(),
                            "maximum" => !order.is_gt(),
                            "exclusiveMinimum" => order.is_gt(),
                            _ => order.is_lt(),
                        }
                    }),
                _ => true,
            };
            if !accepted {
                return Ok(false);
            }
        }
        Ok(true)
    }

    fn object_children(&mut self, schema: &Value, declared: bool, arg: &Value) -> Result<bool> {
        for (key, value) in arg.as_object().unwrap() {
            let property = schema["properties"].get(key);
            let rule = match (declared, property) {
                (true, Some(rule)) => rule,
                (false, None) => &schema["additionalProperties"],
                _ => continue,
            };
            if !self.matches(rule, value)? {
                return Ok(false);
            }
        }
        Ok(true)
    }

    fn array_children(&mut self, schema: &Value, prefix: bool, arg: &Value) -> Result<bool> {
        let count = schema["prefixItems"].as_array().map_or(0, Vec::len);
        for (i, value) in arg.as_array().unwrap().iter().enumerate() {
            let rule = if prefix && i < count {
                &schema["prefixItems"][i]
            } else if !prefix && i >= count {
                &schema["items"]
            } else {
                continue;
            };
            if !self.matches(rule, value)? {
                return Ok(false);
            }
        }
        Ok(true)
    }
}

fn size_matches(key: &str, bound: &Value, actual: usize) -> bool {
    let bound = bound.as_u64().unwrap();
    if key.starts_with("min") {
        actual as u64 >= bound
    } else {
        actual as u64 <= bound
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn validates_supported_subset_and_refuses_unknown_or_cyclic_schemas() {
        let schema = json!({
            "type":"object","required":["key"],"additionalProperties":false,
            "properties":{
                "key":{"$ref":"#/$defs/key"},
                "tuple":{"type":"array","prefixItems":[{"type":"string"}],"items":false}
            },
            "$defs":{"key":{"oneOf":[{"type":"integer","minimum":1},{"const":"other"}]}}
        });
        assert!(validate_arguments(&schema, &json!({"key":2,"tuple":["x"]})).is_ok());
        assert!(validate_arguments(&schema, &json!({"key":"other"})).is_ok());
        for args in [
            json!({"key":0}),
            json!({"key":2,"unlisted":true}),
            json!({"key":2,"tuple":["x",1]}),
            json!({"key":2.5}),
            json!({}),
            json!({"key":"x".repeat(65536)}),
        ] {
            assert!(validate_arguments(&schema, &args).is_err(), "{args}");
        }
        for bad in [
            json!({"properties":{"key":{"pattern":"."}}}),
            json!({"anyOf":[{},{"$ref":"https://outside.invalid/schema"}]}),
            json!({"$ref":"#/$defs/key","$defs":{"key":{"$ref":"#/$defs/key"}}}),
            json!({"minLength":-1}),
        ] {
            assert!(check_schema(&bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn shared_references_exhaust_evaluation_budget_with_a_hard_error() {
        let mut defs = serde_json::Map::new();
        for i in 0..8 {
            defs.insert(
                format!("s{i}"),
                if i == 0 {
                    json!({})
                } else {
                    json!({"allOf":vec![json!({"$ref":format!("#/$defs/s{}",i-1)}); 4]})
                },
            );
        }
        let schema = json!({"$defs":defs,"$ref":"#/$defs/s7"});
        assert!(check_schema(&schema).is_ok());
        assert!(
            validate_arguments(&schema, &json!({}))
                .unwrap_err()
                .to_string()
                .contains("evaluation budget")
        );
    }
}
