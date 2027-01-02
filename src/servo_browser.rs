//! Opt-in `servo_browse`: bounded page steps on a locally installed headless Servo shell
//! (Full, `--access full`, `--extensions +servo_browse`, configured `servo.program`).
//! The parent starts the shell with its WebDriver endpoint on a loopback port, runs the
//! steps and always stops the shell. One Servo process per call: no Docker image, no
//! broker or shared browser profile. Every field is literal text and the page is
//! untrusted data from the network.
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::io::Read;
use std::time::{Duration, Instant};

const SELECTOR_WAIT_MS: u64 = 15_000;
const MAX_REPLY: u64 = 2 * 1024 * 1024;
/// Bound the workflow independently of any lower per-run output limit.
const MAX_REPORT: usize = 192 * 1024;
const STARTUP_WAIT: Duration = Duration::from_secs(20);

fn navigation_allowed(url: &str, allow_local: bool) -> bool {
    let Ok(uri) = url.parse::<ureq::http::Uri>() else {
        return false;
    };
    let Some(authority) = uri.authority() else {
        return false;
    };
    !authority.as_str().contains('@')
        && !authority.host().is_empty()
        && !url.contains('\\')
        && (url.starts_with("https://") || (allow_local && crate::mcp_client::local_http(url)))
}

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
        let op = step["op"]
            .as_str()
            .context("servo step operation required")?;
        let allowed: &[&str] = match op {
            "navigate" => &["op", "url"],
            "fill" | "wait" => &["op", "selector", "value", "timeout_ms"],
            "click" => &["op", "selector", "timeout_ms"],
            "snapshot" => &["op", "selector", "max_text_chars", "timeout_ms"],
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
        if fields
            .values()
            .any(|v| v.as_str().is_some_and(|s| s.contains("{{")))
        {
            bail!("servo fields take literal text; {{name}} placeholders need browser_run");
        }
        if op == "snapshot" && step.get("timeout_ms").is_some() && !step["selector"].is_string() {
            bail!("snapshot timeout requires a selector");
        }
        if op == "navigate"
            && !step["url"]
                .as_str()
                .is_some_and(|url| navigation_allowed(url, allow_local))
        {
            bail!(
                "servo navigation needs an HTTPS URL without credentials or an enabled local HTTP URL"
            );
        }
        if matches!(op, "fill" | "wait" | "click") && !step["selector"].is_string()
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
        let remaining = Some(self.deadline.saturating_duration_since(Instant::now()));
        let url = format!("{}{path}", self.base);
        let mut response = match (method, body) {
            ("POST", Some(body)) => self
                .agent
                .post(&url)
                .config()
                .timeout_global(remaining)
                .build()
                .header("Content-Type", "application/json")
                .send(serde_json::to_string(body)?.as_str()),
            ("DELETE", None) => self
                .agent
                .delete(&url)
                .config()
                .timeout_global(remaining)
                .build()
                .call(),
            _ => unreachable!(),
        }
        .map_err(|e| err!("servo webdriver transport failed: {e}"))?;
        let status = response.status().as_u16();
        let mut bytes = Vec::new();
        response
            .body_mut()
            .as_reader()
            .take(MAX_REPLY + 1)
            .read_to_end(&mut bytes)?;
        self.check()?;
        if bytes.len() as u64 > MAX_REPLY {
            bail!("servo webdriver reply too large");
        }
        let mut frame: Value = serde_json::from_slice(&bytes)
            .map_err(|_| err!("servo webdriver returned a malformed frame"))?;
        if status != 200 {
            let kind = frame["value"]["error"]
                .as_str()
                .filter(|s| s.len() <= 80 && s.bytes().all(|b| b.is_ascii_lowercase() || b == b' '))
                .unwrap_or("unknown error");
            bail!("servo webdriver step failed: {kind}");
        }
        Ok(frame
            .get_mut("value")
            .context("servo webdriver value missing")?
            .take())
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
    fn wait(&self, session: &str, expression: &str) -> Result<()> {
        loop {
            self.check()?;
            if self.evaluate(session, expression)? == true {
                return Ok(());
            }
            std::thread::sleep(
                Duration::from_millis(25)
                    .min(self.deadline.saturating_duration_since(Instant::now())),
            );
        }
    }
    fn wait_selector(&self, session: &str, expression: &str, step: &Value) -> Result<()> {
        let timeout_ms = step["timeout_ms"].as_u64().unwrap_or(SELECTOR_WAIT_MS);
        let deadline = self
            .deadline
            .min(Instant::now() + Duration::from_millis(timeout_ms));
        let step_driver = Driver {
            agent: self.agent.clone(),
            base: self.base.clone(),
            deadline,
        };
        step_driver.wait(session, expression).map_err(|e| {
            if Instant::now() >= deadline {
                err!("servo selector timeout")
            } else {
                e
            }
        })
    }
}

fn run_steps(
    driver: &Driver,
    session: &str,
    steps: &[Value],
    report: &mut Vec<Value>,
) -> Result<()> {
    // Leave room for the status, stopped index and bounded error. Count each row once.
    let mut remaining = MAX_REPORT - 1024;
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
                driver.wait(session, "document.readyState==='complete'")?;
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
                let updated = driver.evaluate(session, &format!(r#"(()=>{{
                    const e={element};
                    if(!e || !e.matches('input,textarea,select') || e.type==='file' || e.disabled || e.readOnly) return false;
                    e.value={value};
                    e.dispatchEvent(new Event('input',{{bubbles:true}}));
                    e.dispatchEvent(new Event('change',{{bubbles:true}}));
                    return e.value==={value};
                }})()"#))?;
                if updated != true {
                    bail!("servo field did not retain requested value");
                }
                json!({"filled": true})
            }
            "click" => {
                driver.wait_selector(session, &format!("!!({element})"), step)?;
                if driver.evaluate(session, &format!("(()=>{{const e={element};if(!e || e.disabled)return false;e.click();return true;}})()"))? != true {
                    bail!("servo click was not confirmed");
                }
                json!({"clicked": true})
            }
            "snapshot" => {
                if step.get("selector").is_some() {
                    driver.wait_selector(session, &format!("!!({element})"), step)?;
                }
                let limit = step["max_text_chars"].as_u64().unwrap_or(16000);
                let snapshot = driver.evaluate(session, &format!(r#"(()=>{{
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
                }})()"#))?;
                if !snapshot["text"]
                    .as_str()
                    .is_some_and(|s| s.encode_utf16().count() <= limit as usize)
                    || !snapshot["url"].is_string()
                    || ["links", "inputs", "buttons"]
                        .iter()
                        .any(|k| !snapshot[*k].as_array().is_some_and(|v| v.len() <= 32))
                {
                    bail!("servo webdriver returned an invalid snapshot");
                }
                snapshot
            }
            _ => unreachable!(),
        };
        let mut row = json!({"index": index, "op": step["op"]});
        row["result"] = result;
        remaining = remaining
            .checked_sub(serde_json::to_vec(&row)?.len() + 1)
            .context("servo report exceeds bound; lower max_text_chars or split the steps")?;
        report.push(row);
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
            .proxy(None)
            .http_status_as_error(false)
            .max_redirects(0)
            .build()
            .new_agent(),
        base,
        deadline,
    };
    let mut report = Vec::new();
    let outcome = driver
        .call(
            "POST",
            "/session",
            Some(&json!({"capabilities": {"alwaysMatch": {}}})),
        )
        .and_then(|opened| {
            let session = opened["sessionId"]
                .as_str()
                .filter(|id| {
                    !id.is_empty()
                        && id.len() <= 128
                        && id
                            .bytes()
                            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
                })
                .context("servo webdriver session missing")?
                .to_owned();
            let steps = run_steps(&driver, &session, steps, &mut report);
            let _ = driver.call("DELETE", &format!("/session/{session}"), None);
            steps
        });
    let error: String = outcome
        .as_ref()
        .err()
        .map(|e| e.to_string().chars().take(150).collect())
        .unwrap_or_default();
    let stopped_at = if outcome.is_err() {
        Some(report.len())
    } else {
        None
    };
    let mut summary = json!({"status": if outcome.is_ok() {"completed"} else {"failed"},
        "stopped_at": stopped_at, "error": error});
    summary["steps"] = Value::Array(report);
    summary
}

/// Starts `program` headless with a loopback WebDriver port, runs the workflow and
/// stops the shell. The report lists completed steps and the stopped index on failure.
pub(crate) fn browse(
    program: &str,
    input: &Value,
    timeout: Duration,
    allow_local: bool,
) -> Result<Value> {
    validate_steps(input, allow_local)?;
    let deadline = Instant::now() + timeout;
    // Servo accepts a port number, not an inherited listener. Use only on a trusted host.
    let port = std::net::TcpListener::bind("127.0.0.1:0")?
        .local_addr()?
        .port();
    let profile = crate::task_sandbox::Temporary::new()?;
    let mut shell = Shell {
        child: std::process::Command::new(program)
            .env_clear()
            .env("HOME", profile.path())
            .env("TMPDIR", profile.path())
            .env("XDG_RUNTIME_DIR", profile.path())
            .current_dir(profile.path())
            .args(["--headless", &format!("--webdriver={port}"), "about:blank"])
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null())
            .spawn()
            .map_err(|e| err!("servo shell did not start: {program}: {e}"))?,
    };
    wait_ready(
        &mut shell,
        port,
        deadline.min(Instant::now() + STARTUP_WAIT),
    )?;
    Ok(browse_at(
        format!("http://127.0.0.1:{port}"),
        deadline,
        input["steps"].as_array().unwrap(),
    ))
}

#[cfg(test)]
mod tests;
