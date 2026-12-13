//! Content-free sizes of the actual serialized HTTP body, not token estimates.
use crate::error::{Context,Result};
use serde_json::Value;
use std::collections::BTreeMap;
use std::io::Write;

#[derive(Clone,serde::Serialize)]
pub(crate) struct Layout {
    stage: &'static str,
    route: &'static str,
    payload_encoding: &'static str,
    serialized_payload_bytes: usize,
    serialized_payload_sha256: String,
    canonical_json_bytes: u64,
    canonical_components_bytes: BTreeMap<&'static str,u64>,
    tools_count: Option<usize>,
    messages_count: Option<usize>,
    input_count: Option<usize>,
}

#[derive(Default)]
struct Counter(u64);
impl Write for Counter {
    fn write(&mut self, bytes:&[u8])->std::io::Result<usize> {
        self.0=self.0.checked_add(bytes.len() as u64)
            .ok_or_else(||std::io::Error::other("input layout size overflow"))?;
        Ok(bytes.len())
    }
    fn flush(&mut self)->std::io::Result<()> {Ok(())}
}
fn size(value:&Value)->Result<u64> {
    let mut out=Counter::default();serde_json::to_writer(&mut out,value)?;Ok(out.0)
}
fn items(body:&Value,key:&str)->Option<usize> {
    match body.get(key) {None=>Some(0),Some(value)=>value.as_array().map(Vec::len)}
}

pub(super) fn measure(body:&Value,serialized:&[u8],route:&'static str,original:bool)->Result<Layout> {
    let canonical=if original {size(body)?} else {serialized.len() as u64};
    let mut components=BTreeMap::new();let mut selected=0_u64;
    for key in ["tools","system","instructions","messages","input"] {
        let bytes=body.get(key).map(size).transpose()?.unwrap_or(0);
        selected=selected.checked_add(bytes).context("input layout size overflow")?;
        components.insert(key,bytes);
    }
    components.insert("framing_and_other",canonical.checked_sub(selected).context("invalid input layout size")?);
    let digest=aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256,serialized);
    Ok(Layout {stage:"serialized_before_transport_not_delivery",route,
        payload_encoding:if original {"original_json_v1"} else {"serde_json_compact_v1"},
        serialized_payload_bytes:serialized.len(),serialized_payload_sha256:digest.as_ref().iter().map(|b|format!("{b:02x}")).collect(),
        canonical_json_bytes:canonical,canonical_components_bytes:components,
        tools_count:items(body,"tools"),messages_count:items(body,"messages"),input_count:items(body,"input")})
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn unicode_escaping_and_framing_partition_without_copying_content() {
        let body=json!({"system":"雪\n\"private-marker","tools":[{"name":"private-tool"}],
            "messages":[{"role":"user","content":"private-content"}],"unknown-private-key":"private-value"});
        let encoded=serde_json::to_vec(&body).unwrap();let layout=measure(&body,&encoded,"anthropic_messages",false).unwrap();
        assert_eq!(layout.canonical_components_bytes.values().sum::<u64>(),encoded.len() as u64);
        assert_eq!(layout.canonical_components_bytes["system"],serde_json::to_vec(&body["system"]).unwrap().len() as u64);
        assert_eq!(layout.tools_count,Some(1));assert_eq!(layout.messages_count,Some(1));assert_eq!(layout.input_count,Some(0));
        let receipt=serde_json::to_string(&layout).unwrap();assert!(!receipt.contains("private"));assert!(!receipt.contains("雪"));
        assert!(receipt.len()<2048);
    }
    #[test]
    fn original_transport_bytes_are_distinct_from_canonical_component_sizes() {
        let encoded=b"{  \"system\":\"\\u96ea\", \"messages\": [], \"tools\": [] }";
        let body:Value=serde_json::from_slice(encoded).unwrap();let layout=measure(&body,encoded,"native_messages_passthrough",true).unwrap();
        assert_eq!(layout.serialized_payload_bytes,encoded.len());
        assert_eq!(layout.canonical_json_bytes,serde_json::to_vec(&body).unwrap().len() as u64);
        assert_ne!(layout.canonical_json_bytes,encoded.len() as u64);
        assert_eq!(layout.canonical_components_bytes.values().sum::<u64>(),layout.canonical_json_bytes);
        assert_ne!(layout.serialized_payload_sha256,measure(&body,&serde_json::to_vec(&body).unwrap(),"native_messages_passthrough",false).unwrap().serialized_payload_sha256);
    }
    #[test]
    fn missing_and_nonarray_counts_do_not_masquerade_as_each_other() {
        let body=json!({"tools":null,"input":"text","messages":[]});
        let layout=measure(&body,&serde_json::to_vec(&body).unwrap(),"responses",false).unwrap();
        assert_eq!(layout.tools_count,None);assert_eq!(layout.input_count,None);assert_eq!(layout.messages_count,Some(0));
    }
}
