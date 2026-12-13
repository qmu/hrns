//! Real Chromium DOM operations; networkless container, parent-only HTTPS/cookies.
mod computer;
use crate::{
    error::{Context, Result},
    secret_broker::{Broker, BrowserFetch, BrowserFetchPolicy},
    workspace::Workspace,
};
use base64::Engine;
use serde_json::{Value, json};
use std::{
    collections::BTreeSet,
    io::{Read, Write},
    os::fd::AsRawFd,
    process::{ChildStderr, ChildStdin, ChildStdout},
    time::{Duration, Instant},
};

const FRAME: usize = 2 * 1024 * 1024;
const SELECTOR_WAIT_MS: u64 = 15_000;

pub(crate) struct RunControl<'a> {
    pub timeout: u64,
    pub output_limit: usize,
    pub check_owner: &'a dyn Fn() -> Result<()>,
}

fn failure_kind(error: &str) -> &'static str {
    match error {
        "unknown action" => "unknown_action",
        "origin not allowed for action" => "origin_denied",
        "unknown action secret" => "unknown_action_secret",
        "browser navigation failed" => "navigation_failed",
        "browser selector not found before step timeout" => "selector_not_found",
        "browser download returned non-success HTTP status without publishing an artifact" => "http_non_success",
        "" => "none",
        _ => "other",
    }
}
fn reported_failure_kind(error:&str, failed_step:Option<&Value>) -> &'static str {
    if failed_step.is_some_and(|step|step["broker_outcome"]=="unknown") {
        "transport_outcome_unknown"
    } else {failure_kind(error)}
}
fn selector_preflight(index:usize,step:&Value)->Value {
    json!({"index":index,"op":step["op"],"selector_preflight_no_effect":true})
}
struct Pipe<'a> {
    input: ChildStdin,
    output: ChildStdout,
    error: ChildStderr,
    diagnostics: Vec<u8>,
    bytes: Vec<u8>,
    sequence: u64,
    session: Option<String>,
    computer_target: Option<String>,
    model_controls_page: bool,
    loading_start: bool,
    main_frame: Option<String>,
    request_stats: computer::RequestStats,
    pending: BTreeSet<u64>,
    frames: usize,
    broker: &'a mut Broker,
    workspace: &'a Workspace,
    action: &'a str,
    deadline: Instant,
    failed_step: Option<Value>,
    check_owner: &'a dyn Fn() -> Result<()>,
}

impl Pipe<'_> {
    fn check(&self) -> Result<()> {
        crate::unix_transport::check(self.workspace.cancelled, self.deadline)?;
        if self.computer_target.is_some() {
            return (self.check_owner)();
        }
        Ok(())
    }
    fn read(&mut self) -> Result<()> {
        let mut chunk = [0; 16384];
        loop {
            self.check()?;
            match self.error.read(&mut chunk) {
                Ok(0) => break,
                Ok(n) => {
                    let keep = n.min(16384 - self.diagnostics.len());
                    self.diagnostics.extend_from_slice(&chunk[..keep]);
                }
                Err(e)
                    if matches!(
                        e.kind(),
                        std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
                    ) =>
                {
                    break;
                }
                Err(e) => return Err(e.into()),
            }
        }
        match self.output.read(&mut chunk) {
            Ok(0) => bail!(
                "browser pipe disconnected; effects may be unknown: {}",
                String::from_utf8_lossy(&self.diagnostics)
            ),
            Ok(n) => {
                self.bytes.extend_from_slice(&chunk[..n]);
                if self.bytes.len() > 4 * FRAME {
                    bail!("browser pipe exceeds bound");
                }
            }
            Err(e)
                if matches!(
                    e.kind(),
                    std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
                ) => {}
            Err(e) => return Err(e.into()),
        }
        Ok(())
    }
    fn send(&mut self, method: &str, params: Value) -> Result<u64> {
        self.check()?;
        self.sequence += 1;
        let mut frame = json!({"id":self.sequence,"method":method,"params":params});
        if !method.starts_with("Browser.")
            && !method.starts_with("Target.")
            && let Some(session) = &self.session
        {
            frame["sessionId"] = json!(session);
        }
        let mut bytes = serde_json::to_vec(&frame)?;
        // A computer run may hand the page a document of up to 4 MiB (base64 in the frame).
        if bytes.len() > if self.computer_target.is_some() { 4 * FRAME } else { FRAME } {
            bail!("browser command exceeds frame bound");
        }
        bytes.push(0);
        let mut offset = 0;
        while offset < bytes.len() {
            self.check()?;
            match self.input.write(&bytes[offset..]) {
                Ok(0) => bail!("browser pipe closed"),
                Ok(n) => offset += n,
                Err(e)
                    if matches!(
                        e.kind(),
                        std::io::ErrorKind::WouldBlock | std::io::ErrorKind::Interrupted
                    ) =>
                {
                    self.read()?;
                    std::thread::sleep(Duration::from_millis(2));
                }
                Err(e) => return Err(e.into()),
            }
        }
        Ok(self.sequence)
    }
    fn buffered_frame(&mut self) -> Result<Option<Value>> {
        let Some(end) = self.bytes.iter().position(|b| *b == 0) else {
            return Ok(None);
        };
        if end > FRAME {
            bail!("browser event exceeds frame bound");
        }
        let value = if self.computer_target.is_some() {crate::controller::json::parse_bounded(&self.bytes[..end], FRAME)?} else {crate::controller::json::parse(&self.bytes[..end])?};
        self.bytes.drain(..=end);
        self.frames += 1;
        if self.frames > 8192 {
            bail!("browser event bound exceeded");
        }
        Ok(Some(value))
    }
    fn next(&mut self) -> Result<Value> {
        loop {
            self.check()?;
            if let Some(frame) = self.buffered_frame()? {
                return Ok(frame);
            }
            self.read()?;
            std::thread::sleep(Duration::from_millis(2));
        }
    }
    fn handle_event(&mut self, frame: &Value) -> Result<bool> {
        if let Some(target)=&self.computer_target {
            let info=&frame["params"]["targetInfo"];
            let operation=match frame["method"].as_str() {
                Some("Page.javascriptDialogOpening")=>Some(("Page.handleJavaScriptDialog",json!({"accept":false}))),
                Some("Target.targetCreated") if info["type"]=="page" && info["targetId"]!=target.as_str()=>
                    Some(("Target.closeTarget",json!({"targetId":info["targetId"]}))),
                _=>None
            };
            if let Some((method,params))=operation {
                if self.pending.len()>=64 {bail!("too many pending browser events");}
                let seq=self.send(method,params)?;
                self.pending.insert(seq);
                return Ok(true);
            }
        }
        if frame["method"] == "Fetch.requestPaused" {
            if self.pending.len() >= 64 {
                bail!("too many browser requests");
            }
            (self.check_owner)()?;
            let event = &frame["params"];
            let resource_type = &event["resourceType"];
            let main_document = resource_type == "Document"
                && event["frameId"].as_str().is_none_or(|id| self.main_frame.as_deref() == Some(id));
            let fetch = self.broker.browser_fetch(
                self.action,
                &event["request"],
                BrowserFetchPolicy {
                    allow_placeholders: !self.model_controls_page,
                    recover: self.model_controls_page || (self.loading_start && !main_document),
                    model_page: self.model_controls_page,
                    resource_type,
                },
                self.workspace,
                self.deadline,
                self.check_owner,
            )?;
            let (method, params) = match fetch {
                BrowserFetch::Response(response, body) => (
                    "Fetch.fulfillRequest",
                    json!({"requestId":event["requestId"],
                        "responseCode":response["status"],"responseHeaders":response["headers"],
                        "body":base64::engine::general_purpose::STANDARD.encode(body)}),
                ),
                failure => (
                    "Fetch.failRequest",
                    json!({"requestId":event["requestId"],
                        "errorReason":self.request_stats.record(failure, main_document)}),
                ),
            };
            let seq = self.send(method, params)?;
            self.pending.insert(seq);
            self.request_stats.check_limit()?;
            return Ok(true);
        }
        Ok(false)
    }
    fn check_reply(frame: &Value, method: &str) -> Result<()> {
        if frame.get("error").is_some() {
            if frame["error"]["code"] == -32000
                && frame["error"]["message"]
                    .as_str()
                    .is_some_and(|s| s.to_ascii_lowercase().contains("context"))
            {
                bail!("browser navigation context changed");
            }
            bail!("browser protocol operation failed: {method}");
        }
        Ok(())
    }
    fn command(&mut self, method: &str, params: Value) -> Result<Value> {
        let id = self.send(method, params)?;
        loop {
            let frame = self.next()?;
            if self.handle_event(&frame)? {
                continue;
            }
            if frame["id"] == id
                || frame["id"]
                    .as_u64()
                    .is_some_and(|id| self.pending.remove(&id))
            {
                Self::check_reply(&frame, method)?;
                if frame["id"] == id {
                    return Ok(frame["result"].clone());
                }
            }
        }
    }
    fn wait_for_events(&mut self, duration: Duration) -> Result<()> {
        let until = Instant::now() + duration;
        while Instant::now() < until {
            self.check()?;
            if let Some(frame) = self.buffered_frame()? {
                if !self.handle_event(&frame)?
                    && frame["id"].as_u64().is_some_and(|id| self.pending.remove(&id))
                {
                    Self::check_reply(&frame, "asynchronous browser event")?;
                }
            } else {
                self.read()?;
                std::thread::sleep(Duration::from_millis(2));
            }
        }
        self.check()
    }
    fn evaluate(&mut self, expression: String) -> Result<Value> {
        let result = self.command(
            "Runtime.evaluate",
            json!({"expression":expression,"returnByValue":true}),
        )?;
        if result.get("exceptionDetails").is_some() {
            bail!("browser DOM operation failed");
        }
        Ok(result["result"]["value"].clone())
    }
    fn wait(&mut self, expression: &str, selector_deadline: Option<Instant>) -> Result<()> {
        loop {
            self.check()?;
            // Polling is read-only, including across navigation/context replacement.
            match self.evaluate(expression.to_owned()) {
                Ok(value) if value == true => return Ok(()),
                Ok(_) => {}
                Err(error) if error.to_string() == "browser navigation context changed" => {}
                Err(error) => return Err(error),
            }
            if selector_deadline.is_some_and(|deadline| Instant::now() >= deadline) {
                bail!("browser selector not found before step timeout");
            }
            if self.computer_target.is_some() {
                // Keep handling intercepted requests while waiting, without consuming
                // the frame budget on dozens of readiness probes per second.
                let interval = Duration::from_millis(250);
                let delay = selector_deadline.map_or(interval, |deadline| {
                    interval.min(deadline.saturating_duration_since(Instant::now()))
                });
                self.wait_for_events(delay)?;
            } else {
                std::thread::sleep(Duration::from_millis(25));
            }
        }
    }
    fn wait_selector(&mut self, expression: &str, step: &Value) -> Result<()> {
        let timeout_ms = step["timeout_ms"].as_u64().unwrap_or(SELECTOR_WAIT_MS);
        self.wait(
            expression,
            Some(Instant::now() + Duration::from_millis(timeout_ms)),
        )
    }
    fn wait_step_selector(&mut self, expression:&str,step:&Value,index:usize)->Result<()> {
        match self.wait_selector(expression,step) {
            Ok(())=>Ok(()),
            Err(error)=>{
                if failure_kind(&error.to_string())=="selector_not_found" {
                    self.failed_step=Some(selector_preflight(index,step));
                }
                Err(error)
            }
        }
    }
    fn start(&mut self) -> Result<()> {
        let target = self.command("Target.createTarget", json!({"url":"about:blank"}))?;
        let attached = self.command(
            "Target.attachToTarget",
            json!({"targetId":target["targetId"],"flatten":true}),
        )?;
        self.session = Some(
            attached["sessionId"]
                .as_str()
                .context("browser session missing")?
                .into(),
        );
        if self.computer_target.is_some() {
            self.computer_target=Some(target["targetId"].as_str().context("missing browser target")?.into());
            self.command("Target.setDiscoverTargets",json!({"discover":true}))?;
        }
        self.command("Page.enable", json!({}))?;
        self.command("Network.enable", json!({}))?;
        self.command("Network.setCacheDisabled", json!({"cacheDisabled":true}))?;
        self.command("Fetch.enable", json!({"patterns":[{"urlPattern":"*"}]}))?;
        Ok(())
    }
    fn steps(&mut self, steps: &[Value], report: &mut Vec<Value>) -> Result<()> {
        for (index, step) in steps.iter().enumerate() {
            (self.check_owner)()?;
            let selector = serde_json::to_string(step.get("selector").unwrap_or(&Value::Null))?;
            let element = format!("document.querySelector({selector})");
            let value = serde_json::to_string(step.get("value").unwrap_or(&Value::Null))?;
            let result=match step["op"].as_str().unwrap() {
                "navigate"=> {
                    let nav=self.command("Page.navigate",json!({"url":step["url"]}))?;
                    if nav.get("errorText").is_some() {bail!("browser navigation failed");}
                    self.wait("document.readyState==='complete' && location.href!=='about:blank'",None)?;
                    json!({"navigated":true})
                },
                "wait"=> {
                    let condition=if step.get("value").is_some() {
                        format!("!!({element}) && ({element}).textContent.includes({value})")
                    } else {format!("!!({element})")};
                    self.wait_step_selector(&condition,step,index)?;json!({"observed":true})
                },
                "fill"=> {
                    self.wait_step_selector(&format!("!!({element})"),step,index)?;
                    let updated=self.evaluate(format!("(()=>{{const e={element};e.value={value};e.dispatchEvent(new Event('input',{{bubbles:true}}));e.dispatchEvent(new Event('change',{{bubbles:true}}));return e.value==={value};}})()"))?;
                    if updated!=true {bail!("browser field did not retain requested value");}
                    json!({"filled":true})
                },
                "click"=> {
                    self.wait_step_selector(&format!("!!({element})"),step,index)?;
                    self.evaluate(format!("(()=>{{({element}).click();return true;}})()"))?;
                    json!({"clicked":true})
                },
                "snapshot"=> {
                    if step.get("selector").is_some() {
                        self.wait_step_selector(&format!("!!({element})"),step,index)?;
                    }
                    let limit=step["max_text_chars"].as_u64().unwrap_or(16000);
                    self.evaluate(format!(r#"(()=>{{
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
                            links:links.items.map(a=>({{text:a.textContent.slice(0,256),href:a.href}})),links_truncated:links.truncated,
                            inputs:inputs.items.map(e=>({{id:e.id,name:e.name,type:e.type}})),inputs_truncated:inputs.truncated,
                            buttons:buttons.items.map(e=>({{id:e.id||'',name:e.name||'',type:e.type||'',text:(e.textContent||'').slice(0,128)}})),buttons_truncated:buttons.truncated}};
                    }})()"#))?
                },
                "download"=> {
                    self.wait_step_selector(&format!("!!({element})"),step,index)?;
                    let href=self.evaluate(format!("({element}).href"))?;
                    let url=href.as_str().context("download requires a link")?;
                    (self.check_owner)()?;
                    let previous_sequence=self.broker.action_receipt().0;
                    let downloaded=match self.broker.browser_download(self.action,url,step["save_as"].as_str().unwrap(),self.workspace,self.deadline,self.check_owner) {
                        Ok(downloaded)=>downloaded,
                        Err(error)=>{
                            let (sequence,outcome,http_status)=self.broker.action_receipt();
                            let current=sequence.is_some() && sequence!=previous_sequence;
                            self.failed_step=Some(json!({"index":index,"op":"download",
                                "broker_outcome":if current {outcome}else{None},
                                "http_status":if current {http_status}else{None},
                                "publication":"unverified"}));
                            return Err(error);
                        }
                    };
                    if downloaded["saved"].is_null() {
                        self.failed_step=Some(json!({"index":index,"op":"download",
                            "http_status":downloaded["status"],"publication":"none"}));
                        bail!("browser download returned non-success HTTP status without publishing an artifact");
                    }
                    downloaded
                },
                _=>unreachable!(),
            };
            report.push(json!({"index":index,"op":step["op"],"result":result}));
        }
        Ok(())
    }
    fn run(&mut self, steps:&[Value],report:&mut Vec<Value>)->Result<()> {
        self.start()?;
        self.steps(steps,report)?;
        self.command("Browser.close", json!({}))?;
        Ok(())
    }
}

pub(crate) fn validate_workflow(input: &Value) -> Result<()> {
    let object = input.as_object().context("browser workflow required")?;
    if object
        .keys()
        .any(|k| !matches!(k.as_str(), "action" | "steps"))
    {
        bail!("unknown browser workflow field");
    }
    input["action"].as_str().filter(|s| !s.is_empty() && s.len() <= 256)
        .context("browser action required")?;
    let steps = input["steps"]
        .as_array()
        .filter(|s| !s.is_empty() && s.len() <= 32)
        .context("one to 32 browser steps required")?;
    for step in steps {
        let fields = step.as_object().context("browser step must be an object")?;
        let op = step["op"]
            .as_str()
            .context("browser step operation required")?;
        let allowed = match op {
            "navigate" => vec!["op", "url"],
            "fill" | "wait" => vec!["op", "selector", "value", "timeout_ms"],
            "click" => vec!["op", "selector", "timeout_ms"],
            "snapshot" => vec!["op", "selector", "max_text_chars", "timeout_ms"],
            "download" => vec!["op", "selector", "save_as", "timeout_ms"],
            _ => bail!("unsupported browser operation"),
        };
        if fields.keys().any(|key| !allowed.contains(&key.as_str())) {
            bail!("unknown browser step field");
        }
        for (key, value) in fields {
            if key == "max_text_chars" {
                if value.as_u64().is_none_or(|n| n > 16000) {bail!("snapshot text limit must be 0..16000");}
            } else if key == "timeout_ms" {
                if !value.as_u64().is_some_and(|n| (1..=60_000).contains(&n)) {
                    bail!("browser selector timeout must be 1..60000 ms");
                }
            } else if !value.as_str().is_some_and(|s| {
                (key == "value" || !s.is_empty()) && s.len() <= 4096 && !s.contains('\0')
            }) {
                bail!("browser step fields must be bounded text: {key}");
            }
        }
        if op=="snapshot" && step.get("timeout_ms").is_some() && !step["selector"].is_string() {
            bail!("snapshot timeout requires a selector");
        }
        if op == "navigate"
            && !step["url"]
                .as_str()
                .is_some_and(|s| s.starts_with("https://"))
            || matches!(op, "fill" | "wait" | "click" | "download") && !step["selector"].is_string()
            || op == "fill" && !step["value"].is_string()
            || op == "download" && !step["save_as"].is_string()
        {
            bail!("browser step missing required fields");
        }
    }
    Ok(())
}

pub fn execute(
    config: &Value,
    workspace: &Workspace,
    broker: &mut Broker,
    journal: &crate::execution_journal::Journal,
    argv: &[String],
    control: RunControl<'_>,
) -> Result<Value> {
    execute_inner(config,workspace,broker,journal,argv,control,None)
}

pub(crate) fn operate(config:&crate::config::Config,workspace:&Workspace,broker:&mut Broker,
    journal:&crate::execution_journal::Journal,input:String,check_owner:&dyn Fn()->Result<()>)->Result<Value> {
    let deadline = Instant::now() + run_duration(config.computer_timeout_secs, workspace.timeout_secs, true);
    let control=RunControl{timeout:config.computer_timeout_secs,output_limit:65536,check_owner};
    let mut result = match execute_inner(&config.docker,workspace,broker,journal,&["hrns-browser".into(),input],control,Some((config, deadline))) {
        Ok(result) if result["status"].is_string() => Ok(result),
        Err(_) if workspace.cancelled.load(std::sync::atomic::Ordering::Relaxed) =>
            Ok(json!({"status":"cancelled","reason":"browser operation cancelled","steps":0,"verified":false})),
        Err(error) if Instant::now() >= deadline => {
            let mut result = computer::timeout_result(config.computer_timeout_secs);
            result["steps"] = json!(0);
            result["verified"] = json!(false);
            result["setup_or_cleanup_error"] = json!(error.to_string());
            Ok(result)
        }
        Ok(result) => Ok(json!({"status":"failed","reason":result["stderr"],"verified":false})),
        Err(error) => Err(error),
    }?;
    if result.get("blocked_requests").is_none() {
        result["blocked_requests"] = json!(0);
        result["blocked_origins"] = json!([]);
        result["failed_requests"] = json!(0);
    }
    Ok(result)
}

fn run_duration(timeout: u64, command_timeout: u64, computer: bool) -> Duration {
    Duration::from_secs(if computer { timeout } else { timeout.min(command_timeout).max(1) })
}

fn execute_inner(config:&Value,workspace:&Workspace,broker:&mut Broker,journal:&crate::execution_journal::Journal,
    argv:&[String],control:RunControl<'_>,computer:Option<(&crate::config::Config, Instant)>)->Result<Value> {
    let RunControl{timeout,output_limit,check_owner}=control;
    let check_live = || {
        if let Some((_, deadline)) = computer {
            crate::unix_transport::check(workspace.cancelled, deadline)?;
        }
        check_owner()?;
        if let Some((_, deadline)) = computer {
            crate::unix_transport::check(workspace.cancelled, deadline)?;
        }
        Ok(())
    };
    check_live()?;
    if argv.len() != 2 || argv[0] != "hrns-browser" || argv[1].len() > 32768 {
        bail!("usage: hrns-browser <bounded workflow JSON>");
    }
    let input = crate::controller::json::parse(argv[1].as_bytes())?;
    let workflow=match computer {
        Some((cfg, _))=>{
            if workspace.commands.get()>=workspace.max_commands {bail!("command budget exhausted");}
            let workflow=computer::workflow(&input,cfg)?;
            if broker.redact(input["goal"].as_str().unwrap())?!=input["goal"] {bail!("goal contains a protected value");}
            Some(workflow)
        }
        None=>{validate_workflow(&input)?;None}
    };
    let action = input["action"].as_str().unwrap();

    let program = config["browser"]["program"]
        .as_str()
        .context("docker.browser not configured")?;
    let quoted = format!("'{}'", program.replace('\'', "'\\''"));
    let script = format!(
        "exec 3<&0 4>&1; exec {quoted} --headless --no-sandbox --disable-gpu --disable-dev-shm-usage --no-first-run --disable-background-networking --disable-extensions --disable-sync --disable-default-apps --renderer-process-limit=2 --user-data-dir=/tmp/profile --remote-debugging-pipe 0</dev/null 1>/dev/null"
    );
    let duration = run_duration(timeout, workspace.timeout_secs, computer.is_some());
    let timeout = duration.as_secs();
    let deadline = computer.map_or_else(|| Instant::now() + duration, |(_, deadline)| deadline);
    let started = Instant::now();
    if broker.has_command_secrets(action) {
        if computer.is_some() {
            broker.browser_origin(action, input["start_url"].as_str().unwrap())?;
        }
        broker.prepare_action(action, workspace, deadline, &check_live)?;
        if computer.is_some() && broker.redact(input["goal"].as_str().unwrap())? != input["goal"] {
            bail!("goal contains a protected value");
        }
    }
    crate::docker_executor::browser_with_owner(
        config,
        workspace,
        vec!["/bin/sh".into(), "-c".into(), script],
        (timeout, computer.is_some()),
        journal,
        &mut |child| {
            let input_pipe = child.stdin.take().context("browser stdin missing")?;
            let output = child.stdout.take().context("browser stdout missing")?;
            let error = child.stderr.take().context("browser stderr missing")?;
            crate::supervisor::nonblocking(input_pipe.as_raw_fd())?;
            crate::supervisor::nonblocking(output.as_raw_fd())?;
            crate::supervisor::nonblocking(error.as_raw_fd())?;
            let mut pipe = Pipe {
                input: input_pipe,
                output,
                error,
                diagnostics: Vec::new(),
                bytes: Vec::new(),
                sequence: 0,
                session: None,
                model_controls_page: false,
                loading_start: false,
                main_frame: None,
                request_stats: computer::RequestStats::default(),
                computer_target: computer.map(|_|String::new()),
                pending: BTreeSet::new(),
                frames: 0,
                broker,
                workspace,
                action,
                deadline,
                failed_step: None,
                check_owner: &check_live,
            };
            if let (Some((cfg, _)),Some((login,max)))=(computer,&workflow) {
                return computer::run(&mut pipe,cfg,&input,*max,login);
            }
            let steps=input["steps"].as_array().unwrap();
            let mut report = Vec::new();
            let outcome = pipe.run(steps, &mut report);
            let error = outcome
                .as_ref()
                .err()
                .map(|e| e.to_string())
                .unwrap_or_default();
            let failure_kind = reported_failure_kind(&error,pipe.failed_step.as_ref());
            let failed_http_status=pipe.failed_step.as_ref()
                .and_then(|step|step["http_status"].as_u64());
            let broker_outcome=pipe.failed_step.as_ref()
                .and_then(|step|step["broker_outcome"].as_str());
            let completed_ops=report.iter().filter_map(|step|step["op"].as_str())
                .take(32).collect::<Vec<_>>();
            let failed_op=pipe.failed_step.as_ref().and_then(|step|step["op"].as_str());
            let selector_preflight_no_effect=pipe.failed_step.as_ref()
                .and_then(|step|step["selector_preflight_no_effect"].as_bool());
            let body = json!({"status":if outcome.is_ok(){"completed"}else{"failed"},"steps":report,"stopped_at":if outcome.is_err(){json!(report.len())}else{Value::Null},"failed_step":pipe.failed_step,"error":error,"automatic_replay":false});
            let mut text = pipe.broker.redact(&serde_json::to_string(&body)?)?;
            let limit = output_limit.min(65536);
            let truncated = text.len() > limit;
            if truncated {
                let mut end = limit;
                while !text.is_char_boundary(end) {
                    end -= 1;
                }
                text.truncate(end);
            }
            Ok(
                json!({"exit_code":if outcome.is_ok(){0}else{2},"stdout":text,"stderr":pipe.broker.redact(&error)?,"truncated":truncated,
            "timed_out":Instant::now()>=deadline,"outcome_unknown":outcome.is_err(),"wall_seconds":started.elapsed().as_secs_f64(),
            "browser_failure_kind":failure_kind,"browser_stopped_at":if outcome.is_err(){json!(report.len())}else{Value::Null},
            "browser_http_status":failed_http_status,
            "browser_broker_outcome":broker_outcome,
            "browser_completed_ops":completed_ops,
            "browser_failed_op":failed_op,
            "browser_selector_preflight_no_effect":selector_preflight_no_effect,
            "browser_publication":pipe.failed_step.as_ref().and_then(|step|step["publication"].as_str())}),
            )
        },
        &check_live,
    )
}

#[cfg(test)]
mod failure_tests {
    use super::{failure_kind,reported_failure_kind,selector_preflight};
    use serde_json::json;

    #[test]
    fn computer_deadline_is_independent_of_command_timeout() {
        use super::run_duration;
        use std::time::Duration;
        let mut config = crate::config::Config::default();
        for seconds in [30, 300, 725, 1800] {
            config.computer_timeout_secs = seconds;
            assert_eq!(run_duration(config.computer_timeout_secs, 10, true), Duration::from_secs(seconds));
        }
        assert_eq!(run_duration(60, 10, false), Duration::from_secs(10));
    }

    #[test]
    fn browser_failure_kind_is_bounded_and_credential_free() {
        assert_eq!(failure_kind("unknown action"),"unknown_action");
        assert_eq!(failure_kind("origin not allowed for action"),"origin_denied");
        assert_eq!(failure_kind("browser selector not found before step timeout"),"selector_not_found");
        assert_eq!(failure_kind("browser download returned non-success HTTP status without publishing an artifact"),"http_non_success");
        assert_eq!(failure_kind("secret=private-value"),"other");
        assert_eq!(reported_failure_kind("transport error",Some(&json!({"broker_outcome":"unknown"}))),"transport_outcome_unknown");
        assert_eq!(reported_failure_kind("transport error",Some(&json!({"broker_outcome":"http_response_received"}))),"other");
    }
    #[test]
    fn selector_preflight_receipt_never_includes_selector_or_value() {
        let step=json!({"op":"fill","selector":"#private-field","value":"private-value"});
        let receipt=selector_preflight(6,&step);
        assert_eq!(receipt,json!({"index":6,"op":"fill","selector_preflight_no_effect":true}));
        assert!(!receipt.to_string().contains("private"));
    }
}

#[cfg(test)]
mod snapshot_tests {
    use super::*;
    #[test]
    fn snapshot_bounds_and_step_fields_are_checked_before_browser_start() {
        for limit in [json!(0),json!(16000)] {
            assert!(validate_workflow(&json!({"action":"portal","steps":[{"op":"snapshot","selector":"#focus","max_text_chars":limit,"timeout_ms":1}]})).is_ok());
        }
        for limit in [json!(-1),json!(16001),json!(true),json!(1.5),Value::Null] {
            assert!(validate_workflow(&json!({"action":"portal","steps":[{"op":"snapshot","max_text_chars":limit}]})).is_err());
        }
        for step in [json!({"op":"snapshot","timeout_ms":1}),json!({"op":"click","selector":"#x","max_text_chars":1})] {
            assert!(validate_workflow(&json!({"action":"portal","steps":[step]})).is_err());
        }
    }
}
