//! Parent-only S3 SigV4, signed single-chunk payloads. No credential discovery.
use crate::error::{Context, Result};
use aws_lc_rs::hmac;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    time::{SystemTime, UNIX_EPOCH},
};
use ureq::http::{HeaderValue, Request};

pub struct Credentials {
    pub region: String,
    pub access_key: String,
    pub secret_key: String,
    pub session_token: Option<String>,
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

// Encode a URL component once. Preserve encoded slashes in paths and never
// normalize duplicate slashes or dot segments (they are part of an S3 key).
fn component(value: &str, path: bool) -> Result<String> {
    let mut output = String::new();
    let bytes = value.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        let mut b = bytes[i];
        let escaped = b == b'%';
        if escaped {
            let digits = bytes.get(i + 1..i + 3).context("invalid S3 URL escape")?;
            let digit = |b: u8| (b as char).to_digit(16).context("invalid S3 URL escape");
            b = (digit(digits[0])? * 16 + digit(digits[1])?) as u8;
            i += 2;
        }
        if b.is_ascii_alphanumeric() || b"-._~".contains(&b) || (path && b == b'/' && !escaped) {
            output.push(b as char);
        } else {
            output.push_str(&format!("%{b:02X}"));
        }
        i += 1;
    }
    Ok(output)
}

fn query(raw: &str) -> Result<String> {
    let mut pairs = Vec::new();
    if !raw.is_empty() {
        for part in raw.split('&') {
            let (key, value) = part.split_once('=').unwrap_or((part, ""));
            let key = component(key, false)?;
            if [
                "x-amz-algorithm",
                "x-amz-credential",
                "x-amz-date",
                "x-amz-expires",
                "x-amz-security-token",
                "x-amz-signedheaders",
                "x-amz-signature",
            ]
            .contains(&key.to_ascii_lowercase().as_str())
            {
                bail!("S3 signing cannot be combined with presigned query parameters");
            }
            pairs.push((key, component(value, false)?));
        }
    }
    pairs.sort();
    Ok(pairs
        .into_iter()
        .map(|(k, v)| format!("{k}={v}"))
        .collect::<Vec<_>>()
        .join("&"))
}

fn timestamp(seconds: u64) -> Result<String> {
    let time: libc::time_t = seconds.try_into().context("S3 clock out of range")?;
    // gmtime_r writes only this local tm and does not mutate process timezone.
    let mut utc: libc::tm = unsafe { std::mem::zeroed() };
    if unsafe { libc::gmtime_r(&time, &mut utc) }.is_null() || !(70..=8099).contains(&utc.tm_year) {
        bail!("S3 clock out of range");
    }
    Ok(format!(
        "{:04}{:02}{:02}T{:02}{:02}{:02}Z",
        utc.tm_year + 1900,
        utc.tm_mon + 1,
        utc.tm_mday,
        utc.tm_hour,
        utc.tm_min,
        utc.tm_sec
    ))
}

impl Credentials {
    pub fn validate(&self) -> Result<()> {
        if self.region.is_empty()
            || self.region.len() > 64
            || !self
                .region
                .bytes()
                .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
            || self.access_key.is_empty()
            || self.access_key.len() > 128
            || !self.access_key.bytes().all(|b| b.is_ascii_alphanumeric())
            || self.secret_key.is_empty()
            || self.secret_key.len() > 4096
            || self.secret_key.bytes().any(|b| b.is_ascii_control())
            || self.session_token.as_ref().is_some_and(|v| {
                v.is_empty() || v.len() > 8192 || !v.bytes().all(|b| (33..=126).contains(&b))
            })
        {
            bail!("invalid S3 signing configuration");
        }
        Ok(())
    }

    pub fn sign(&self, request: &mut Request<Vec<u8>>) -> Result<String> {
        self.sign_at(
            request,
            &timestamp(SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs())?,
        )
    }

    fn sign_at(&self, request: &mut Request<Vec<u8>>, date: &str) -> Result<String> {
        self.validate()?;
        for key in [
            "authorization",
            "host",
            "x-amz-date",
            "x-amz-content-sha256",
            "x-amz-security-token",
        ] {
            if request.headers().contains_key(key) {
                bail!("S3 signer owns authentication, host and payload-hash headers");
            }
        }
        let uri = request.uri();
        let authority = uri
            .authority()
            .context("S3 URL authority required")?
            .as_str()
            .to_owned();
        let path = component(uri.path(), true)?;
        let query = query(uri.query().unwrap_or(""))?;
        let suffix = if query.is_empty() {
            String::new()
        } else {
            format!("?{query}")
        };
        *request.uri_mut() = format!("https://{authority}{path}{suffix}").parse()?;
        let payload = hex(&Sha256::digest(request.body()));
        for (name, value) in [
            ("host", authority.as_str()),
            ("x-amz-date", date),
            ("x-amz-content-sha256", payload.as_str()),
        ] {
            request
                .headers_mut()
                .insert(name, HeaderValue::from_str(value)?);
        }
        if let Some(token) = &self.session_token {
            request
                .headers_mut()
                .insert("x-amz-security-token", HeaderValue::from_str(token)?);
        }
        let mut headers = BTreeMap::new();
        for key in request.headers().keys() {
            let values = request
                .headers()
                .get_all(key)
                .iter()
                .map(|value| {
                    Ok(value
                        .to_str()
                        .context("S3 signed headers must be text")?
                        .split_ascii_whitespace()
                        .collect::<Vec<_>>()
                        .join(" "))
                })
                .collect::<Result<Vec<_>>>()?;
            headers.insert(key.as_str(), values.join(","));
        }
        let names = headers.keys().copied().collect::<Vec<_>>().join(";");
        let canonical_headers = headers
            .iter()
            .map(|(k, v)| format!("{k}:{v}\n"))
            .collect::<String>();
        let canonical = format!(
            "{}\n{path}\n{query}\n{canonical_headers}\n{names}\n{payload}",
            request.method()
        );
        let scope = format!("{}/{}/s3/aws4_request", &date[..8], self.region);
        let string_to_sign = format!(
            "AWS4-HMAC-SHA256\n{date}\n{scope}\n{}",
            hex(&Sha256::digest(canonical.as_bytes()))
        );
        let mac = |key: &[u8], data: &str| {
            hmac::sign(&hmac::Key::new(hmac::HMAC_SHA256, key), data.as_bytes())
        };
        let key = mac(format!("AWS4{}", self.secret_key).as_bytes(), &date[..8]);
        let key = mac(key.as_ref(), &self.region);
        let key = mac(key.as_ref(), "s3");
        let key = mac(key.as_ref(), "aws4_request");
        let signature = hex(mac(key.as_ref(), &string_to_sign).as_ref());
        let authorization = format!(
            "AWS4-HMAC-SHA256 Credential={}/{scope},SignedHeaders={names},Signature={signature}",
            self.access_key
        );
        request
            .headers_mut()
            .insert("authorization", HeaderValue::from_str(&authorization)?);
        Ok(signature)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn example() -> Credentials {
        Credentials {
            region: "us-east-1".into(),
            access_key: "AKIAIOSFODNN7EXAMPLE".into(),
            secret_key: "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY".into(),
            session_token: None,
        }
    }
    #[test]
    fn published_aws_get_and_put_vectors() {
        // https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sig-v4-header-based-auth.html
        let mut get = Request::builder()
            .uri("https://examplebucket.s3.amazonaws.com/test.txt")
            .header("range", "bytes=0-9")
            .body(vec![])
            .unwrap();
        assert_eq!(
            example().sign_at(&mut get, "20130524T000000Z").unwrap(),
            "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"
        );
        let mut put = Request::builder()
            .method("PUT")
            .uri("https://examplebucket.s3.amazonaws.com/test$file.text")
            .header("date", "Fri, 24 May 2013 00:00:00 GMT")
            .header("x-amz-storage-class", "REDUCED_REDUNDANCY")
            .body(b"Welcome to Amazon S3.".to_vec())
            .unwrap();
        assert_eq!(
            example().sign_at(&mut put, "20130524T000000Z").unwrap(),
            "98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd"
        );
        assert_eq!(put.uri().path(), "/test%24file.text");
    }
    #[test]
    fn s3_path_query_and_utc_semantics() {
        assert_eq!(
            component("/a//../b%2fc/%25/%e6%97%a5+$", true).unwrap(),
            "/a//../b%2Fc/%25/%E6%97%A5%2B%24"
        );
        assert_eq!(
            query("z=+&a=2&a=1&acl&prefix=a%2fb").unwrap(),
            "a=1&a=2&acl=&prefix=a%2Fb&z=%2B"
        );
        assert!(query("X-Amz-%53ignature=forged").is_err());
        assert!(component("/bad%Q1", true).is_err());
        assert_eq!(timestamp(1369353600).unwrap(), "20130524T000000Z");
        assert_eq!(timestamp(0).unwrap(), "19700101T000000Z");
    }
}
