//! Bounded computer actions on the existing intercepted DevTools session.
use super::*;
use crate::{
    computer_evidence::{LOG_LIMIT, PNG_SIGNATURE, RUN_LIMIT, StepImages},
    config::Config,
    confined::Confined,
};

enum Event {
    Input(&'static str, Value),
    Wait(u64),
    /// The model used the address bar (Ctrl+L, a URL, Enter). The page receives no
    /// such keys, so the parent navigates; the origin allowlist applies as usual.
    Navigate(String),
}

fn events(actions: &Value, width: u64, height: u64, address: &mut Option<String>) -> Result<Vec<Event>> {
    let actions = actions
        .as_array()
        .filter(|a| !a.is_empty() && a.len() <= 16)
        .context("expected 1..16 computer actions")?;
    let mut events = Vec::new();
    let point = |v: &Value| -> Result<(u64, u64)> {
        Ok((
            v["x"]
                .as_u64()
                .filter(|x| *x < width)
                .context("x outside viewport")?,
            v["y"]
                .as_u64()
                .filter(|y| *y < height)
                .context("y outside viewport")?,
        ))
    };
    for a in actions {
        let kind = a["type"].as_str().context("missing action type")?;
        let fields: &[&str] = match kind {
            // The provider's pointer actions may carry an optional `keys` list of
            // held modifiers; an empty one is accepted, a non-empty one refused below.
            "click" | "double_click" => &["x", "y", "button", "keys"],
            "move" => &["x", "y", "keys"],
            "scroll" => &["x", "y", "scroll_x", "scroll_y", "keys"],
            "drag" => &["path", "keys"],
            "wait" => &["ms"],
            "type" => &["text"],
            "keypress" => &["keys"],
            "screenshot" => &[],
            _ => bail!("unsupported computer action"),
        };
        if a.as_object()
            .context("invalid action")?
            .keys()
            .any(|k| k != "type" && !fields.contains(&k.as_str()))
        {
            bail!("unknown computer action parameter");
        }
        if kind != "keypress"
            && a.get("keys").is_some_and(|k| !k.is_null() && k.as_array().is_none_or(|v| !v.is_empty()))
        {
            bail!("modifier keys are not supported");
        }
        let mouse = |t, x, y, button, count, buttons| {
            Event::Input(
                "Input.dispatchMouseEvent",
                json!({"type":t,"x":x,"y":y,"button":button,"clickCount":count,"buttons":buttons}),
            )
        };
        match kind {
            "screenshot" => (),
            "type" => {
                let text = a["text"]
                    .as_str()
                    .filter(|s| s.len() <= 4096 && !s.contains("{{"))
                    .context("invalid typed text")?;
                if let Some(entry) = address.as_mut() {
                    if entry.len() + text.len() > 2048 { bail!("address bar entry is too long"); }
                    entry.push_str(text);
                    continue;
                }
                events.push(Event::Input("Input.insertText", json!({"text":text})));
            }
            "wait" => {
                let ms = match a.get("ms") {
                    None => 1000,
                    Some(v) => v.as_u64().filter(|v| *v <= 5000).context("invalid wait")?,
                };
                events.push(Event::Wait(ms));
            }
            "move" | "click" | "double_click" => {
                if kind != "move" { *address = None; }
                let (x, y) = point(a)?;
                if kind == "move" {
                    events.push(mouse("mouseMoved", x, y, "none", 0, 0));
                    continue;
                }
                let (button, mask) = match a.get("button").map(Value::as_str) {
                    None | Some(Some("left")) => ("left", 1),
                    Some(Some("right")) => ("right", 2),
                    Some(Some("middle")) => ("middle", 4),
                    _ => bail!("unsupported mouse button"),
                };
                for count in 1..=if kind == "double_click" { 2 } else { 1 } {
                    events.push(mouse("mousePressed", x, y, button, count, mask));
                    events.push(mouse("mouseReleased", x, y, button, count, 0));
                }
            }
            "drag" => {
                let path = a["path"]
                    .as_array()
                    .filter(|p| (2..=64).contains(&p.len()))
                    .context("invalid drag path")?;
                let (mut x, mut y) = point(&path[0])?;
                events.push(mouse("mousePressed", x, y, "left", 1, 1));
                for p in &path[1..] {
                    (x, y) = point(p)?;
                    events.push(mouse("mouseMoved", x, y, "left", 0, 1));
                }
                events.push(mouse("mouseReleased", x, y, "left", 1, 0));
            }
            "scroll" => {
                let (x, y) = point(a)?;
                let delta = |k: &str| {
                    a[k].as_i64()
                        .filter(|n| (-4096..=4096).contains(n))
                        .context("invalid scroll delta")
                };
                events.push(Event::Input("Input.dispatchMouseEvent",json!({"type":"mouseWheel","x":x,"y":y,"deltaX":delta("scroll_x")?,"deltaY":delta("scroll_y")?})));
            }
            "keypress" => {
                // One main key, optionally held with modifiers (the provider sends
                // e.g. ["Ctrl","End"]). Names arrive in several spellings. Key events
                // reach the page only, so browser-level shortcuts do not apply.
                let keys = a["keys"]
                    .as_array()
                    .filter(|v| (1..=4).contains(&v.len()))
                    .context("expected one key with up to three modifiers")?;
                let mut modifiers = 0u64;
                let mut main = None;
                let mut typed = None;
                for value in keys {
                    let raw = value.as_str().context("invalid key")?;
                    let name = raw.to_ascii_uppercase();
                    let bit = match name.as_str() {
                        "ALT" | "OPTION" => 1,
                        "CTRL" | "CONTROL" => 2,
                        "META" | "CMD" | "COMMAND" | "SUPER" | "WIN" => 4,
                        "SHIFT" => 8,
                        _ => 0,
                    };
                    if bit != 0 {
                        if modifiers & bit != 0 { bail!("repeated modifier key"); }
                        modifiers |= bit;
                    } else if main.replace(name).is_some() {
                        bail!("expected one key with up to three modifiers");
                    } else {
                        typed = Some(raw);
                    }
                }
                let name = main.context("keypress has no main key")?;
                if name == "L" && (modifiers == 2 || modifiers == 4) {
                    *address = Some(String::new());
                    continue;
                }
                if let Some(entry) = address.as_mut() {
                    match (name.as_str(), modifiers) {
                        ("ENTER" | "RETURN", 0) => {
                            let url = entry.trim().to_owned();
                            *address = None;
                            if !url.starts_with("https://") || url.len() > 2048
                                || url.chars().any(|c| c.is_control() || c.is_whitespace())
                            {
                                bail!("address bar entry is not an https URL");
                            }
                            events.push(Event::Navigate(url));
                            continue;
                        }
                        ("A", 2 | 4) => { entry.clear(); continue; }
                        ("BACKSPACE", 0) => { entry.pop(); continue; }
                        _ => *address = None,
                    }
                }
                // A single printable character pressed alone or with Shift is typing
                // (gpt-6.2-sol entered a number as keypress ["4"], ["2"] on 2026-11-25).
                if let Some(character) = typed.filter(|raw| raw.chars().count() == 1
                    && raw.chars().all(|c| !c.is_control()) && *raw != " " && modifiers & 7 == 0)
                {
                    let text = if modifiers & 8 != 0 { character.to_uppercase() } else { character.to_owned() };
                    events.push(Event::Input("Input.insertText", json!({"text":text})));
                    continue;
                }
                let (key, code, vk, text) = match name.as_str() {
                    "ENTER" | "RETURN" => ("Enter", "Enter", 13, Some("\r")),
                    "TAB" => ("Tab", "Tab", 9, None),
                    "ESC" | "ESCAPE" => ("Escape", "Escape", 27, None),
                    "ARROWUP" | "UP" => ("ArrowUp", "ArrowUp", 38, None),
                    "ARROWDOWN" | "DOWN" => ("ArrowDown", "ArrowDown", 40, None),
                    "ARROWLEFT" | "LEFT" => ("ArrowLeft", "ArrowLeft", 37, None),
                    "ARROWRIGHT" | "RIGHT" => ("ArrowRight", "ArrowRight", 39, None),
                    "BACKSPACE" => ("Backspace", "Backspace", 8, None),
                    "DELETE" => ("Delete", "Delete", 46, None),
                    "HOME" => ("Home", "Home", 36, None),
                    "END" => ("End", "End", 35, None),
                    "PAGEUP" => ("PageUp", "PageUp", 33, None),
                    "PAGEDOWN" => ("PageDown", "PageDown", 34, None),
                    "SPACE" => (" ", "Space", 32, Some(" ")),
                    // Select all, to replace a field's text. Other letter shortcuts
                    // (paste, save, print, new window) stay refused.
                    "A" if modifiers == 2 || modifiers == 4 => ("a", "KeyA", 65, None),
                    _ => bail!("unsupported keypress"),
                };
                let mut down = json!({"type":if text.is_some() && modifiers & 7 == 0 {"keyDown"} else {"rawKeyDown"},
                    "key":key,"code":code,"windowsVirtualKeyCode":vk,"modifiers":modifiers});
                if let Some(text) = text.filter(|_| modifiers & 7 == 0) { down["text"] = json!(text); }
                if name == "A" { down["commands"] = json!(["selectAll"]); }
                events.push(Event::Input("Input.dispatchKeyEvent", down));
                events.push(Event::Input(
                    "Input.dispatchKeyEvent",
                    json!({"type":"keyUp","key":key,"code":code,"windowsVirtualKeyCode":vk,"modifiers":modifiers}),
                ));
            }
            _ => bail!("unsupported computer action"),
        }
    }
    Ok(events)
}

const REQUEST_FAILURE_LIMIT: usize = 2000;
const BLOCKED_ORIGINS_LIMIT: usize = 32;
const BLOCKED_ORIGIN_BYTES: usize = 255;

#[derive(Default)]
pub(super) struct RequestStats {
    blocked: usize,
    failed: usize,
    blocked_document: bool,
    origins: std::collections::BTreeSet<String>,
}

impl RequestStats {
    pub(super) fn record(&mut self, failure: super::BrowserFetch, main_document: bool) -> &'static str {
        match failure {
            super::BrowserFetch::Blocked(origin) => {
                self.blocked += 1;
                self.blocked_document |= main_document;
                if origin.len() <= BLOCKED_ORIGIN_BYTES && self.origins.len() < BLOCKED_ORIGINS_LIMIT {
                    self.origins.insert(origin);
                }
                "BlockedByClient"
            }
            super::BrowserFetch::Failed => {
                self.failed += 1;
                "Failed"
            }
            super::BrowserFetch::Response(..) => unreachable!(),
        }
    }

    pub(super) fn check_limit(&self) -> Result<()> {
        if self.blocked + self.failed >= REQUEST_FAILURE_LIMIT {
            bail!("computer browser reached the limit of 2000 blocked or failed requests");
        }
        Ok(())
    }

    fn counts(&self) -> (usize, usize) {
        (self.blocked, self.failed)
    }
}

fn observed_location(pipe: &mut Pipe<'_>) -> Result<(Value, bool)> {
    // Chromium reports the committed URL separately from the failed navigation.
    let tree = pipe.command("Page.getFrameTree", json!({}))?;
    let frame = &tree["frameTree"]["frame"];
    let url = frame["url"].as_str().context("missing browser URL")?;
    if pipe.request_stats.blocked_document
        && url == "chrome-error://chromewebdata/"
        && frame["unreachableUrl"].is_string()
    {
        return Ok((json!(url), true));
    }
    pipe.broker.browser_origin(pipe.action, url)?;
    let fragment = frame["urlFragment"].as_str().unwrap_or("");
    Ok((json!(format!("{url}{fragment}")), false))
}

fn go_back(pipe: &mut Pipe<'_>) -> Result<()> {
    let history = pipe.command("Page.getNavigationHistory", json!({}))?;
    if let Some(index) = history["currentIndex"].as_u64().and_then(|index| index.checked_sub(1))
        && let Some(entry) = history["entries"].get(index as usize)
    {
        let id = entry["id"].as_i64().context("missing browser history entry id")?;
        pipe.command("Page.navigateToHistoryEntry", json!({"entryId":id}))?;
    }
    Ok(())
}

pub(super) fn workflow(input: &Value, config: &Config) -> Result<(Vec<Value>, u64)> {
    let max = match input.get("max_steps") {
        None => config.computer_max_steps,
        Some(v) => v
            .as_u64()
            .filter(|n| (1..=config.computer_max_steps).contains(n))
            .context("invalid max_steps")?,
    };
    input["goal"]
        .as_str()
        .filter(|s| !s.trim().is_empty() && s.len() <= 8192)
        .context("invalid browser goal")?;
    let mut steps = match input.get("login_steps") {
        None => vec![],
        Some(v) => v.as_array().context("invalid login_steps")?.clone(),
    };
    if !steps.is_empty() {
        validate_workflow(&json!({"action":input["action"],"steps":steps}))?;
    }
    let nav = json!({"op":"navigate","url":input["start_url"]});
    validate_workflow(&json!({"action":input["action"],"steps":[nav]}))?;
    steps.push(nav);
    Ok((steps, max))
}

fn append_step(
    evidence: &Confined, journal: &mut Vec<u8>, pipe: &Pipe<'_>,
    previous: &mut (usize, usize), mut row: Value,
) -> Result<()> {
    let counts = pipe.request_stats.counts();
    row["blocked_requests"] = json!(counts.0 - previous.0);
    row["failed_requests"] = json!(counts.1 - previous.1);
    *previous = counts;
    let line = pipe.broker.redact(&row.to_string())?;
    if journal.len() + line.len() + 1 > LOG_LIMIT {
        bail!("step log byte limit");
    }
    journal.extend_from_slice(line.as_bytes());
    journal.push(b'\n');
    evidence.write_private("steps.jsonl", journal)
}

pub(super) fn run(
    pipe: &mut Pipe<'_>,
    config: &Config,
    input: &Value,
    max: u64,
    login: &[Value],
) -> Result<Value> {
    let socket = config
        .broker_socket
        .as_deref()
        .context("computer use requires a control broker")?;
    let (width, height) = if config.computer_viewport == "1440x900" {
        (1440, 900)
    } else {
        (1024, 768)
    };
    let state = Confined::private_state(&pipe.workspace.root)?;
    let lock = state.private_file("computer-use.lock", libc::O_CREAT | libc::O_RDWR)?;
    if unsafe { libc::flock(lock.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
        bail!("computer browser already active");
    }
    let mut nonce = [0u8; 16];
    getrandom::getrandom(&mut nonce).map_err(|_| crate::err!("cannot generate computer run id"))?;
    let run = nonce.iter().map(|b| format!("{b:02x}")).collect::<String>();
    let log = format!("computer-use/{run}/steps.jsonl");
    let png = format!("computer-use/{run}/last.png");
    let parent = state.private_subdirectory("computer-use", false)?;
    if parent.names(RUN_LIMIT)?.len() >= RUN_LIMIT {
        bail!("computer evidence limit reached (64 retained runs)");
    }
    let evidence = parent.private_subdirectory(&run, true)?;
    evidence.write_private("steps.jsonl", b"")?;
    let mut journal = Vec::new();
    let mut step_images = StepImages::default();
    let mut count = 0;
    let mut previous_counts = (0, 0);
    let mut captured = false;
    let mut url = Value::Null;
    let mut usage = json!({"input_tokens":0,"output_tokens":0,"cached_tokens":0});
    let mut known = true;
    let mut cache_known = true;
    let outcome = (|| -> Result<Value> {
        pipe.start()?;
        pipe.command(
            "Emulation.setDeviceMetricsOverride",
            json!({"width":width,"height":height,"deviceScaleFactor":1,"mobile":false}),
        )?;
        pipe.command("Browser.setDownloadBehavior", json!({"behavior":"deny"}))?;
        pipe.command(
            "Page.setInterceptFileChooserDialog",
            json!({"enabled":true}),
        )?;
        let (start, login) = login.split_last().context("missing browser start step")?;
        let start_url = start["url"].as_str().context("missing start URL")?;
        pipe.broker.browser_origin(pipe.action, start_url.split('#').next().unwrap_or(""))?;
        let tree = pipe.command("Page.getFrameTree", json!({}))?;
        pipe.main_frame = Some(tree["frameTree"]["frame"]["id"].as_str()
            .context("browser main frame missing")?.to_owned());
        // Login pages of real sites load images, fonts and scripts from other origins.
        // During the login steps and the first load those subresources are blocked
        // without ending the run; the steps' own documents and form posts stay strict.
        pipe.loading_start = true;
        pipe.steps(login, &mut Vec::new())?;
        pipe.steps(std::slice::from_ref(start), &mut Vec::new())?;
        pipe.loading_start = false;
        pipe.model_controls_page = true;
        // What the model has entered in the address bar, across calls (see Event::Navigate).
        let mut address: Option<String> = None;
        let mut next = json!({"goal":input["goal"]});
        loop {
            pipe.check()?;
            let (current, mut error_page) = observed_location(pipe)?;
            url = current;
            let shot = pipe.command(
                "Page.captureScreenshot",
                json!({"format":"png","captureBeyondViewport":false}),
            )?;
            let image = shot["data"].as_str().context("missing screenshot")?;
            let bytes = base64::engine::general_purpose::STANDARD.decode(image)?;
            if !bytes.starts_with(PNG_SIGNATURE) {
                bail!("invalid browser screenshot");
            }
            evidence.write_private("last.png", &bytes)?;
            captured = true;
            if count >= max {
                return Ok(json!({"status":"step_limit"}));
            }
            next["hrns_control"] = json!("computer");
            next["screenshot"] = json!(image);
            let screenshot_saved = step_images.save(&evidence, count + 1, &bytes)?;
            let reply = match crate::responses::broker_complete_computer(socket, &next, &|| pipe.check()) {
                Ok(value) => value,
                Err(e) => {
                    known = false;
                    append_step(&evidence, &mut journal, pipe, &mut previous_counts, json!({
                        "step": count + 1, "screenshot_saved": screenshot_saved, "actions": null,
                        "provider_status": null, "events_completed": 0, "error": e.to_string()
                    }))?;
                    return Err(e);
                }
            };
            pipe.check()?;
            let step = count + 1;
            if let Some(error) = reply.get("error") {
                known = false;
                append_step(&evidence, &mut journal, pipe, &mut previous_counts, json!({
                    "step": step, "screenshot_saved": screenshot_saved, "actions": null,
                    "provider_status": reply["status"], "events_completed": 0, "error": error["message"]
                }))?;
                return Ok(
                    json!({"status":"failed","reason":error["message"],"code":error["code"]}),
                );
            }
            for (field, pointer) in [
                ("input_tokens", "/usage/input_tokens"),
                ("output_tokens", "/usage/output_tokens"),
                ("cached_tokens", "/usage/input_tokens_details/cached_tokens"),
            ] {
                if let Some(n) = reply.pointer(pointer).and_then(Value::as_u64) {
                    usage[field] = json!(usage[field].as_u64().unwrap().saturating_add(n));
                } else if field == "cached_tokens" {
                    cache_known = false;
                } else {
                    known = false;
                }
            }
            let actions = &reply["call"]["actions"];
            // Reserve space for the result before dispatching this batch.
            if journal.len() + pipe.broker.redact(&actions.to_string())?.len() + 4096 > LOG_LIMIT {
                bail!("step log byte limit");
            }
            let mut dispatched = 0;
            let performed = (|| -> Result<()> {
                if reply["status"] == "actions" {
                    next = json!({"previous_response_id":reply["response_id"].as_str().context("missing response id")?,
                        "call_id":reply["call"]["call_id"].as_str().context("missing call id")?});
                    let mut inputs = events(actions, width, height, &mut address)?.into_iter();
                    while let Some(event) = inputs.next() {
                        pipe.check()?;
                        match event {
                            // CDP input reaches the page, so handle the back
                            // shortcut explicitly on a Chromium error page.
                            Event::Input("Input.dispatchKeyEvent", params)
                                if error_page && params["key"] == "ArrowLeft"
                                    && params["modifiers"] == 1 && params["type"] == "rawKeyDown" =>
                            {
                                go_back(pipe)?;
                                inputs.next(); // The corresponding key-up.
                                error_page = false;
                                dispatched += 1;
                            }
                            Event::Input(method, params) => {
                                pipe.command(method, params)?;
                                dispatched += 1;
                            }
                            Event::Wait(ms) => pipe.wait_for_events(Duration::from_millis(ms))?,
                            Event::Navigate(url) => {
                                // A blocked or failed navigation leaves Chromium's error
                                // page for the model to see; it does not end the run.
                                pipe.command("Page.navigate", json!({"url":url}))?;
                                pipe.wait_for_events(Duration::from_millis(500))?;
                                dispatched += 1;
                            }
                        }
                    }
                }
                Ok(())
            })();
            let row = json!({"step":step,"screenshot_saved":screenshot_saved,"actions":actions,"provider_status":reply["status"],"events_completed":dispatched,"error":performed.as_ref().err().map(ToString::to_string)});
            append_step(&evidence, &mut journal, pipe, &mut previous_counts, row)?;
            performed?;
            count += 1;
            pipe.check()?;
            if reply["status"] != "actions" {
                return Ok(
                    json!({"status":reply["status"].as_str().unwrap_or("failed"),"answer":reply["answer"],"code":reply["code"],"reason":reply["reason"],"checks":reply["checks"]}),
                );
            }
        }
    })();
    let mut result = outcome.unwrap_or_else(|e| {
        let reason = e.to_string();
        let status = if pipe
            .workspace
            .cancelled
            .load(std::sync::atomic::Ordering::Relaxed)
        {
            "cancelled"
        } else if Instant::now() >= pipe.deadline {
            return timeout_result(config.computer_timeout_secs);
        } else if failure_kind(&reason) == "origin_denied" {
            "origin_denied"
        } else {
            "failed"
        };
        json!({"status":status,"reason":reason})
    });
    if result.get("answer").is_none() {
        result["answer"] = Value::Null;
    }
    result["steps"] = json!(count);
    result["verified"] = json!(false);
    result["final_url"] = url;
    result["estimated_cost_usd"] =
        if known && cache_known && count > 0 && config.computer_model == "gpt-6.2-sol" {
            let cached = usage["cached_tokens"].as_u64().unwrap();
            json!(
                (usage["input_tokens"]
                    .as_u64()
                    .unwrap()
                    .saturating_sub(cached) as f64
                    * 2.0
                    + cached as f64 * 0.1
                    + usage["output_tokens"].as_u64().unwrap() as f64 * 10.0)
                    / 1e6
            )
        } else {
            Value::Null
        };
    if !cache_known {
        usage["cached_tokens"] = Value::Null;
    }
    result["usage"] = if known { usage } else { Value::Null };
    result["log_path"] = json!(format!(".hrns/{log}"));
    result["last_screenshot_path"] = json!(captured.then(|| format!(".hrns/{png}")));
    let mut result: Value = serde_json::from_str(&pipe.broker.redact(&result.to_string())?)?;
    result["blocked_requests"] = json!(pipe.request_stats.blocked);
    result["failed_requests"] = json!(pipe.request_stats.failed);
    let mut origins = Vec::new();
    for origin in &pipe.request_stats.origins {
        if pipe.broker.redact(origin)? == *origin {
            origins.push(origin);
        }
    }
    result["blocked_origins"] = json!(origins);
    Ok(result)
}

pub(super) fn timeout_result(seconds: u64) -> Value {
    json!({"status":"timeout","reason":format!("computer browser reached its {seconds}-second time limit")})
}

#[cfg(test)]
mod tests {
    use super::*;

    fn input(actions: Value) -> Result<Vec<Event>> {
        events(&actions, 1024, 768, &mut None)
    }

    #[test]
    fn caps_combined_request_count_and_distinct_origin_bytes() {
        use super::super::BrowserFetch;

        let mut stats = RequestStats::default();
        let max_origin = format!("https://{}", "a".repeat(BLOCKED_ORIGIN_BYTES - 8));
        assert_eq!(stats.record(BrowserFetch::Blocked(max_origin.clone()), false), "BlockedByClient");
        stats.record(BrowserFetch::Blocked(max_origin.clone()), false);
        stats.record(BrowserFetch::Blocked(format!("{max_origin}a")), false);
        for i in 0..BLOCKED_ORIGINS_LIMIT {
            stats.record(BrowserFetch::Blocked(format!("https://host{i}.test")), false);
        }
        assert_eq!(stats.origins.len(), BLOCKED_ORIGINS_LIMIT);
        assert!(stats.origins.contains(&max_origin));
        assert!(!stats.origins.contains(&format!("{max_origin}a")));
        assert!(!stats.origins.contains("https://host31.test"));
        while stats.blocked + stats.failed < REQUEST_FAILURE_LIMIT - 1 {
            assert_eq!(stats.record(BrowserFetch::Failed, false), "Failed");
        }
        assert!(stats.check_limit().is_ok());
        stats.record(BrowserFetch::Blocked(max_origin), true);
        assert!(stats.blocked_document);
        assert!(stats.check_limit().unwrap_err().to_string().contains("2000"));
        assert_eq!(stats.blocked + stats.failed, REQUEST_FAILURE_LIMIT);
    }

    #[test]
    fn validates_entire_batch_before_dispatch() {
        for bad in [
            json!({"type":"click","x":1024,"y":1}),
            json!({"type":"move","x":1,"y":768}),
            json!({"type":"click","x":-1,"y":0}),
            json!({"type":"type","text":"{{password}}"}),
            json!({"type":"type","text":"é".repeat(2049)}),
            json!({"type":"wait","ms":5001}),
            json!({"type":"scroll","x":0,"y":0,"scroll_x":0,"scroll_y":i64::MIN}),
            json!({"type":"drag","path":[{"x":0,"y":0},{"x":0,"y":800}]}),
            json!({"type":"keypress","keys":["Control","v"]}),
            json!({"type":"click","x":1,"y":1,"keys":["CTRL"]}),
            json!({"type":"upload"}),
        ] {
            assert!(input(json!([{"type":"click","x":0,"y":0},bad])).is_err());
        }
        // What gpt-6.2-sol returned on 2026-11-24: a modifier with a navigation key, then a bare wait.
        let combo = input(json!([{"type":"keypress","keys":["Ctrl","End"]},{"type":"wait"}])).unwrap();
        assert!(matches!(&combo[0], Event::Input("Input.dispatchKeyEvent", v) if v["type"]=="rawKeyDown" && v["key"]=="End" && v["modifiers"]==2));
        assert!(input(json!([{"type":"keypress","keys":["CMD","a"]}])).is_ok());
        // What gpt-6.2-sol returned on 2026-11-25 to go to another page.
        let mut bar = None;
        let go = events(&json!([{"type":"keypress","keys":["CTRL","L"]},{"type":"type","text":"https://example.com/a?b=1"},
            {"type":"keypress","keys":["ENTER"]}]), 1024, 768, &mut bar).unwrap();
        assert!(matches!(&go[..], [Event::Navigate(url)] if url == "https://example.com/a?b=1") && bar.is_none());
        // The entry survives across calls, is replaced after select-all, and a click leaves the bar.
        assert!(events(&json!([{"type":"keypress","keys":["Cmd","l"]},{"type":"type","text":"junk"}]), 1024, 768, &mut bar).unwrap().is_empty());
        let go = events(&json!([{"type":"keypress","keys":["Ctrl","a"]},{"type":"type","text":"https://example.com/"},
            {"type":"keypress","keys":["Return"]}]), 1024, 768, &mut bar).unwrap();
        assert!(matches!(&go[..], [Event::Navigate(url)] if url == "https://example.com/"));
        for entry in ["example.com", "http://example.com/", "javascript:alert(1)", "https://a b/", "tokyo weather"] {
            let mut bar = None;
            assert!(events(&json!([{"type":"keypress","keys":["CTRL","L"]},{"type":"type","text":entry},
                {"type":"keypress","keys":["ENTER"]}]), 1024, 768, &mut bar).is_err(), "{entry}");
        }
        let mut bar = Some("https://example.com/".to_owned());
        let typed = events(&json!([{"type":"click","x":1,"y":1,"button":"left"},{"type":"type","text":"x"}]), 1024, 768, &mut bar).unwrap();
        assert!(bar.is_none() && typed.iter().any(|e| matches!(e, Event::Input("Input.insertText", _))));
        let digits = input(json!([{"type":"keypress","keys":["4"]},{"type":"keypress","keys":["Shift","a"]}])).unwrap();
        assert!(matches!(&digits[0], Event::Input("Input.insertText", v) if v["text"]=="4"));
        assert!(matches!(&digits[1], Event::Input("Input.insertText", v) if v["text"]=="A"));
        for bad in [json!(["Ctrl","Ctrl","End"]), json!(["Ctrl"]), json!(["Home","End"]), json!(["Ctrl","Shift","a"]), json!(["Ctrl","s"])] {
            assert!(input(json!([{"type":"keypress","keys":bad}])).is_err());
        }
        assert!(input(json!([{"type":"click","x":1,"y":1,"button":"left","keys":[]},
            {"type":"keypress","keys":["Return"]},{"type":"keypress","keys":["pagedown"]}])).is_ok());
        let shot = json!({"type":"screenshot"});
        assert!(input(json!(vec![shot.clone(); 16])).is_ok());
        assert!(input(json!(vec![shot; 17])).is_err());
        assert!(
            input(json!([{"type":"wait","ms":5000},{"type":"type","text":"é".repeat(2048)}]))
                .is_ok()
        );
    }

    #[test]
    fn translates_pointer_text_key_and_wheel_events_in_order() {
        let actions = json!([{"type":"double_click","x":1023,"y":767},{"type":"type","text":"雪"},
            {"type":"keypress","keys":["ENTER"]},{"type":"scroll","x":1,"y":2,"scroll_x":0,"scroll_y":-4096}]);
        let output = input(actions)
            .unwrap()
            .into_iter()
            .map(|e| match e {
                Event::Input(m, p) => (m, p),
                _ => panic!(),
            })
            .collect::<Vec<_>>();
        assert_eq!(output.len(), 8);
        assert_eq!(output[3].1["clickCount"], 2);
        assert_eq!(output[3].1["type"], "mouseReleased");
        assert_eq!(output[4], ("Input.insertText", json!({"text":"雪"})));
        assert_eq!(output[6].1["type"], "keyUp");
        assert_eq!(output[7].1["deltaY"], -4096);
    }
}
