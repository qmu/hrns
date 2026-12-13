use crate::error::{Context, Result};
use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode, decode_header};
use serde::Deserialize;
use serde_json::Value;
use std::time::{SystemTime, UNIX_EPOCH};

pub const ISSUER: &str = "https://auth.openai.com";

#[derive(Deserialize)]
#[serde(untagged)]
enum Audience {
    One(String),
    Many(Vec<String>),
}

#[derive(Deserialize)]
struct Claims {
    iss: String,
    aud: Audience,
    sub: String,
    exp: u64,
    iat: u64,
    nonce: Option<String>,
    azp: Option<String>,
}

pub fn verify(
    token: &str,
    jwks: &Value,
    client: &str,
    nonce: Option<&str>,
    subject: Option<&str>,
) -> Result<String> {
    if token.len() > 16384 || client.is_empty() || subject.is_some_and(str::is_empty) {
        bail!("invalid identity envelope");
    }
    let header = decode_header(token)?;
    if header.alg != Algorithm::RS256
        || header.crit.is_some()
        || header.typ.as_deref().is_some_and(|v| v != "JWT")
        || header.enc.is_some()
        || header.zip.is_some()
        || header.jku.is_some()
        || header.jwk.is_some()
        || header.x5u.is_some()
    {
        bail!("unsupported identity header");
    }
    let kid = header.kid.context("identity key id missing")?;
    if kid.is_empty() || kid.len() > 256 {
        bail!("invalid identity key id");
    }
    let keys = jwks
        .get("keys")
        .and_then(Value::as_array)
        .context("invalid identity key set")?;
    if keys.len() > 64 {
        bail!("identity key set exceeds bound");
    }
    let matches: Vec<_> = keys
        .iter()
        .filter(|key| {
            key.get("kid").and_then(Value::as_str) == Some(&kid)
                && key.get("kty").and_then(Value::as_str) == Some("RSA")
                && key.get("use").is_none_or(|v| v.as_str() == Some("sig"))
                && key.get("alg").is_none_or(|v| v.as_str() == Some("RS256"))
        })
        .collect();
    if matches.len() != 1 {
        bail!("identity signing key missing or ambiguous");
    }
    let key = matches[0];
    if key.get("key_ops").is_some_and(|ops| {
        ops.as_array()
            .is_none_or(|ops| !ops.iter().any(|v| v.as_str() == Some("verify")))
    }) {
        bail!("identity key does not permit verification");
    }
    let n = key
        .get("n")
        .and_then(Value::as_str)
        .context("RSA modulus missing")?;
    let e = key
        .get("e")
        .and_then(Value::as_str)
        .context("RSA exponent missing")?;
    if n.len() > 2048 || e.len() > 16 {
        bail!("RSA key exceeds bound");
    }
    let key = DecodingKey::from_rsa_components(n, e)?;
    let mut policy = Validation::new(Algorithm::RS256);
    policy.leeway = 5;
    policy.validate_nbf = true;
    policy.set_required_spec_claims(&["iss", "aud", "sub", "exp"]);
    policy.set_issuer(&[ISSUER]);
    policy.set_audience(&[client]);
    policy.sub = subject.map(str::to_owned);
    let claims = decode::<Claims>(token, &key, &policy)?.claims;
    let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs();
    let audiences = match &claims.aud {
        Audience::One(value) => vec![value.as_str()],
        Audience::Many(values) => values.iter().map(String::as_str).collect(),
    };
    if claims.iss != ISSUER
        || subject.is_some_and(|expected| claims.sub != expected)
        || claims.sub.is_empty()
        || claims.sub.chars().any(char::is_control)
        || claims.sub.len() > 1024
        || claims.exp <= claims.iat
        || claims.iat > now.saturating_add(5)
        || !audiences.contains(&client)
        || claims.azp.as_deref().is_some_and(|azp| azp != client)
        || audiences.len() > 1 && claims.azp.as_deref() != Some(client)
    {
        bail!("identity claims differ from policy");
    }
    if let Some(expected) = nonce {
        let actual = claims.nonce.as_deref().context("identity nonce missing")?;
        if aws_lc_rs::constant_time::verify_slices_are_equal(actual.as_bytes(), expected.as_bytes())
            .is_err()
        {
            bail!("identity nonce mismatch");
        }
    }
    Ok(claims.sub)
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use jsonwebtoken::{EncodingKey, Header, encode};
    use serde_json::json;

    pub fn jwks() -> Value {
        serde_json::from_str(include_str!(concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/tests/fixtures/native-identity/jwks.json"
        )))
        .unwrap()
    }
    pub fn claims() -> Value {
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_secs();
        json!({"iss":ISSUER,"aud":"synthetic-client","sub":"synthetic-subject","iat":now,"exp":now+3600,"nonce":"synthetic-nonce"})
    }
    pub fn token(value: Value) -> String {
        let mut header = Header::new(Algorithm::RS256);
        header.kid = Some("synthetic-key".into());
        encode(
            &header,
            &value,
            &EncodingKey::from_rsa_der(include_bytes!(concat!(
                env!("CARGO_MANIFEST_DIR"),
                "/tests/fixtures/native-identity/synthetic-private.der"
            ))),
        )
        .unwrap()
    }
    fn check(token: &str, keys: &Value) -> Result<String> {
        verify(
            token,
            keys,
            "synthetic-client",
            Some("synthetic-nonce"),
            Some("synthetic-subject"),
        )
    }

    #[test]
    fn verifies_rsa_signature_identity_and_nonce() {
        assert!(check(&token(claims()), &jwks()).is_ok());
        let mut value = claims();
        value["aud"] = json!(["synthetic-client", "other"]);
        value["azp"] = json!("synthetic-client");
        assert!(check(&token(value), &jwks()).is_ok());
    }

    #[test]
    fn first_login_returns_only_verified_subject_and_requires_attempt_nonce() {
        let verify_new = |value: Value| {
            verify(
                &token(value),
                &jwks(),
                "synthetic-client",
                Some("synthetic-nonce"),
                None,
            )
        };
        assert_eq!(verify_new(claims()).unwrap(), "synthetic-subject");
        for value in [json!(""), json!("bad\nsubject"), json!("s".repeat(1025))] {
            let mut candidate = claims();
            candidate["sub"] = value;
            assert!(verify_new(candidate).is_err());
        }
        for (field, value) in [
            ("nonce", json!("other")),
            ("aud", json!("other")),
            ("iss", json!("https://attacker.invalid")),
        ] {
            let mut candidate = claims();
            candidate[field] = value;
            assert!(verify_new(candidate).is_err());
        }
        let mut candidate = claims();
        candidate.as_object_mut().unwrap().remove("nonce");
        assert!(verify_new(candidate).is_err());
        assert!(
            verify(
                &token(claims()),
                &jwks(),
                "synthetic-client",
                Some("synthetic-nonce"),
                Some("other-account")
            )
            .is_err()
        );
    }

    #[test]
    fn wrong_identity_time_nonce_audience_and_missing_claims_fail() {
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_secs();
        for (key, value) in [
            ("iss", json!("https://attacker.invalid")),
            ("aud", json!("other")),
            ("sub", json!("other")),
            ("nonce", json!("other")),
            ("iat", json!(now + 60)),
            ("exp", json!(now - 60)),
            ("nbf", json!(now + 60)),
            ("azp", json!("other")),
            ("aud", json!(["synthetic-client", "other"])),
            ("iat", json!(true)),
        ] {
            let mut candidate = claims();
            candidate[key] = value;
            assert!(check(&token(candidate), &jwks()).is_err(), "{key}");
        }
        for key in ["iss", "aud", "sub", "exp", "iat", "nonce"] {
            let mut candidate = claims();
            candidate.as_object_mut().unwrap().remove(key);
            assert!(check(&token(candidate), &jwks()).is_err(), "{key}");
        }
    }

    #[test]
    fn wrong_algorithm_signature_and_ambiguous_keys_fail() {
        let value = token(claims());
        let mut tampered = value.into_bytes();
        let last = tampered.len() - 10;
        tampered[last] = if tampered[last] == b'a' { b'b' } else { b'a' };
        assert!(check(std::str::from_utf8(&tampered).unwrap(), &jwks()).is_err());
        let mut keys = jwks();
        let duplicate = keys["keys"][0].clone();
        keys["keys"].as_array_mut().unwrap().push(duplicate);
        assert!(check(&token(claims()), &keys).is_err());
        assert!(check(&token(claims()), &json!({"keys":[]})).is_err());
        let mut header = Header::new(Algorithm::HS256);
        header.kid = Some("synthetic-key".into());
        let value = encode(
            &header,
            &claims(),
            &EncodingKey::from_secret(b"synthetic-hmac-key-at-least-32-bytes"),
        )
        .unwrap();
        assert!(check(&value, &jwks()).is_err());
    }

    #[test]
    fn duplicate_security_claims_are_not_deserialized() {
        assert!(
            serde_json::from_str::<Claims>(
                r#"{"iss":"a","iss":"b","aud":"c","sub":"s","exp":10,"iat":1}"#
            )
            .is_err()
        );
    }
}
