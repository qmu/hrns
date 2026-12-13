//! Isolated command protocol. A configured service never falls back to local exec.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::{
    path::Path,
    sync::atomic::AtomicBool,
    time::{Duration, Instant},
};

const LIMIT: usize = 1024 * 1024;

fn decode_hex(value:&str) -> Result<Vec<u8>> {
    if value.len()>8192 || !value.len().is_multiple_of(2) {bail!("invalid executor output chunk");}
    let mut bytes=Vec::with_capacity(value.len()/2);
    for pair in value.as_bytes().chunks_exact(2) {
        let digit=|b:u8| -> Result<u8> {
            match b {b'0'..=b'9'=>Ok(b-b'0'),b'a'..=b'f'=>Ok(b-b'a'+10),_=>bail!("invalid executor output encoding")}
        };
        bytes.push((digit(pair[0])?<<4)|digit(pair[1])?);
    }
    Ok(bytes)
}

pub fn stdio_complete(argv: Vec<String>, timeout: u64, output_limit: usize,
    cancelled: &AtomicBool) -> Result<Value> {
    let response = crate::stdio_broker::execute(
        &json!({"argv":argv,"timeout_secs":timeout,"output_limit":output_limit}),
        timeout.saturating_add(45),
        cancelled,
    )?;
    validate_result(response, output_limit)
}

pub fn complete(
    socket: &Path,
    argv: Vec<String>,
    timeout: u64,
    output_limit: usize,
    cancelled: &AtomicBool,
) -> Result<Value> {
    complete_inner(socket,argv,timeout,output_limit,cancelled,false,&mut |_,_|Ok(()))
}

pub fn complete_with_output(
    socket: &Path,
    argv: Vec<String>,
    timeout: u64,
    output_limit: usize,
    cancelled: &AtomicBool,
    on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>,
) -> Result<Value> {
    complete_inner(socket,argv,timeout,output_limit,cancelled,true,on_output)
}

fn complete_inner(
    socket: &Path,
    argv: Vec<String>,
    timeout: u64,
    output_limit: usize,
    cancelled: &AtomicBool,
    streaming: bool,
    on_output: &mut dyn FnMut(&str, &[u8]) -> Result<()>,
) -> Result<Value> {
    let deadline = Instant::now() + Duration::from_secs(timeout.saturating_add(45));
    crate::unix_transport::check(cancelled, deadline)?;
    let mut stream =
        crate::unix_transport::connect(socket).context("cannot connect to isolated executor")?;
    let mut request=json!({"argv":argv,"timeout_secs":timeout,"output_limit":output_limit});
    if streaming {request["stream"]=json!(true);}
    let body = serde_json::to_vec(&request)?;
    if body.len() > LIMIT {
        bail!("executor request exceeds limit");
    }
    let mut frame = (body.len() as u32).to_be_bytes().to_vec();
    frame.extend(body);
    crate::unix_transport::write_all(&mut stream, &frame, cancelled, deadline)?;
    let mut observed=0usize;
    loop {
        let mut prefix = [0; 4];
        crate::unix_transport::read_exact(&mut stream, &mut prefix, cancelled, deadline)?;
        let size = u32::from_be_bytes(prefix) as usize;
        if size==0 || size > LIMIT {bail!("executor response exceeds limit");}
        let mut data = vec![0; size];
        crate::unix_transport::read_exact(&mut stream, &mut data, cancelled, deadline)?;
        let value: Value = crate::json_bounds::parse(&data)?;
        if !streaming {return validate_result(value,output_limit);}
        match value["type"].as_str() {
            Some("output") => {
                let channel=value["stream"].as_str().filter(|s|*s=="stdout"||*s=="stderr")
                    .context("invalid executor output channel")?;
                let bytes=decode_hex(value["bytes_hex"].as_str().context("invalid executor output chunk")?)?;
                observed=observed.saturating_add(bytes.len());
                if observed>output_limit.saturating_mul(2) {bail!("executor output stream exceeds limit");}
                on_output(channel,&bytes)?;
            }
            Some("result") => return validate_result(value["result"].clone(),output_limit),
            _ => bail!("invalid executor stream frame"),
        }
    }
}

fn validate_result(mut result: Value, output_limit: usize) -> Result<Value> {
    if result.get("error").is_some_and(|v| !v.is_null()) {
        bail!("isolated executor rejected or failed the request");
    }
    if result["cleanup_confirmed"] != true
        || !result["stdout"].is_string()
        || !result["stderr"].is_string()
        || !result["truncated"].is_boolean()
        || !result["timed_out"].is_boolean()
        || !result
            .get("exit_code")
            .is_some_and(|code| code.is_i64() || (code.is_null() && result["timed_out"] == true))
    {
        bail!("invalid executor result or unconfirmed cleanup");
    }
    for channel in ["stdout", "stderr"] {
        let text = result[channel].as_str().unwrap();
        // A raw-byte limit can expand threefold when invalid UTF-8 is replaced.
        // Accept that bounded wire representation, but bound model-visible UTF-8
        // independently and never present clipped output as a complete check.
        if text.len() > output_limit.saturating_mul(3) {
            bail!("executor output exceeds requested limit");
        }
        if text.len() > output_limit {
            let mut end = output_limit;
            while !text.is_char_boundary(end) {
                end -= 1;
            }
            result[channel] = Value::String(text[..end].to_owned());
            result["truncated"] = Value::Bool(true);
        }
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[cfg(feature = "full")]
    use std::io::{Read, Write};
    #[cfg(feature = "full")]
    use std::os::unix::net::UnixListener;

    fn result(stdout: &str, stderr: &str) -> Value {
        json!({"stdout":stdout,"stderr":stderr,"exit_code":0,
            "timed_out":false,"truncated":false,"cleanup_confirmed":true})
    }

    #[test]
    fn executor_output_is_bounded_per_channel_on_utf8_boundaries() {
        let original = result("abc", "日本");
        let bounded = validate_result(original, 4).unwrap();
        assert_eq!(bounded["stdout"], "abc");
        assert_eq!(bounded["stderr"], "日");
        assert_eq!(bounded["truncated"], true);
        let replacement = validate_result(result("\u{fffd}\u{fffd}", ""), 2).unwrap();
        assert_eq!(replacement["stdout"], "");
        assert_eq!(replacement["truncated"], true);
        assert!(validate_result(result("1234567", ""), 2).is_err());
        assert!(validate_result(result("", "1234567"), 2).is_err());
    }

    #[test]
    fn executor_bounds_preserve_failure_and_cleanup_semantics() {
        let original = result("1234", "1234");
        assert_eq!(validate_result(original.clone(), 4).unwrap(), original);
        for (field, value) in [
            ("cleanup_confirmed", json!(false)),
            ("truncated", json!("false")),
            ("stdout", json!(null)),
            ("exit_code", json!(true)),
            ("error", json!("private diagnostic")),
        ] {
            let mut invalid = original.clone();
            invalid[field] = value;
            assert!(validate_result(invalid, 4).is_err());
        }
        let mut timeout = original;
        timeout["timed_out"] = json!(true);
        timeout["exit_code"] = Value::Null;
        let bounded = validate_result(timeout, 3).unwrap();
        assert_eq!(bounded["timed_out"], true);
        assert_eq!(bounded["exit_code"], Value::Null);
        assert_eq!(bounded["truncated"], true);
    }

    #[test]
    #[cfg(feature = "full")]
    fn native_stream_frames_deliver_exact_bytes_before_a_valid_final_receipt() {
        let directory=crate::supervisor::scoped::Directory::new().unwrap();
        let socket=directory.0.join("executor.sock");
        let listener=UnixListener::bind(&socket).unwrap();
        let server=std::thread::spawn(move || {
            let (mut stream,_)=listener.accept().unwrap();
            let mut prefix=[0u8;4];stream.read_exact(&mut prefix).unwrap();
            let mut body=vec![0;u32::from_be_bytes(prefix) as usize];stream.read_exact(&mut body).unwrap();
            let request:Value=serde_json::from_slice(&body).unwrap();
            assert_eq!(request["stream"],true);
            let send=|stream:&mut std::os::unix::net::UnixStream,value:Value| {
                let bytes=serde_json::to_vec(&value).unwrap();
                stream.write_all(&(bytes.len() as u32).to_be_bytes()).unwrap();
                stream.write_all(&bytes).unwrap();
            };
            send(&mut stream,json!({"type":"output","stream":"stdout","bytes_hex":"e381"}));
            send(&mut stream,json!({"type":"output","stream":"stdout","bytes_hex":"82"}));
            send(&mut stream,json!({"type":"result","result":result("あ","")}));
        });
        let mut preview=Vec::new();
        let response=complete_with_output(&socket,vec!["/bin/true".into()],3,4096,
            &AtomicBool::new(false),&mut |channel,bytes| {
                assert_eq!(channel,"stdout");preview.extend_from_slice(bytes);Ok(())
            }).unwrap();
        server.join().unwrap();
        assert_eq!(preview,"あ".as_bytes());
        assert_eq!(response["stdout"],"あ");
    }
}
