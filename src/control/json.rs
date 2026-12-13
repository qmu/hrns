use crate::error::Result;
use serde::{
    Deserialize, Deserializer,
    de::{self, MapAccess, SeqAccess, Visitor},
};
use serde_json::{Map, Number, Value};
use std::fmt;

struct Unique(Value);
impl<'de> Deserialize<'de> for Unique {
    fn deserialize<D: Deserializer<'de>>(decoder: D) -> std::result::Result<Self, D::Error> {
        struct JsonVisitor;
        impl<'de> Visitor<'de> for JsonVisitor {
            type Value = Unique;
            fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                f.write_str("bounded JSON with unique keys")
            }
            fn visit_bool<E: de::Error>(self, v: bool) -> std::result::Result<Unique, E> {
                Ok(Unique(Value::Bool(v)))
            }
            fn visit_i64<E: de::Error>(self, v: i64) -> std::result::Result<Unique, E> {
                Ok(Unique(Value::Number(v.into())))
            }
            fn visit_u64<E: de::Error>(self, v: u64) -> std::result::Result<Unique, E> {
                Ok(Unique(Value::Number(v.into())))
            }
            fn visit_f64<E: de::Error>(self, v: f64) -> std::result::Result<Unique, E> {
                Number::from_f64(v)
                    .map(|v| Unique(Value::Number(v)))
                    .ok_or_else(|| E::custom("nonfinite JSON number"))
            }
            fn visit_str<E: de::Error>(self, v: &str) -> std::result::Result<Unique, E> {
                Ok(Unique(Value::String(v.to_owned())))
            }
            fn visit_unit<E: de::Error>(self) -> std::result::Result<Unique, E> {
                Ok(Unique(Value::Null))
            }
            fn visit_seq<A: SeqAccess<'de>>(
                self,
                mut items: A,
            ) -> std::result::Result<Unique, A::Error> {
                let mut result = Vec::new();
                while let Some(Unique(value)) = items.next_element()? {
                    if result.len() >= 4096 {
                        return Err(de::Error::custom("JSON array exceeds bound"));
                    }
                    result.push(value);
                }
                Ok(Unique(Value::Array(result)))
            }
            fn visit_map<A: MapAccess<'de>>(
                self,
                mut items: A,
            ) -> std::result::Result<Unique, A::Error> {
                let mut result = Map::new();
                while let Some((key, Unique(value))) = items.next_entry::<String, Unique>()? {
                    if result.len() >= 4096 || result.contains_key(&key) {
                        return Err(de::Error::custom("duplicate key or JSON object bound"));
                    }
                    result.insert(key, value);
                }
                Ok(Unique(Value::Object(result)))
            }
        }
        decoder.deserialize_any(JsonVisitor)
    }
}

pub fn parse(bytes: &[u8]) -> Result<Value> {
    parse_bounded(bytes, 1024 * 1024)
}

// Callers select a protocol-specific byte ceiling; duplicate-key, collection
// and nesting checks are identical to the default control parser.
pub(crate) fn parse_bounded(bytes: &[u8], limit: usize) -> Result<Value> {
    if bytes.len() > limit {
        bail!("JSON exceeds limit");
    }
    crate::json_bounds::preflight(bytes,limit)?;
    let mut decoder = serde_json::Deserializer::from_slice(bytes);
    let result = Unique::deserialize(&mut decoder)?.0;
    decoder.end()?;
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn protocol_specific_byte_limit_keeps_default_and_unique_key_checks() {
        let bytes = format!("{{\"padding\":\"{}\"}}", "x".repeat(1024 * 1024)).into_bytes();
        assert!(parse(&bytes).is_err());
        assert!(parse_bounded(&bytes, bytes.len()).is_ok());
        assert!(parse_bounded(&bytes, bytes.len() - 1).is_err());
        let ambiguous = format!("{{\"padding\":\"{}\",\"padding\":0}}", "x".repeat(1024 * 1024)).into_bytes();
        assert!(parse_bounded(&ambiguous, ambiguous.len()).is_err());
    }

    #[test]
    fn ambiguous_nonfinite_trailing_and_unbounded_json_is_rejected() {
        assert_eq!(
            parse(br#"{"a":[true,null,1,-2,1.5,"text"]}"#).unwrap()["a"][2],
            1
        );
        for data in [
            br#"{"a":1,"a":2}"#.as_slice(),
            b"NaN",
            b"{}{}",
            b"[Infinity]",
        ] {
            assert!(parse(data).is_err());
        }
        assert!(parse(format!("[{}0]", "0,".repeat(4096)).as_bytes()).is_err());
    }
}
