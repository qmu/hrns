use crate::error::{Context, Result};
use crate::{config::Config, storage::read_bounded};
use serde_json::{Value, json};
#[cfg(feature = "http")]
use std::path::PathBuf;
use std::{collections::VecDeque, path::Path, time::Instant};

mod telemetry;

use crate::token_usage::{completion_usage, decision_usage};

pub(crate) fn provider_from_url(url: &str) -> String {
    let host = url.split("://").nth(1).unwrap_or(url).split(['/', ':']).next().unwrap_or("").to_ascii_lowercase();
    for (suffix, name) in [("openai.com", "openai"), ("anthropic.com", "anthropic"), ("deepseek.com", "deepseek"),
        ("googleapis.com", "gcp.gemini"), ("x.ai", "x_ai"), ("mistral.ai", "mistral_ai"), ("groq.com", "groq"),
        ("cloudflare.com", "cloudflare"), ("openrouter.ai", "openrouter"), ("azure.com", "azure.ai.openai")] {
        if host == suffix || host.ends_with(&format!(".{suffix}")) { return name.into(); }
    }
    if host.is_empty() { "unknown".into() } else { host }
}

#[derive(Clone,Copy,PartialEq)]
enum Delivery {
    Final,
    Preview,
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    Desktop,
}

pub struct Provider {
    #[cfg(feature = "full")]
    pub(crate) mcp_exposure: Option<crate::mcp_client::ModelExposure>,
    #[cfg(feature = "full")]
    fan: FanAccounting,
    #[cfg(feature = "full")]
    model_calls_enabled: bool,
    #[cfg(feature = "http")]
    agent: Option<ureq::Agent>,
    #[cfg(feature = "http")]
    workspace_root: PathBuf,
    fixture: Option<VecDeque<Value>>,
    config: Config,
    requests: usize,
    tokens: usize,
    tokens_estimated: bool,
    cumulative_token_overflow: bool,
    /// The most recent model or decision call was refused by the token budget.
    token_budget_refused: bool,
    last_measured_input_tokens: Option<usize>,
    /// Settled broker snapshot from the most recent reply. Only the broker
    /// enforces admission; this avoids repeated display/heuristic queries.
    broker_budget: std::cell::RefCell<Option<Value>>,
    accounted_requests: usize,
    decision_calls: usize,
    decision_tokens: usize,
    telemetry: telemetry::Telemetry,
    last_model: String,
    #[cfg(feature = "full")]
    requested_models: VecDeque<String>,
}

#[cfg(feature = "full")]
#[derive(Default)]
struct FanAccounting { requests: usize, tokens: usize, uncertain: bool }

impl Provider {
    pub fn new(
        config: Config,
        fixture: Option<&Path>,
        #[cfg(feature = "http")] workspace_root: &Path,
    ) -> Result<Self> {
        let fixture = fixture
            .map(|p| -> Result<_> {
                let source=read_bounded(p,4*1024*1024)?;
                Ok(serde_json::from_value::<VecDeque<Value>>(crate::json_bounds::parse(source.as_bytes())?)?)
            })
            .transpose()?;
        Ok(Self {
            #[cfg(feature = "full")]
            mcp_exposure: None,
            #[cfg(feature = "full")]
            fan: FanAccounting::default(),
            #[cfg(feature = "full")]
            model_calls_enabled: true,
            #[cfg(feature = "http")]
            agent: None,
            #[cfg(feature = "http")]
            workspace_root: workspace_root.to_owned(),
            fixture,
            config,
            requests: 0,
            tokens: 0,
            tokens_estimated: false,
            cumulative_token_overflow: false,
            token_budget_refused: false,
            last_measured_input_tokens: None,
            broker_budget: std::cell::RefCell::new(None),
            accounted_requests: 0,
            decision_calls: 0,
            decision_tokens: 0,
            telemetry: telemetry::Telemetry::default(),
            last_model: String::new(),
            #[cfg(feature = "full")]
            requested_models: VecDeque::new(),
        })
    }

    #[cfg(feature = "full")]
    pub fn disable_model_calls(&mut self) { self.model_calls_enabled=false; }

    #[cfg(feature = "full")]
    pub(crate) fn check_fan_inference(&self) -> Result<()> {
        if !self.model_calls_enabled { bail!("inference disabled for tool server"); }
        if self.fan.uncertain { bail!("fan usage incomplete; original grant retained; later inference stopped"); }
        Ok(())
    }

    #[cfg(feature = "full")]
    pub(crate) fn request_counts(&self) -> (usize,usize) {(self.total_requests(),self.decision_calls)}

    #[cfg(feature = "full")]
    pub(crate) fn requested_model_routes(&self, start: usize, end: usize) -> (Vec<String>, bool) {
        let oldest = self.requests.saturating_sub(self.requested_models.len());
        let complete = start <= end && start >= oldest && end <= self.requests;
        let routes = if start <= end && start < self.requests && end > oldest {
            self.requested_models.iter().skip(start.max(oldest)-oldest)
                .take(end.min(self.requests)-start.max(oldest)).cloned().collect()
        } else { Vec::new() };
        (routes, complete)
    }

    #[cfg(not(feature = "full"))]
    pub(crate) fn requested_model_routes(&self, _start: usize, _end: usize) -> (Vec<String>, bool) {
        (Vec::new(), false)
    }

    pub fn token_budget_refused(&self) -> bool { self.token_budget_refused }

    fn total_requests(&self) -> usize {
        #[cfg(feature = "full")]
        { self.requests.saturating_add(self.fan.requests) }
        #[cfg(not(feature = "full"))]
        { self.requests }
    }

    /// A private child receipt settles a synchronous fan. Missing usage retains
    /// its entire grant as an estimated charge, never a zero-cost success.
    #[cfg(feature = "full")]
    pub(crate) fn account_fan(&mut self, receipt: &Value, grant: &Value) {
        *self.broker_budget.get_mut()=None;
        let complete = receipt["complete"] == true
            && receipt["requests"].as_u64().is_some()
            && receipt["tokens"].as_u64().is_some();
        let count = |key: &str, ceiling: &str| {
            let known = receipt[key].as_u64().unwrap_or(0);
            let used = if complete { known } else { known.max(grant[ceiling].as_u64().unwrap_or(u64::MAX)) };
            usize::try_from(used).unwrap_or(usize::MAX)
        };
        self.fan.requests = self.fan.requests.saturating_add(count("requests", "max_model_calls"));
        let tokens = count("tokens", "max_tokens");
        self.fan.tokens = self.fan.tokens.saturating_add(tokens);
        self.fan.uncertain |= !complete;
        self.charge_tokens(tokens, !complete);
    }

    pub fn budget_status(&self) -> Value {
        let mut status=json!({
            "scope": "worker_process",
            "requests_remaining": self.config.max_requests.saturating_sub(self.total_requests()),
            "token_threshold_remaining": self.config.max_total_tokens.saturating_sub(self.tokens),
            "worker_tokens":self.tokens,
            "last_measured_input_tokens": self.last_measured_input_tokens
                .and_then(|n| i64::try_from(n).ok())
                .map_or(Value::Null, |n| json!(n)),
            "estimated_total_tokens": self.tokens_estimated,
            "cumulative_token_overflow": self.cumulative_token_overflow,
            "decision_calls": self.decision_calls,
            "decision_tokens": self.decision_tokens,
            "decision_calls_remaining": self.decision_limit().saturating_sub(self.decision_calls)
        });
        #[cfg(feature = "full")]
        if self.fan.requests > 0 || self.fan.uncertain {
            status["scope"] = json!("worker_process_and_fan");
            status["fan_requests"] = json!(self.fan.requests);
            status["fan_tokens"] = json!(self.fan.tokens);
            status["fan_usage_uncertain"] = json!(self.fan.uncertain);
            status["fan_inference_halted"] = json!(self.fan.uncertain);
        }
        let cached_broker=self.broker_budget.borrow().clone();
        if let Some(socket)=&self.config.broker_socket
            && let Some(broker)=cached_broker.or_else(|| {
                let observed=crate::responses::broker_budget_status(socket).ok();
                *self.broker_budget.borrow_mut()=observed.clone();
                observed
            }) {
            let requests=broker["requests_remaining"].as_u64().unwrap_or(0);
            let tokens=broker["token_threshold_remaining"].as_u64().unwrap_or(0);
            status["requests_remaining"]=json!(status["requests_remaining"].as_u64().unwrap_or(0).min(requests));
            status["token_threshold_remaining"]=json!(status["token_threshold_remaining"].as_u64().unwrap_or(0).min(tokens));
            if let Some(remaining) = broker["decision_calls_remaining"].as_u64() {
                status["decision_calls_remaining"] = json!(remaining.min(self.decision_limit().saturating_sub(self.decision_calls) as u64));
            }
            status["broker_requests_remaining"]=json!(requests);
            status["broker_token_threshold_remaining"]=json!(tokens);
            status["broker_estimated_total_tokens"]=broker["estimated_total_tokens"].clone();
            if let Some(halted)=broker.get("halted").and_then(Value::as_bool) {
                status["broker_halted"]=json!(halted);
            }
            if let Some(remaining)=broker.get("wall_time_remaining_ms") {
                status["wall_time_remaining_ms"]=remaining.clone();
            }
        }
        status
    }

    fn charge_tokens(&mut self,used:usize,estimated:bool) {
        self.tokens=match self.tokens.checked_add(used) {
            Some(total)=>total,
            None=>{self.cumulative_token_overflow=true;usize::MAX},
        };
        self.tokens_estimated|=estimated || self.cumulative_token_overflow;
        if self.cumulative_token_overflow {self.last_measured_input_tokens=None;}
    }

    fn decision_limit(&self) -> usize {
        self.config.elastic.pointer("/decision/max_calls").and_then(Value::as_u64).unwrap_or(0) as usize
    }

    /// Decision-model calls have a separate request allowance, but their
    /// measured total tokens consume the shared worker token threshold.
    pub fn decide(&mut self, request: Value) -> Result<Value> {
        self.decide_until(request, None)
    }

    pub(crate) fn decide_until(&mut self, request: Value, deadline: Option<Instant>) -> Result<Value> {
        self.token_budget_refused = false;
        #[cfg(feature = "full")]
        if !self.model_calls_enabled { bail!("inference disabled for tool server"); }
        #[cfg(feature = "full")]
        if self.fan.uncertain { bail!("fan usage incomplete; original grant retained; later inference stopped"); }
        // Decision endpoints receive typed state/questions, not arbitrary
        // chat inference authority. The route's model name is checked below.
        let object=request.as_object().context("decision request must be an object")?;
        for key in ["tools","tool_choice","functions","function_call","stream",
            "n","best_of","max_tokens","max_completion_tokens","max_output_tokens",
            "reasoning_effort","reasoning","options"] {
            if object.contains_key(key) {bail!("decision request cannot override {key}");}
        }
        let model = request.get("model").and_then(Value::as_str).context("decision request needs a model")?.to_owned();
        let brokered = self.config.broker_stdio || self.config.broker_socket.is_some();
        let url = self.config.elastic.pointer("/decision/models").and_then(|m| m.get(&model)).and_then(Value::as_str)
            .filter(|_| self.config.decision_route(&model))
            .context("decision model not granted")?;
        #[cfg(feature = "full")]
        let (request, size) = {
            let mut request = request;
            #[cfg(feature = "http")]
            let brokered = brokered || (self.config.decision_base_url.is_some()
                && matches!(url, "cloudflare" | "openrouter"));
            let size = crate::decision::validate(&mut request, brokered)?;
            (request, size)
        };
        #[cfg(not(feature = "full"))]
        let size = {
            if request.get("images").is_some() { bail!("decision images require Full"); }
            let size = serde_json::to_vec(&request)?.len();
            if size > 64 * 1024 { bail!("decision request exceeds 64 KiB"); }
            size
        };
        // A separate parent-granted allowance: decisions never spend main-model requests.
        if self.decision_calls >= self.decision_limit() {
            bail!("decision allowance exhausted");
        }
        if self.tokens >= self.config.max_total_tokens {
            self.token_budget_refused = true;
            bail!("model token budget exhausted");
        }
        let result = if let Some(fixture) = &mut self.fixture {
            fixture.pop_front().context("offline fixture exhausted")
        } else if brokered {
            *self.broker_budget.get_mut() = None;
            let mut frame = request;
            frame["hrns_control"] = json!("decide");
            let response = if self.config.broker_stdio {
                crate::stdio_broker::complete(&frame, self.config.http_timeout_secs, deadline)
            } else {
                crate::responses::broker_complete_until(self.config.broker_socket.as_ref().unwrap(), &frame, self.config.http_timeout_secs, deadline, false)
            };
            // Only explicit pre-admission refusals are free. A lost reply may have incurred spend.
            if let Ok(reply) = &response && reply["error"]["admitted"] == false {
                self.token_budget_refused = reply["error"]["kind"] == "budget" && reply["error"]["code"] == "tokens";
                bail!("{}", reply["error"]["message"].as_str().unwrap_or("decision refused"));
            }
            response
        } else if matches!(url, "cloudflare" | "openrouter") {
            #[cfg(all(feature = "full", feature = "http"))]
            {
                let base = self.config.decision_base_url.as_deref()
                    .filter(|_| crate::decision::backend(&model) == Some(url))
                    .context("named decisions require a broker or matching decision proxy")?;
                crate::controller::inference::decision::proxy(
                    base, request, crate::responses::cache_key(), self.config.http_timeout_secs, deadline)
            }
            #[cfg(not(all(feature = "full", feature = "http")))]
            bail!("named decisions require a broker")
        } else {
            #[cfg(feature = "http")]
            { crate::http_provider::decide(&mut self.agent, &self.config, &self.workspace_root, url, &request, deadline) }
            #[cfg(not(feature = "http"))]
            {
                let _ = url;
                Err(crate::err!("decision models need the http build feature"))
            }
        };
        self.decision_calls += 1;
        // The endpoint may have accepted a request before transport failed.
        // Retain an estimate and withhold queue-token refunds in that case.
        let (used, estimated_usage) = decision_usage(result.as_ref().unwrap_or(&Value::Null), size);
        self.decision_tokens=match self.decision_tokens.checked_add(used) {
            Some(total)=>total,
            None=>{self.cumulative_token_overflow=true;usize::MAX},
        };
        self.charge_tokens(used,estimated_usage);
        let result=result?;
        Ok(json!({"answers": result.get("answers"), "error": result.get("error"), "usage": result.get("usage"),
            "decision_calls": self.decision_calls, "tokens": used, "decision_tokens": self.decision_tokens,
            "estimated_usage": estimated_usage,"estimated_total_tokens":self.tokens_estimated,
            "cumulative_token_overflow":self.cumulative_token_overflow}))
    }

    pub fn usage(&self) -> Value {
        let usage = json!({"scope":"worker_process", "requests":self.total_requests(), "tokens":self.tokens,
            "estimated":self.tokens_estimated,"cumulative_token_overflow":self.cumulative_token_overflow,
            "unaccounted_requests":self.requests.saturating_sub(self.accounted_requests),
            "usage_complete":self.requests == self.accounted_requests,
            "token_limit_semantics":"pre_request_threshold",
            "terminal_token_overshoot":self.tokens.saturating_sub(self.config.max_total_tokens),
            "telemetry":self.telemetry.summary()});
        #[cfg(feature = "full")]
        {
            let mut usage = usage;
            if self.fan.requests > 0 || self.fan.uncertain {
                usage["fan_requests"] = json!(self.fan.requests);
                usage["fan_tokens"] = json!(self.fan.tokens);
                usage["fan_usage_uncertain"] = json!(self.fan.uncertain);
                usage["usage_complete"] = json!(self.requests == self.accounted_requests && !self.fan.uncertain);
                usage["scope"] = json!("worker_process_and_fan");
            }
            usage
        }
        #[cfg(not(feature = "full"))]
        { usage }
    }

    /// Every request sent is recorded once, including failed ones (with nulls).
    pub fn complete(&mut self, body: Value) -> Result<Value> {
        self.complete_with_preview(body,&mut |_| {},Delivery::Final,&[],None)
    }

    // Only internal desktop decisions may provide validated in-memory frames.
    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    pub(crate) fn desktop_chat(&mut self, body: Value, frames: &[Value], deadline: Instant) -> Result<Value> {
        self.complete_with_preview(body, &mut |_| {}, Delivery::Final, frames, Some(deadline))
    }

    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
    pub(crate) fn desktop_stream(&mut self, body: Value, frames: &[Value], deadline: Instant, delta: &mut dyn FnMut(&str)) -> Result<Value> {
        self.complete_with_preview(body, delta, Delivery::Desktop, frames, Some(deadline))
    }

    fn complete_with_preview(&mut self, body:Value, preview:&mut dyn FnMut(&str),delivery:Delivery, frames: &[Value], deadline: Option<Instant>) -> Result<Value> {
        let before = self.requests;
        let mut result = self.complete_request(body,preview,delivery,frames,deadline);
        if self.requests > before {
            let usage = result.as_ref().ok().and_then(|value| value.get("usage")).unwrap_or(&Value::Null);
            let mut row = telemetry::normalize(usage);
            if result.as_ref().map_or(true, |value| value.get("error").is_some_and(|e| !e.is_null())) {
                row["failed"] = json!(true);
            }
            if let Some(bytes) = result.as_mut().ok().and_then(|value| value.as_object_mut())
                .and_then(|object| object.remove("worker_input_bytes")) {
                row["worker_input_bytes"] = bytes;
            }
            row["provider"] = json!(self.provider_name());
            row["model"] = json!(self.last_model);
            if row["output_tokens"].is_null() { row["output_tokens_reported"] = json!(false); }
            self.telemetry.record(row.clone());
            if let Ok(value) = &mut result {
                value["telemetry"] = row;
                value["telemetry_total"] = self.telemetry.aggregate();
            }
        }
        result
    }

    /// Capture only this invocation's admitted completion, including errors.
    /// An admission refusal must never reuse the previous successful row.
    pub(crate) fn complete_observed(&mut self, body: Value) -> (Result<Value>, Option<Value>) {
        let before=self.requests;
        let result=self.complete(body);
        let row=if self.requests>before {self.telemetry.last()} else {None};
        (result,row)
    }

    pub(crate) fn complete_observed_with_preview(&mut self,body:Value,preview:&mut dyn FnMut(&str))->(Result<Value>,Option<Value>) {
        let before=self.requests;
        let result=self.complete_with_preview(body,preview,Delivery::Preview,&[],None);
        let row=if self.requests>before {self.telemetry.last()} else {None};
        (result,row)
    }

    /// Which provider answered, in OpenTelemetry `gen_ai.provider.name` terms
    /// where the route is known; otherwise the transport or the endpoint host.
    pub(crate) fn provider_name(&self) -> String {
        if self.config.parent_stdio { return "parent".into(); }
        if self.fixture.is_some() { return "fixture".into(); }
        if self.config.broker_stdio || self.config.broker_socket.is_some() { return "broker".into(); }
        provider_from_url(&self.config.base_url)
    }

    fn complete_request(&mut self, mut body: Value, preview:&mut dyn FnMut(&str),delivery:Delivery, frames: &[Value], deadline: Option<Instant>) -> Result<Value> {
        self.token_budget_refused = false;
        *self.broker_budget.get_mut()=None;
        #[cfg(feature = "full")]
        if !self.model_calls_enabled { bail!("inference disabled for tool server"); }
        #[cfg(feature = "full")]
        if self.fan.uncertain { bail!("fan usage incomplete; original grant retained; later inference stopped"); }
        // Routing, output and effort belong to validated `options`/Config.
        // Direct HTTP otherwise forwards unknown fields, unlike Responses;
        // reject alternate authority and multiplicity fields on every route.
        let object=body.as_object().context("model request must be an object")?;
        for key in ["model","stream","max_tokens","max_completion_tokens",
            "max_output_tokens","n","best_of","functions","function_call",
            "reasoning_effort","reasoning"] {
            if object.contains_key(key) {bail!("model request cannot override {key}; use granted options");}
        }
        // Per-request options chosen by Lua inside parent-granted ceilings (Full `h.resources`).
        let options = body.as_object_mut().and_then(|o| o.remove("options"));
        let config = match &options {
            Some(options) => self.config.with_options(options)?,
            None => self.config.clone(),
        };
        crate::responses::validate_native_history_route(&body,&config)?;
        if crate::responses::has_hint(&body) && (self.config.parent_stdio
            || self.fixture.is_none() && !self.config.broker_stdio && self.config.broker_socket.is_none()) {
            bail!("Responses cache hints require a native Responses broker (or offline fixture)");
        }
        if self.total_requests() >= self.config.max_requests {
            bail!("model request budget exhausted");
        }
        if self.tokens >= self.config.max_total_tokens {
            self.token_budget_refused = true;
            bail!("model token budget exhausted");
        }
        #[cfg(all(feature = "full", feature = "http"))]
        let images = self.fixture.is_none().then(|| crate::prompt_images::user_image_paths(&body));
        crate::turn_input::strip_metadata(&mut body);
        let messages = body
            .get("messages")
            .and_then(Value::as_array)
            .context("model request requires a message array")?;
        let messages_size = serde_json::to_vec(messages)?.len();
        if messages_size > self.config.context_bytes {
            bail!("model conversation exceeds context limit");
        }
        let request_size = serde_json::to_vec(&body)?.len();
        if request_size > self.config.context_bytes + 64 * 1024 {
            bail!("model request exceeds context and schema envelope");
        }
        // Image bytes have their own envelope; measure text before adding them.
        #[cfg(all(feature = "full", feature = "http"))]
        if let Some(images) = images {
            let brokered = self.config.parent_stdio || self.config.broker_stdio || self.config.broker_socket.is_some();
            crate::prompt_images::attach(&mut body, &self.workspace_root, !brokered, images);
        }
        #[cfg(feature = "full")]
        if !frames.is_empty() {
            let chat = !config.broker_stdio && config.broker_socket.is_none() && !config.parent_stdio;
            let content = &mut body["messages"][1]["content"];
            let text = content.take();
            let mut parts = Vec::new();
            for frame in frames {
                let url = format!("data:image/jpeg;base64,{}",frame.as_str().context("invalid desktop frame")?);
                parts.push(crate::prompt_images::image_part(chat,url));
            }
            *content = crate::prompt_images::user_parts(chat,text,parts);
        }
        self.requests += 1;
        self.last_model.clone_from(&config.model);
        #[cfg(feature = "full")]
        {
            if self.requested_models.len() == 128 { self.requested_models.pop_front(); }
            self.requested_models.push_back(config.model.clone());
        }
        #[cfg(feature = "full")]
        let mcp_exposure = self.mcp_exposure.as_ref();
        let result = if self.config.parent_stdio {
            #[cfg(feature = "full")]
            if let Some(exposure) = mcp_exposure { exposure.record(&body)?; }
            let response =
                crate::stdio_broker::parent_complete(&body, self.config.http_timeout_secs)?;
            if let Some(error) = response.get("error") {
                bail!(
                    "parent model request refused: {}",
                    error.as_str().unwrap_or("invalid response")
                );
            }
            response
        } else if let Some(fixture) = &mut self.fixture {
            let item = fixture.front().context("offline fixture exhausted")?;
            #[cfg(feature = "full")]
            if let Some(exposure) = mcp_exposure { exposure.record(&body)?; }
            let item = item.clone();
            fixture.pop_front();
            if let Some(error) = item.get("error").filter(|value| !value.is_null()) {
                return Ok(json!({"error": error, "requests":self.requests}));
            }
            if item.get("choices").is_some() {
                item
            } else {
                json!({"choices":[{"message":item,"finish_reason":"stop"}]})
            }
        } else if self.config.broker_stdio || self.config.broker_socket.is_some() {
            let request = crate::responses::request(&body, &config)?;
            #[cfg(feature = "full")]
            if let Some(exposure) = mcp_exposure { exposure.record(&body)?; }
            let response = if self.config.broker_stdio {
                crate::stdio_broker::complete(&request, self.config.http_timeout_secs, deadline)?
            } else {
                let path = self.config.broker_socket.as_ref().unwrap();
                let timeout = self.config.http_timeout_secs;
                match delivery {
                    Delivery::Final => crate::responses::broker_complete_until(path,&request,timeout,deadline,true)?,
                    Delivery::Preview => crate::responses::broker_complete_with_preview(path,&request,timeout,preview)?,
                    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
                    Delivery::Desktop => crate::responses::broker_desktop_plan(path,request,timeout,deadline,preview)?,
                }
            };
            if self.config.broker_socket.is_some() {
                *self.broker_budget.get_mut()=response.get("_hrns_budget_status").cloned()
                    .and_then(|status|crate::responses::checked_budget_status(status).ok());
            }
            if let Some(error) = response.get("error").filter(|value| !value.is_null()) {
                return Ok(json!({"error":error,"requests":self.requests}));
            }
            crate::responses::completion(response)?
        } else {
            #[cfg(feature = "http")]
            {
                crate::http_provider::complete(
                    &mut self.agent,
                    &config,
                    &self.workspace_root,
                    body,
                    deadline,
                    #[cfg(feature = "full")]
                    mcp_exposure,
                    #[cfg(all(feature = "full", any(target_os = "macos", test)))]
                    (delivery==Delivery::Desktop).then_some(preview),
                )?
            }
            #[cfg(not(feature = "http"))]
            {
                bail!(
                    "HTTP provider is not compiled in; configure broker_socket or broker_stdio, or rebuild with --features http"
                );
            }
        };
        if let Some(error) = result.get("error").filter(|value| !value.is_null()) {
            return Ok(json!({"error":error,"requests":self.requests}));
        }
        let message = result
            .pointer("/choices/0/message")
            .context("provider returned no message")?;
        if message["role"] != "assistant" {
            bail!("provider message must have assistant role");
        }
        if !message["content"].is_null() && !message["content"].is_string() {
            bail!("only text assistant content is supported");
        }
        if let Some(calls) = message.get("tool_calls").filter(|v| !v.is_null()) {
            let calls = calls.as_array().context("tool_calls must be an array")?;
            if calls.len() > 64 {
                bail!("too many tool calls in one response");
            }
            let mut ids = std::collections::HashSet::new();
            for c in calls {
                let id = c["id"].as_str().context("missing tool call id")?;
                if id.is_empty()
                    || !ids.insert(id)
                    || c["type"] != "function"
                    || !c["function"]["name"].is_string()
                    || !c["function"]["arguments"].is_string()
                {
                    bail!("invalid or duplicate function tool call");
                }
            }
        }
        #[cfg(feature = "full")]
        if let Some(exposure) = mcp_exposure { exposure.confirm()?; }
        let estimated = request_size + frames.iter().filter_map(Value::as_str).map(str::len).sum::<usize>() + serde_json::to_vec(message)?.len();
        let (used,estimated_usage,input)=completion_usage(&result["usage"],estimated,
            result["_hrns_estimated_usage"]==true);
        self.last_measured_input_tokens=input;
        self.charge_tokens(used,estimated_usage);
        self.accounted_requests += 1;
        Ok(json!({
            "message": message,
            "finish_reason": result.pointer("/choices/0/finish_reason"),
            "usage": result.get("usage"),
            "requests": self.total_requests(),
            "tokens": self.tokens,
            "estimated_usage": estimated_usage,
            "estimated_total_tokens": self.tokens_estimated,
            "cumulative_token_overflow":self.cumulative_token_overflow,
            "worker_input_bytes": {"body":request_size,"messages":messages_size,
                "envelope":request_size - messages_size}
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn native_provider_history_cannot_escape_to_direct_http_or_spend_a_fixture() {
        let mut provider=fixture(None);
        let body=json!({"messages":[{"role":"assistant","content":"visible","_hrns_responses_output":[
            {"type":"reasoning","_hrns_anthropic_block":{"model":provider.config.model}}]}]});
        assert!(provider.complete(body).is_err());
        assert_eq!(provider.requests,0);
        assert_eq!(provider.fixture.as_ref().unwrap().len(),1);
    }

    #[test]
    fn decision_authority_fields_refuse_without_spending_calls_or_fixtures() {
        for key in ["tools","tool_choice","functions","function_call","stream",
            "n","best_of","max_tokens","max_completion_tokens","max_output_tokens",
            "reasoning_effort","reasoning","options"] {
            let mut provider=fixture(None);
            provider.config.elastic=json!({"decision":{"models":{"clef":"https://example.invalid/decide"},"max_calls":1}});
            provider.fixture=Some(VecDeque::from([json!({"answers":{"choice":"a"},"usage":{"total_tokens":2}})]));
            let mut request=json!({"model":"clef","state":{"question":"choose"},"questions":{}});
            request[key]=Value::Null;
            let error=provider.decide(request).unwrap_err().to_string();
            assert!(error.contains(&format!("decision request cannot override {key}")),"{error}");
            assert_eq!(provider.decision_calls,0);assert_eq!(provider.tokens,0);
            assert_eq!(provider.fixture.as_ref().unwrap().len(),1);
            let response=provider.decide(json!({"model":"clef","state":{},"questions":{}})).unwrap();
            assert_eq!(response["answers"]["choice"],"a");assert_eq!(provider.decision_calls,1);
        }
    }

    #[test]
    fn decision_input_usage_spends_shared_token_allowance() {
        let mut provider=fixture(None);
        provider.config.elastic=json!({"decision":{"models":{"clef":"https://example.invalid/decide"},"max_calls":2}});
        provider.config.max_total_tokens=8;
        provider.fixture=Some(VecDeque::from([
            json!({"answers":["a"],"usage":{"total_tokens":5}}),
            json!({"answers":["b"],"usage":{"input_tokens":2,"output_tokens":2}}),
        ]));
        let request=json!({"model":"clef","question":"choose"});
        assert_eq!(provider.decide(request.clone()).unwrap()["tokens"],5);
        assert_eq!(provider.budget_status()["token_threshold_remaining"],3);
        provider.decide(request.clone()).unwrap();
        assert_eq!(provider.usage()["tokens"],9);
        assert_eq!(provider.usage()["estimated"],false);
        assert_eq!(provider.budget_status()["token_threshold_remaining"],0);
        assert!(provider.complete(json!({"messages":[]})).is_err());
        assert!(provider.decide(request).is_err());
        assert_eq!(provider.usage()["requests"],0);
        assert_eq!(provider.budget_status()["decision_calls"],2);
    }

    #[test]
    fn contradictory_decision_total_spends_measured_components() {
        for (reported, expected) in [(2, 4000), (5000, 5000)] {
            let mut provider=fixture(None);
            provider.config.elastic=json!({"decision":{"models":{"clef":"https://example.invalid/decide"},"max_calls":2}});
            provider.config.max_total_tokens=4000;
            provider.fixture=Some(VecDeque::from([json!({"answers":["a"],
                "usage":{"total_tokens":reported,"input_tokens":2500,"output_tokens":1500}})]));
            let request=json!({"model":"clef","question":"choose"});
            let response=provider.decide(request.clone()).unwrap();
            assert_eq!(response["tokens"],expected);
            assert_eq!(response["decision_tokens"],expected);
            assert_eq!(response["estimated_usage"],true);
            assert_eq!(provider.usage()["tokens"],expected);
            assert_eq!(provider.usage()["estimated"],true);
            assert_eq!(provider.budget_status()["token_threshold_remaining"],0);
            assert!(provider.complete(json!({"messages":[]})).is_err());
            assert!(provider.decide(request).is_err());
            assert_eq!(provider.usage()["requests"],0);
            assert_eq!(provider.budget_status()["decision_calls"],1);
        }
    }

    #[test]
    fn missing_decision_receipt_retains_estimated_spend() {
        let mut provider=fixture(None);
        provider.config.elastic=json!({"decision":{"models":{"clef":"https://example.invalid/decide"},"max_calls":1}});
        provider.fixture=Some(VecDeque::new());
        let request=json!({"model":"clef","question":"choose"});
        assert!(provider.decide(request).is_err());
        assert_eq!(provider.usage()["estimated"],true);
        assert!(provider.usage()["tokens"].as_u64().unwrap()>0);
        assert_eq!(provider.budget_status()["decision_calls"],1);
        assert_eq!(provider.budget_status()["decision_calls_remaining"],0);
        let mut partial=fixture(None);
        partial.config.elastic=json!({"decision":{"models":{"clef":"https://example.invalid/decide"},"max_calls":1}});
        partial.fixture=Some(VecDeque::from([json!({"answers":["a"],
            "usage":{"input_tokens":3}})]));
        let response=partial.decide(json!({"model":"clef","question":"choose"})).unwrap();
        assert_eq!(response["tokens"],3);
        assert_eq!(response["estimated_usage"],true);
        assert_eq!(partial.usage()["estimated"],true);
    }

    #[test]
    fn worker_input_bytes_describe_serialized_envelope_without_changing_usage() {
        for tools in [json!([]), json!([{"type":"function","function":{"name":"inspect",
            "description":"日本語 guidance","parameters":{"type":"object"}}}])] {
            let mut provider=fixture(Some(json!({"total_tokens":7,"prompt_tokens":5,"completion_tokens":2})));
            let mut body=json!({"messages":[{"role":"user","content":"雪\nquoted \"text\""}],
                "tools":tools,"options":{}});
            let response=provider.complete(body.clone()).unwrap();
            body.as_object_mut().unwrap().remove("options");
            let bytes=&response["telemetry"]["worker_input_bytes"];
            let total=serde_json::to_vec(&body).unwrap().len();
            let messages=serde_json::to_vec(&body["messages"]).unwrap().len();
            assert_eq!(*bytes,json!({"body":total,"messages":messages,"envelope":total-messages}));
            assert_eq!(bytes.as_object().unwrap().len(),3);
            assert_eq!(response["tokens"],7);
            assert_eq!(response["estimated_usage"],false);
            assert!(response.get("worker_input_bytes").is_none());
            assert_eq!(provider.telemetry.summary()["per_request"][0]["worker_input_bytes"],*bytes);
        }
    }

    #[test]
    fn failed_or_unadmitted_requests_do_not_invent_input_byte_receipts() {
        let mut provider=fixture(None);
        assert!(provider.complete(json!({"messages":"invalid"})).is_err());
        assert_eq!(provider.requests,0);
        provider.fixture=Some(VecDeque::from([json!({"choices":[]})]));
        assert!(provider.complete(json!({"messages":[]})).is_err());
        assert_eq!(provider.requests,1);
        let row=&provider.telemetry.summary()["per_request"][0];
        assert_eq!(row["failed"],true);
        assert!(row.get("worker_input_bytes").is_none());
    }

    #[test]
    fn observed_completion_never_reuses_a_row_for_unadmitted_work() {
        let mut provider=fixture(Some(json!({"total_tokens":2})));
        let (success,row)=provider.complete_observed(json!({"messages":[]}));
        assert!(success.is_ok());assert!(row.is_some());
        let (refused,row)=provider.complete_observed(json!({"messages":"invalid"}));
        assert!(refused.is_err());assert!(row.is_none());
        let (failed,row)=provider.complete_observed(json!({"messages":[]}));
        assert!(failed.is_err());assert_eq!(row.unwrap()["failed"],true);
        provider.config.max_requests=provider.requests;
        let (budget,row)=provider.complete_observed(json!({"messages":[]}));
        assert!(budget.is_err());assert!(row.is_none());
    }

    fn fixture(usage: Option<Value>) -> Provider {
        let mut response = json!({"choices":[{"message":{"role":"assistant","content":"Report."},
            "finish_reason":"stop"}]});
        if let Some(value) = usage {
            response["usage"] = value;
        }
        Provider {
            #[cfg(feature = "full")]
            mcp_exposure: None,
            #[cfg(feature = "full")]
            fan: FanAccounting::default(),
            #[cfg(feature = "full")]
            model_calls_enabled: true,
            #[cfg(feature = "http")]
            agent: None,
            #[cfg(feature = "http")]
            workspace_root: PathBuf::new(),
            fixture: Some(VecDeque::from([response])),
            config: Config::default(),
            requests: 0,
            tokens: 0,
            tokens_estimated: false,
            cumulative_token_overflow: false,
            token_budget_refused: false,
            last_measured_input_tokens: None,
            broker_budget: std::cell::RefCell::new(None),
            accounted_requests: 0,
            decision_calls: 0,
            decision_tokens: 0,
            telemetry: telemetry::Telemetry::default(), last_model: String::new(),
            #[cfg(feature = "full")]
            requested_models: VecDeque::new(),
        }
    }

    #[cfg(feature = "full")]
    #[test]
    fn fan_receipts_spend_the_parent_allowance_without_charging_twice() {
        assert!(fixture(None).check_fan_inference().is_ok());
        let mut disabled=fixture(None);disabled.disable_model_calls();
        assert!(disabled.check_fan_inference().unwrap_err().to_string().contains("inference disabled for tool server"));
        let mut provider = fixture(Some(json!({"total_tokens":1})));
        provider.config.max_requests = 10;
        provider.config.max_total_tokens = 100;
        let grant = json!({"max_model_calls":8,"max_tokens":90});
        provider.account_fan(&json!({"requests":2,"tokens":30,"complete":true}), &grant);
        provider.complete(json!({"messages":[{"role":"user","content":"done"}]})).unwrap();
        let usage = provider.usage();
        assert_eq!(usage["requests"],3);
        assert_eq!(usage["tokens"],31);
        assert_eq!(usage["fan_requests"],2);
        assert_eq!(provider.request_counts(), (3, 0));
        assert_eq!(usage["fan_tokens"],30);
        assert_eq!(usage["usage_complete"],true);
        assert_eq!(provider.budget_status()["requests_remaining"],7);
        assert_eq!(provider.budget_status()["token_threshold_remaining"],69);
    }

    #[cfg(feature = "full")]
    #[test]
    fn unknown_fan_usage_retains_the_grant_and_stops_later_inference() {
        for receipt in [Value::Null, json!({"requests":1,"tokens":null,"complete":true}),
            json!({"requests":1,"tokens":2,"complete":false})] {
            let mut provider = fixture(Some(json!({"total_tokens":1})));
            provider.config.max_requests = 3;
            provider.config.max_total_tokens = 50;
            provider.account_fan(&receipt, &json!({"max_model_calls":3,"max_tokens":50}));
            let usage = provider.usage();
            assert_eq!(usage["requests"],3);
            assert_eq!(usage["tokens"],50);
            assert_eq!(usage["estimated"],true);
            assert_eq!(usage["usage_complete"],false);
            assert_eq!(usage["fan_usage_uncertain"],true);
            // Even a smaller unsettled fan grant cannot silently allow later inference.
            provider.config.max_requests = 10;
            provider.config.max_total_tokens = 100;
            let error=provider.complete(json!({"messages":[{"role":"user","content":"no"}]})).unwrap_err();
            assert!(error.to_string().contains("fan usage incomplete"));
            assert!(provider.decide(json!({})).unwrap_err().to_string().contains("fan usage incomplete"));
            assert_eq!(provider.budget_status()["fan_inference_halted"],true);
            assert!(provider.check_fan_inference().unwrap_err().to_string().contains("fan usage incomplete"));
            assert_eq!(provider.decision_calls,0);
            assert_eq!(provider.fixture.as_ref().unwrap().len(),1);
        }
    }

    #[cfg(feature = "full")]
    #[test]
    fn requested_routes_follow_recent_calls_after_the_bounded_history_rolls() {
        let mut provider = fixture(Some(json!({"total_tokens":1})));
        let response = provider.fixture.as_ref().unwrap().front().unwrap().clone();
        provider.fixture = Some(std::iter::repeat_n(response, 130).collect());
        provider.config.max_requests = 200;
        provider.config.max_total_tokens = 1_000_000;
        for _ in 0..130 {
            provider.complete(json!({"messages":[{"role":"user","content":"test"}]})).unwrap();
        }
        let (recent, complete) = provider.requested_model_routes(128, 130);
        assert!(complete);
        assert_eq!(recent, vec![provider.config.model.clone(); 2]);
        let (older, complete) = provider.requested_model_routes(0, 3);
        assert!(!complete);
        assert_eq!(older, vec![provider.config.model.clone()]);
        assert_eq!(provider.requested_models.len(), 128);
    }

    #[test]
    fn conversation_cannot_borrow_schema_space_and_rejection_spends_no_request() {
        let mut provider = fixture(Some(json!({"total_tokens":0})));
        provider.config.context_bytes = 4096;
        let large = json!({"messages":[{"role":"user","content":"あ".repeat(1500)}]});
        assert!(
            provider
                .complete(large)
                .unwrap_err()
                .to_string()
                .contains("conversation")
        );
        assert_eq!(provider.usage()["requests"], 0);
        assert_eq!(provider.fixture.as_ref().unwrap().len(), 1);
        let valid = json!({"messages":[{"role":"user","content":"small"}],
                          "tools":[{"description":"schema".repeat(9000)}]});
        assert!(provider.complete(valid).is_ok());
        assert_eq!(provider.usage()["requests"], 1);
    }

    #[test]
    fn request_authority_overrides_refuse_before_budget_or_fixture_consumption() {
        for key in ["model","stream","max_tokens","max_completion_tokens",
            "max_output_tokens","n","best_of","functions","function_call",
            "reasoning_effort","reasoning"] {
            let mut provider=fixture(Some(json!({"total_tokens":1})));
            let mut body=json!({"messages":[]});body[key]=json!(null);
            let error=provider.complete(body).unwrap_err().to_string();
            assert!(error.contains(&format!("model request cannot override {key}")),"{error}");
            assert_eq!(provider.requests,0);assert_eq!(provider.fixture.as_ref().unwrap().len(),1);
            provider.complete(json!({"messages":[]})).unwrap();
        }
    }

    #[test]
    fn cumulative_overflow_is_qualified_for_completion_and_decision_counters() {
        let mut provider=fixture(Some(json!({"total_tokens":1})));
        provider.config.max_total_tokens=usize::MAX;
        let mut large=provider.fixture.as_ref().unwrap()[0].clone();
        large["usage"]=json!({"total_tokens":usize::MAX,"input_tokens":usize::MAX-1,"output_tokens":1});
        provider.fixture.as_mut().unwrap().push_back(large);
        provider.complete(json!({"messages":[]})).unwrap();
        let response=provider.complete(json!({"messages":[]})).unwrap();
        assert_eq!(response["tokens"],usize::MAX);
        assert_eq!(response["estimated_usage"],false);
        assert_eq!(response["estimated_total_tokens"],true);
        assert_eq!(response["cumulative_token_overflow"],true);
        assert!(provider.budget_status()["last_measured_input_tokens"].is_null());
        assert_eq!(provider.usage()["estimated"],true);
        assert!(provider.complete(json!({"messages":[]})).is_err());
        let mut decision=fixture(None);
        decision.config.max_total_tokens=usize::MAX;
        decision.config.elastic=json!({"decision":{"models":{"clef":"https://example.invalid/decide"},"max_calls":3}});
        decision.fixture=Some(VecDeque::from([json!({"answers":{},"usage":{"total_tokens":1}}),
            json!({"answers":{},"usage":{"total_tokens":usize::MAX}})]));
        decision.decide(json!({"model":"clef"})).unwrap();
        let response=decision.decide(json!({"model":"clef"})).unwrap();
        assert_eq!(response["decision_tokens"],usize::MAX);
        assert_eq!(response["estimated_usage"],false);
        assert_eq!(response["estimated_total_tokens"],true);
        assert_eq!(decision.budget_status()["cumulative_token_overflow"],true);
        assert_eq!(decision.usage()["estimated"],true);
        assert!(decision.decide(json!({"model":"clef"})).is_err());
    }

    #[test]
    fn a_failed_request_is_not_reported_as_complete_zero_usage() {
        let mut provider = fixture(None);
        provider.fixture = Some(VecDeque::new());
        assert!(provider.complete(json!({"messages":[]})).is_err());
        assert_eq!(provider.usage()["requests"], 1);
        assert_eq!(provider.usage()["unaccounted_requests"], 1);
        assert_eq!(provider.usage()["usage_complete"], false);
    }

    #[test]
    fn invalid_or_missing_usage_is_estimated_and_still_consumes_budget() {
        let usages = [
            None,
            Some(Value::Null),
            Some(json!({})),
            Some(json!({"total_tokens":null})),
            Some(json!({"total_tokens":-1})),
            Some(json!({"total_tokens":1.5})),
            Some(json!({"total_tokens":true})),
            Some(json!({"total_tokens":"7"})),
            Some(json!({"total_tokens":[]})),
        ];
        for usage in usages {
            let mut provider = fixture(usage);
            let before = provider.budget_status();
            let response = provider.complete(json!({"messages":[]})).unwrap();
            assert_eq!(response["estimated_usage"], true);
            assert_eq!(response["estimated_total_tokens"], true);
            assert_eq!(provider.budget_status()["estimated_total_tokens"], true);
            assert!(response["tokens"].as_u64().unwrap() > 0);
            assert!(
                provider.budget_status()["token_threshold_remaining"]
                    .as_u64()
                    .unwrap()
                    < before["token_threshold_remaining"].as_u64().unwrap()
            );
            assert_eq!(response["requests"], 1);
        }
    }

    #[test]
    fn reported_nonnegative_integer_usage_remains_measured() {
        for count in [0, 7] {
            let mut provider = fixture(Some(json!({"total_tokens":count})));
            let response = provider.complete(json!({"messages":[]})).unwrap();
            assert_eq!(response["estimated_usage"], false);
            assert_eq!(response["estimated_total_tokens"], false);
            assert_eq!(response["tokens"], count);
            assert_eq!(response["usage"]["total_tokens"], count);
        }
    }

    #[test]
    fn completion_receipts_keep_component_floors_and_refuse_uncertain_refunds() {
        for (usage,used,estimated,input) in [
            (json!({"total_tokens":2,"input_tokens":2500,"output_tokens":1500}),4000,true,None),
            (json!({"total_tokens":5000,"input_tokens":2500,"output_tokens":1500}),5000,true,None),
            (json!({"prompt_tokens":19,"completion_tokens":2}),21,false,Some(19)),
            (json!({"total_tokens":21,"prompt_tokens":19,"completion_tokens":2}),21,false,Some(19)),
            (json!({"total_tokens":21,"input_tokens":19,"output_tokens":2,"prompt_tokens":18,"completion_tokens":2}),21,true,None),
            (json!({"total_tokens":3,"input_tokens":19}),19,true,None),
            (json!({"input_tokens":1000}),1000,true,None),
            (json!({"total_tokens":"bad","input_tokens":19,"output_tokens":2}),21,true,None),
            (json!({"total_tokens":21,"input_tokens":19,"output_tokens":2,"output_tokens_details":{"reasoning_tokens":2}}),21,false,Some(19)),
        ] {
            assert_eq!(completion_usage(&usage,100,false),(used,estimated,input),"{usage}");
        }
        let huge=json!({"input_tokens":u64::MAX,"output_tokens":u64::MAX});
        assert_eq!(completion_usage(&huge,100,false),(usize::MAX,true,None));
        let mut provider=fixture(Some(json!({"total_tokens":2,"prompt_tokens":2500,"completion_tokens":1500})));
        provider.config.max_total_tokens=4000;
        let response=provider.complete(json!({"messages":[]})).unwrap();
        assert_eq!(response["tokens"],4000);assert_eq!(response["estimated_usage"],true);
        assert_eq!(provider.budget_status()["token_threshold_remaining"],0);
        assert!(provider.complete(json!({"messages":[]})).unwrap_err().to_string().contains("model token budget exhausted"));
        assert!(provider.token_budget_refused());
        assert_eq!(provider.requests,1);
    }

    #[test]
    fn last_input_reserve_uses_only_consistent_measured_usage() {
        let mut provider = fixture(Some(json!({"total_tokens":21,"input_tokens":19,"output_tokens":2})));
        assert!(provider.budget_status()["last_measured_input_tokens"].is_null());
        provider.complete(json!({"messages":[]})).unwrap();
        assert_eq!(provider.budget_status()["last_measured_input_tokens"], 19);
        let mut inconsistent = fixture(Some(json!({"total_tokens":3,"input_tokens":19})));
        inconsistent.complete(json!({"messages":[]})).unwrap();
        assert!(inconsistent.budget_status()["last_measured_input_tokens"].is_null());
        let mut estimated = fixture(Some(json!({"total_tokens":21,"input_tokens":19})));
        estimated.fixture.as_mut().unwrap()[0]["_hrns_estimated_usage"] = json!(true);
        estimated.complete(json!({"messages":[]})).unwrap();
        assert!(estimated.budget_status()["last_measured_input_tokens"].is_null());
    }

    #[test]
    fn reported_responses_cannot_clear_estimates_from_the_worker_total() {
        let mut provider = fixture(None);
        let measured = fixture(Some(json!({"total_tokens":7}))).fixture.unwrap();
        provider.fixture.as_mut().unwrap().extend(measured);
        assert_eq!(provider.budget_status()["estimated_total_tokens"], false);
        let estimated = provider.complete(json!({"messages":[]})).unwrap();
        let reported = provider.complete(json!({"messages":[]})).unwrap();
        assert_eq!(reported["estimated_usage"], false);
        assert_eq!(reported["estimated_total_tokens"], true);
        assert_eq!(
            reported["tokens"].as_u64().unwrap(),
            estimated["tokens"].as_u64().unwrap() + 7
        );
        assert_eq!(provider.budget_status()["estimated_total_tokens"], true);
    }

    #[cfg(unix)]
    #[test]
    fn worker_budget_uses_the_smaller_live_broker_remainder() {
        use std::{io::{Read,Write},os::unix::net::UnixListener,
            sync::atomic::{AtomicUsize,Ordering},thread};
        static NEXT:AtomicUsize=AtomicUsize::new(0);
        let directory=std::env::temp_dir().join(format!("hrns-budget-status-{}-{}",
            std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));
        std::fs::create_dir(&directory).unwrap();
        let path=directory.join("budget.sock");
        let listener=UnixListener::bind(&path).unwrap();
        let server=thread::spawn(move || {
            let (mut stream,_)=listener.accept().unwrap();
            let mut prefix=[0u8;4];stream.read_exact(&mut prefix).unwrap();
            let mut request=vec![0;u32::from_be_bytes(prefix) as usize];
            stream.read_exact(&mut request).unwrap();
            assert_eq!(serde_json::from_slice::<Value>(&request).unwrap(),
                json!({"hrns_control":"budget_status"}));
            let response=serde_json::to_vec(&json!({"hrns_control":"budget_status",
                "requests_remaining":3,"token_threshold_remaining":7000,
                "estimated_total_tokens":true,"halted":true,"wall_time_remaining_ms":12000})).unwrap();
            stream.write_all(&(response.len() as u32).to_be_bytes()).unwrap();
            stream.write_all(&response).unwrap();
        });
        let mut provider=fixture(Some(json!({"total_tokens":5})));
        provider.config.broker_socket=Some(path);
        let budget=provider.budget_status();
        assert_eq!(budget["requests_remaining"],3);
        assert_eq!(budget["token_threshold_remaining"],7000);
        assert_eq!(budget["broker_estimated_total_tokens"],true);
        assert_eq!(budget["broker_halted"],true);
        assert_eq!(budget["wall_time_remaining_ms"],12000);
        server.join().unwrap();
        std::fs::remove_dir_all(directory).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn settled_broker_reply_replaces_repeated_budget_socket_queries() {
        use std::{io::{Read,Write},os::unix::net::UnixListener,
            sync::{atomic::{AtomicUsize,Ordering},mpsc},thread};
        static NEXT:AtomicUsize=AtomicUsize::new(0);
        let directory=std::env::temp_dir().join(format!("hrns-budget-reply-{}-{}",
            std::process::id(),NEXT.fetch_add(1,Ordering::Relaxed)));
        std::fs::create_dir(&directory).unwrap();
        let path=directory.join("budget.sock");
        let listener=UnixListener::bind(&path).unwrap();
        let (check,ready)=mpsc::channel();
        let server=thread::spawn(move || {
            for (index,remaining) in [(0,3),(1,2)] {
                let (mut stream,_)=listener.accept().unwrap();
                let mut prefix=[0u8;4];stream.read_exact(&mut prefix).unwrap();
                let mut request=vec![0;u32::from_be_bytes(prefix) as usize];
                stream.read_exact(&mut request).unwrap();
                let request:Value=serde_json::from_slice(&request).unwrap();
                if index==0 {assert_eq!(request,json!({"hrns_control":"budget_status"}));}
                else {assert!(request["model"].is_string());}
                let status=json!({"hrns_control":"budget_status",
                    "requests_remaining":remaining,"token_threshold_remaining":7000,
                    "estimated_total_tokens":false});
                let response=if index==0 {status.clone()} else {
                    json!({"status":"completed","output":[],"usage":{"total_tokens":7},
                        "_hrns_budget_status":status})
                };
                let bytes=serde_json::to_vec(&response).unwrap();
                stream.write_all(&(bytes.len() as u32).to_be_bytes()).unwrap();
                stream.write_all(&bytes).unwrap();
            }
            ready.recv().unwrap();
            listener.set_nonblocking(true).unwrap();
            assert_eq!(listener.accept().unwrap_err().kind(),std::io::ErrorKind::WouldBlock);
        });
        let mut provider=fixture(None);
        provider.fixture=None;
        provider.config.model="fixture".into();
        provider.config.broker_socket=Some(path);
        for _ in 0..7 {
            assert_eq!(provider.budget_status()["broker_requests_remaining"],3);
        }
        provider.complete(json!({"messages":[]})).unwrap();
        for _ in 0..7 {
            assert_eq!(provider.budget_status()["broker_requests_remaining"],2);
        }
        check.send(()).unwrap();
        server.join().unwrap();
        std::fs::remove_dir_all(directory).unwrap();
    }
}
