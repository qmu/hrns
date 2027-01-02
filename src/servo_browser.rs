//! Opt-in `servo_browse`: bounded page steps on a locally installed headless Servo shell
//! (Full, `--access full`, `--extensions +servo_browse`, configured `servo.program`).
//! The parent starts the shell with its WebDriver endpoint on a loopback port, runs the
//! steps and always stops the shell. One Servo process per call: no Docker image, no
//! broker, no cookies and no secrets; every field is literal text and the page is
//! untrusted data from the network.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::io::Read;
use std::time::{Duration, Instant};

const SELECTOR_WAIT_MS: u64 = 15_000;
const MAX_REPLY: u64 = 2 * 1024 * 1024;
/// A full report stays well under the shared tool-output bound.
const MAX_REPORT: usize = 192 * 1024;
const STARTUP_WAIT: Duration = Duration::from_secs(20);

/// Checks a `{"steps":[...]}` workflow before any process starts. `allow_local` admits
/// plain http to this machine only (a dev server), as for `web_fetch`.
pub(crate) fn validate_steps(input: &Value, allow_local: bool) -> Result<()> {
    let object = input.as_object().context("servo workflow required")?;
    if object.keys().any(|k| k != "steps") {
        bail!("unknown servo workflow field");
    }
    let steps = input["steps"]
        .as_array()
        .filter(|s| !s.is_empty() && s.len() <= 32)
        .context("one to 32 servo steps required")?;
    for step in steps {
        let fields = step.as_object().context("servo step must be an object")?;
        let op = step["op"].as_str().context("servo step operation required")?;
        let allowed = match op {
            "navigate" => vec!["op", "url"],
            "fill" | "wait" => vec!["op", "selector", "value", "timeout_ms"],
            "click" => vec!["op", "selector", "timeout_ms"],
            "snapshot" => vec!["op", "selector", "max_text_chars", "timeout_ms"],
            _ => bail!("unsupported servo operation"),
        };
        if fields.keys().any(|key| !allowed.contains(&key.as_str())) {
            bail!("unknown servo step field");
        }
        for (key, value) in fields {
            if key == "max_text_chars" {
                if value.as_u64().is_none_or(|n| n > 16000) {
                    bail!("snapshot text limit must be 0..16000");
                }
            } else if key == "timeout_ms" {
                if !value.as_u64().is_some_and(|n| (1..=60_000).contains(&n)) {
                    bail!("servo selector timeout must be 1..60000 ms");
                }
            } else if !value.as_str().is_some_and(|s| {
                (key == "value" || !s.is_empty()) && s.len() <= 4096 && !s.contains('\0')
            }) {
                bail!("servo step fields must be bounded text: {key}");
            }
        }
        // This route has no secret broker: a placeholder would be sent to the page as-is.
        if step["value"].as_str().is_some_and(|v| v.contains("{{")) {
            bail!("servo fields take literal text; {{name}} placeholders need browser_run");
        }
        if op == "snapshot" && step.get("timeout_ms").is_some() && !step["selector"].is_string() {
            bail!("snapshot timeout requires a selector");
        }
        if op == "navigate"
            && !step["url"].as_str().is_some_and(|url| {
                url.starts_with("https://") || (allow_local && crate::mcp_client::local_http(url))
            })
            || matches!(op, "fill" | "wait" | "click") && !step["selector"].is_string()
            || op == "fill" && !step["value"].is_string()
        {
            bail!("servo step missing required fields");
        }
    }
    Ok(())
}

/// The started shell; always stopped, also when a step or the caller fails.
struct Shell {
    child: std::process::Child,
}
impl Drop for Shell {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

struct Driver {
    agent: ureq::Agent,
    base: String,
    deadline: Instant,
}

impl Driver {
    fn check(&self) -> Result<()> {
        if Instant::now() >= self.deadline {
            bail!("servo browse deadline exceeded");
        }
        Ok(())
    }
    fn call(&self, method: &str, path: &str, body: Option<&Value>) -> Result<Value> {
        self.check()?;
        let url = format!("{}{path}", self.base);
        let mut response = match (method, body) {
            ("POST", Some(body)) => self
                .agent
                .post(&url)
                .header("Content-Type", "application/json")
                .send(serde_json::to_string(body)?.as_str()),
            ("DELETE", None) => self.agent.delete(&url).call(),
            _ => unreachable!(),
        }
        .map_err(|e| err!("servo webdriver transport failed: {e}"))?;
        let status = response.status().as_u16();
        let mut bytes = Vec::new();
        response.body_mut().as_reader().take(MAX_REPLY).read_to_end(&mut bytes)?;
        let frame: Value = serde_json::from_slice(&bytes)
            .map_err(|_| err!("servo webdriver returned a malformed frame"))?;
        if status != 200 {
            let kind = frame["value"]["error"].as_str().unwrap_or("unknown error");
            bail!("servo webdriver step failed: {kind}");
        }
        Ok(frame["value"].clone())
    }
    /// `expression` as a WebDriver synchronous script returning its value.
    fn evaluate(&self, session: &str, expression: &str) -> Result<Value> {
        self.call(
            "POST",
            &format!("/session/{session}/execute/sync"),
            Some(&json!({"script": format!("return {expression};"), "args": []})),
        )
    }
    /// Polls a read-only expression until true, within the step deadline.
    fn wait(&self, session: &str, expression: &str, step_deadline: Option<Instant>) -> Result<()> {
        loop {
            self.check()?;
            if self.evaluate(session, expression)? == true {
                return Ok(());
            }
            if step_deadline.is_some_and(|deadline| Instant::now() >= deadline) {
                bail!("servo selector not found before step timeout");
            }
            std::thread::sleep(Duration::from_millis(25));
        }
    }
    fn wait_selector(&self, session: &str, expression: &str, step: &Value) -> Result<()> {
        let timeout_ms = step["timeout_ms"].as_u64().unwrap_or(SELECTOR_WAIT_MS);
        self.wait(session, expression, Some(Instant::now() + Duration::from_millis(timeout_ms)))
    }
}

fn run_steps(driver: &Driver, session: &str, steps: &[Value], report: &mut Vec<Value>) -> Result<()> {
    for (index, step) in steps.iter().enumerate() {
        let selector = serde_json::to_string(step.get("selector").unwrap_or(&Value::Null))?;
        let element = format!("document.querySelector({selector})");
        let value = serde_json::to_string(step.get("value").unwrap_or(&Value::Null))?;
        let result = match step["op"].as_str().unwrap() {
            "navigate" => {
                driver.call(
                    "POST",
                    &format!("/session/{session}/url"),
                    Some(&json!({"url": step["url"]})),
                )?;
                driver.wait(session, "document.readyState==='complete'", None)?;
                json!({"navigated": true})
            }
            "wait" => {
                let condition = if step.get("value").is_some() {
                    format!("!!({element}) && ({element}).textContent.includes({value})")
                } else {
                    format!("!!({element})")
                };
                driver.wait_selector(session, &condition, step)?;
                json!({"observed": true})
            }
            "fill" => {
                driver.wait_selector(session, &format!("!!({element})"), step)?;
                let updated = driver.evaluate(session, &format!("(()=>{{const e={element};e.value={value};e.dispatchEvent(new Event('input',{{bubbles:true}}));e.dispatchEvent(new Event('change',{{bubbles:true}}));return e.value==={value};}})()"))?;
                if updated != true {
                    bail!("servo field did not retain requested value");
                }
                json!({"filled": true})
            }
            "click" => {
                driver.wait_selector(session, &format!("!!({element})"), step)?;
                driver.evaluate(session, &format!("(()=>{{({element}).click();return true;}})()"))?;
                json!({"clicked": true})
            }
            "snapshot" => {
                if step.get("selector").is_some() {
                    driver.wait_selector(session, &format!("!!({element})"), step)?;
                }
                let limit = step["max_text_chars"].as_u64().unwrap_or(16000);
                driver.evaluate(session, &format!(r#"(()=>{{
                    const selector={selector},root=selector===null?document:document.querySelector(selector);
                    if(!root) throw new Error('snapshot scope disappeared');
                    const allText=((selector===null?document.body:root)?.innerText||'');
                    let text=allText.slice(0,{limit});
                    const last=text.charCodeAt(text.length-1);
                    if(last>=0xD800&&last<=0xDBFF) text=text.slice(0,-1);
                    const pick=q=>{{const list=root.querySelectorAll(q),items=[];
                        if(root.matches&&root.matches(q)) items.push(root);
                        const count=list.length+items.length;
                        for(let i=0;i<list.length&&items.length<32;i++) items.push(list[i]);
                        return {{items,truncated:count>32}};}};
                    const links=pick('a[href]'),inputs=pick('input,select,textarea'),buttons=pick('button,[role=button]');
                    return {{url:location.href,title:document.title,scope:selector,text,text_truncated:text.length<allText.length,
                        links:links.items.map(a=>({{text:a.textContent.slice(0,256),href:a.href.slice(0,512)}})),links_truncated:links.truncated,
                        inputs:inputs.items.map(e=>({{id:e.id,name:e.name,type:e.type}})),inputs_truncated:inputs.truncated,
                        buttons:buttons.items.map(e=>({{id:e.id||'',name:e.name||'',type:e.type||'',text:(e.textContent||'').slice(0,128)}})),buttons_truncated:buttons.truncated}};
                }})()"#))?
            }
            _ => unreachable!(),
        };
        report.push(json!({"index": index, "op": step["op"], "result": result}));
        if serde_json::to_string(&report)?.len() > MAX_REPORT {
            bail!("servo report exceeds bound; lower max_text_chars or split the steps");
        }
    }
    Ok(())
}

fn wait_ready(shell: &mut Shell, port: u16, deadline: Instant) -> Result<()> {
    let address = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    loop {
        if let Some(status) = shell.child.try_wait()? {
            bail!("servo shell exited during startup: {status}");
        }
        if std::net::TcpStream::connect_timeout(&address, Duration::from_millis(250)).is_ok() {
            return Ok(());
        }
        if Instant::now() >= deadline {
            bail!("servo shell webdriver endpoint did not open");
        }
        std::thread::sleep(Duration::from_millis(25));
    }
}

/// Runs validated steps against the WebDriver endpoint at `base` within `deadline`.
fn browse_at(base: String, deadline: Instant, steps: &[Value]) -> Value {
    let driver = Driver {
        agent: ureq::Agent::config_builder()
            .timeout_global(Some(deadline.saturating_duration_since(Instant::now())))
            .http_status_as_error(false)
            .max_redirects(0)
            .build()
            .new_agent(),
        base,
        deadline,
    };
    let mut report = Vec::new();
    let outcome = driver
        .call("POST", "/session", Some(&json!({"capabilities": {"alwaysMatch": {}}})))
        .and_then(|opened| {
            let session = opened["sessionId"]
                .as_str()
                .context("servo webdriver session missing")?
                .to_owned();
            let steps = run_steps(&driver, &session, steps, &mut report);
            let _ = driver.call("DELETE", &format!("/session/{session}"), None);
            steps
        });
    let error = outcome.as_ref().err().map(|e| e.to_string()).unwrap_or_default();
    json!({"status": if outcome.is_ok() {"completed"} else {"failed"},
        "steps": report,
        "stopped_at": if outcome.is_err() {json!(report.len())} else {Value::Null},
        "error": error})
}

/// Starts `program` headless with a loopback WebDriver port, runs the workflow and
/// stops the shell. The report lists completed steps and the stopped index on failure.
pub(crate) fn browse(program: &str, input: &Value, timeout: Duration, allow_local: bool) -> Result<Value> {
    validate_steps(input, allow_local)?;
    let deadline = Instant::now() + timeout;
    // The port is reserved, released and named to the shell; a raced port fails the
    // startup probe or the session open rather than reaching another local service.
    let port = std::net::TcpListener::bind("127.0.0.1:0")?.local_addr()?.port();
    let mut shell = Shell {
        child: std::process::Command::new(program)
            .args(["--headless", &format!("--webdriver={port}"), "about:blank"])
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null())
            .spawn()
            .map_err(|e| err!("servo shell did not start: {program}: {e}"))?,
    };
    wait_ready(&mut shell, port, deadline.min(Instant::now() + STARTUP_WAIT))?;
    Ok(browse_at(format!("http://127.0.0.1:{port}"), deadline, input["steps"].as_array().unwrap()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn steps_are_validated_before_any_process_starts() {
        let valid = json!({"steps":[
            {"op":"navigate","url":"https://example.test/"},
            {"op":"wait","selector":"#main","value":"ready","timeout_ms":100},
            {"op":"fill","selector":"#q","value":"term"},
            {"op":"click","selector":"#go"},
            {"op":"snapshot","selector":"#results","max_text_chars":1200,"timeout_ms":1000}]});
        assert!(validate_steps(&valid, false).is_ok());
        assert!(validate_steps(&json!({"steps":[{"op":"navigate","url":"http://127.0.0.1:8000/"}]}), true).is_ok());
        for (workflow, local) in [
            (json!({}), false),
            (json!({"steps":[]}), false),
            (json!({"steps":[{"op":"download","selector":"a","save_as":"x"}]}), false),
            (json!({"steps":[{"op":"navigate","url":"http://example.test/"}]}), false),
            (json!({"steps":[{"op":"navigate","url":"http://127.0.0.1:8000/"}]}), false),
            (json!({"steps":[{"op":"navigate","url":"http://localhost.evil.test/"}]}), true),
            (json!({"steps":[{"op":"fill","selector":"#p","value":"{{password}}"}]}), false),
            (json!({"steps":[{"op":"fill","selector":"#p"}]}), false),
            (json!({"steps":[{"op":"click"}]}), false),
            (json!({"steps":[{"op":"snapshot","timeout_ms":5}]}), false),
            (json!({"steps":[{"op":"snapshot","max_text_chars":16001}]}), false),
            (json!({"steps":[{"op":"wait","selector":"#x","timeout_ms":0}]}), false),
            (json!({"steps":[{"op":"wait","selector":""}]}), false),
            (json!({"steps":[{"op":"click","selector":"#x","url":"https://a.test/"}]}), false),
            (json!({"action":"portal","steps":[{"op":"click","selector":"#x"}]}), false),
        ] {
            assert!(validate_steps(&workflow, local).is_err(), "{workflow}");
        }
        let many: Vec<Value> = (0..33).map(|_| json!({"op":"snapshot"})).collect();
        assert!(validate_steps(&json!({"steps": many}), false).is_err());
    }

    /// A minimal scripted WebDriver endpoint; each response closes its connection.
    fn fake_webdriver(fail_execute: bool) -> u16 {
        let server = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let port = server.local_addr().unwrap().port();
        std::thread::spawn(move || {
            for socket in server.incoming() {
                let Ok(mut socket) = socket else { break };
                let mut bytes = Vec::new();
                let mut chunk = [0u8; 4096];
                let (mut head_end, mut body_len) = (None, 0usize);
                loop {
                    let Ok(n) = std::io::Read::read(&mut socket, &mut chunk) else { break };
                    if n == 0 { break; }
                    bytes.extend_from_slice(&chunk[..n]);
                    if head_end.is_none()
                        && let Some(end) = bytes.windows(4).position(|w| w == b"\r\n\r\n") {
                        head_end = Some(end + 4);
                        let head = String::from_utf8_lossy(&bytes[..end]).to_ascii_lowercase();
                        body_len = head.split("content-length:").nth(1)
                            .and_then(|v| v.split_whitespace().next())
                            .and_then(|v| v.parse().ok()).unwrap_or(0);
                    }
                    if head_end.is_some_and(|end| bytes.len() >= end + body_len) { break; }
                }
                let request = String::from_utf8_lossy(&bytes).into_owned();
                let (status, value) = if request.starts_with("POST /session/fixture/execute/sync") {
                    if fail_execute {
                        ("500 Internal Server Error", json!({"error":"javascript error","message":"boom"}))
                    } else if request.contains("querySelectorAll") {
                        (
                            "200 OK",
                            json!({"url":"https://example.test/","title":"Fixture","scope":Value::Null,
                                "text":"fixture page","text_truncated":false,
                                "links":[],"links_truncated":false,"inputs":[],"inputs_truncated":false,
                                "buttons":[],"buttons_truncated":false}),
                        )
                    } else {
                        ("200 OK", json!(true))
                    }
                } else if request.starts_with("POST /session") && !request.contains("/url") {
                    ("200 OK", json!({"sessionId":"fixture","capabilities":{}}))
                } else {
                    ("200 OK", Value::Null)
                };
                let body = json!({"value": value}).to_string();
                let reply = format!(
                    "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
                let _ = std::io::Write::write_all(&mut socket, reply.as_bytes());
            }
        });
        port
    }

    #[test]
    fn scripted_webdriver_run_reports_completed_steps() {
        let port = fake_webdriver(false);
        let steps = json!([
            {"op":"navigate","url":"https://example.test/"},
            {"op":"wait","selector":"#main"},
            {"op":"snapshot"}]);
        let report = browse_at(
            format!("http://127.0.0.1:{port}"),
            Instant::now() + Duration::from_secs(10),
            steps.as_array().unwrap(),
        );
        assert_eq!(report["status"], "completed", "{report}");
        assert_eq!(report["stopped_at"], Value::Null);
        assert_eq!(report["steps"].as_array().unwrap().len(), 3);
        assert_eq!(report["steps"][2]["result"]["text"], "fixture page");
    }

    #[test]
    fn scripted_webdriver_failure_reports_bounded_kind_and_stop_index() {
        let port = fake_webdriver(true);
        let steps = json!([{"op":"navigate","url":"https://example.test/"}]);
        let report = browse_at(
            format!("http://127.0.0.1:{port}"),
            Instant::now() + Duration::from_secs(10),
            steps.as_array().unwrap(),
        );
        assert_eq!(report["status"], "failed");
        assert_eq!(report["stopped_at"], 0);
        assert_eq!(report["error"], "servo webdriver step failed: javascript error");
    }

    #[test]
    fn missing_or_exiting_shell_fails_without_hanging() {
        let workflow = json!({"steps":[{"op":"snapshot"}]});
        let missing = browse("/nonexistent/hrns-servo-shell", &workflow, Duration::from_secs(5), false)
            .unwrap_err()
            .to_string();
        assert!(missing.contains("servo shell did not start"), "{missing}");
        // /bin/sh rejects the browser flags and exits before the endpoint opens.
        let exited = browse("/bin/sh", &workflow, Duration::from_secs(5), false)
            .unwrap_err()
            .to_string();
        assert!(exited.contains("servo shell exited during startup"), "{exited}");
    }
}
