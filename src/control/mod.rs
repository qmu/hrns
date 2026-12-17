//! Native controller state, OAuth refresh and bounded Unix inference broker.
use crate::error;
#[cfg(feature = "native-oauth")]
mod identity;
#[cfg(feature = "native-oauth")]
pub(crate) mod inference;
#[cfg(feature = "native-oauth")]
mod input_layout;
#[cfg(feature = "native-oauth")]
pub(crate) mod idle_transport;
#[cfg(feature = "native-oauth")]
pub(crate) mod json;
#[cfg(feature = "native-oauth")]
mod login;
#[cfg(feature = "native-oauth")]
pub(crate) mod connections;
#[cfg(feature = "native-oauth")]
mod oauth;
#[cfg(feature = "native-oauth")]
pub(crate) use oauth::encode_form_component;
#[cfg(feature = "native-oauth")]
mod server;
#[cfg(feature = "native-oauth")]
mod gemini;
#[cfg(feature = "native-oauth")]
mod computer;
#[cfg(feature = "evaluation-compat")]
mod gateway;
#[cfg(feature = "evaluation-compat")]
mod messages;
#[cfg(all(feature = "native-oauth", not(feature = "evaluation-compat")))]
#[path = "messages_disabled.rs"]
mod messages;
#[cfg(feature = "evaluation-compat")]
mod recovery_barrier;
#[cfg(feature = "evaluation-compat")]
mod native_recovery_barrier;
#[cfg(feature = "evaluation-compat")]
mod profiles;
#[cfg(all(feature = "native-oauth", not(feature = "evaluation-compat")))]
#[path = "profiles_disabled.rs"]
mod profiles;
#[cfg(feature = "evaluation-compat")]
mod portable;
#[cfg(all(feature = "native-oauth", not(feature = "evaluation-compat")))]
#[path = "portable_disabled.rs"]
mod portable;
#[cfg(all(test, feature = "evaluation-compat"))]
mod portable_fixture;
#[cfg(feature = "evaluation-compat")]
mod delivery;
#[cfg(feature = "native-oauth")]
pub(crate) mod stream;
#[cfg(feature = "native-oauth")]
pub(crate) mod anthropic;
pub(crate) mod gemini_route;
#[cfg(feature = "native-oauth")]
mod claude_mcp;

#[cfg(feature = "native-oauth")]
static STOP: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
#[cfg(feature = "native-oauth")]
fn stopped() -> bool {
    STOP.load(std::sync::atomic::Ordering::Relaxed)
}
#[cfg(feature = "native-oauth")]
extern "C" fn stop_handler(_: libc::c_int) {
    STOP.store(true, std::sync::atomic::Ordering::Relaxed);
}
#[cfg(feature = "native-oauth")]
fn install_stop_handlers() -> Result<()> {
    unsafe {
        let mut action: libc::sigaction = std::mem::zeroed();
        action.sa_sigaction = stop_handler as *const () as usize;
        libc::sigemptyset(&mut action.sa_mask);
        for signal in [libc::SIGTERM, libc::SIGINT] {
            if libc::sigaction(signal, &action, std::ptr::null_mut()) != 0 {
                return Err(std::io::Error::last_os_error().into());
            }
        }
    }
    Ok(())
}
pub(crate) mod store;

use error::{Context, Result};
use serde_json::{Value, json};
use std::{
    path::PathBuf,
    time::{SystemTime, UNIX_EPOCH},
};
use store::Store;

fn text(value: &Value, key: &str) -> bool {
    value
        .get(key)
        .and_then(Value::as_str)
        .is_some_and(|s| !s.is_empty())
}

fn status(store: &Store) -> Result<Value> {
    let account = store.load("account.json")?;
    let pause = store.load("inference-pause.json")?;
    let usage_paused = match pause.as_ref() {
        Some(value) => value
            .get("paused")
            .and_then(Value::as_bool)
            .context("invalid usage pause")?,
        None => false,
    };
    let mut signed_in = false;
    let mut reauthentication_required = false;
    let mut refresh_needed = false;
    let mut inference_scope = false;
    if let Some(account) = account {
        if !account.is_object() {
            bail!("invalid account state");
        }
        reauthentication_required = match account.get("reauthentication_required") {
            Some(value) => value.as_bool().context("invalid reauthentication flag")?,
            None => false,
        };
        if !reauthentication_required {
            if !["client_id", "subject", "access_token", "refresh_token"]
                .iter()
                .all(|k| text(&account, k))
            {
                bail!("incomplete account state");
            }
            let expires = account
                .get("expires_at")
                .and_then(Value::as_f64)
                .context("invalid account expiry")?;
            let scopes = account
                .get("scopes")
                .and_then(Value::as_array)
                .context("invalid account scopes")?;
            if !scopes.iter().all(Value::is_string) {
                bail!("invalid account scope values");
            }
            let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs_f64();
            signed_in = true;
            refresh_needed = expires <= now + 120.;
            inference_scope = ["openid", "resource.invoke", "chatgpt.tokens.use.direct"]
                .iter()
                .all(|required| scopes.iter().any(|s| s.as_str() == Some(required)));
        }
    }
    let cloudflare_configured = store.load("cloudflare.json")?.as_ref()
        .map(cloudflare_credentials).transpose()?.is_some();
    let openrouter_configured = store.load("openrouter.json")?.as_ref()
        .map(openrouter_key).transpose()?.is_some();
    Ok(
        json!({"openrouter_configured":openrouter_configured,"cloudflare_configured":cloudflare_configured,"signed_in":signed_in,"reauthentication_required":reauthentication_required,
        "refresh_needed":refresh_needed,"inference_scope":inference_scope,"usage_paused":usage_paused}),
    )
}

fn openrouter_key(value: &Value) -> Result<&str> {
    value["api_key"].as_str().filter(|key| !key.is_empty() && key.len() <= 512
        && key.bytes().all(|b| b.is_ascii_graphic())).context("invalid OpenRouter API key")
}

fn cloudflare_credentials(value: &Value) -> Result<(&str, &str)> {
    let id = value["account_id"].as_str().filter(|id| !id.is_empty() && id.len() <= 64
        && id.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_".contains(&b)))
        .context("invalid Cloudflare account ID")?;
    let token = value["api_token"].as_str().filter(|t| !t.is_empty() && t.len() <= 512
        && t.bytes().all(|b| b.is_ascii_graphic())).context("invalid Cloudflare API token")?;
    Ok((id, token))
}

pub fn entry(mut args: impl Iterator<Item = String>) -> Result<()> {
    let command = args
        .next()
        .context("use hrns-control status or resume-usage")?;
    #[cfg(feature = "native-oauth")]
    if command == "mcp-bridge" { return claude_mcp::bridge(args); }
    if command == "serve" || command == "gateway" {
        #[cfg(not(feature = "evaluation-compat"))]
        if command == "gateway" { bail!("evaluation gateway is not compiled in; rebuild with evaluation-compat"); }
        #[cfg(feature = "native-oauth")]
        {
            #[cfg(feature = "evaluation-compat")]
            let (args,barrier)=if command=="gateway" {recovery_barrier::options(args)?} else {(args.collect(),None)};
            #[cfg(not(feature = "evaluation-compat"))]
            let args:Vec<String>=args.collect();
            let (auth, run, policy, recover, parent, budget_directory) = server::options(args.into_iter())?;
            #[cfg(feature = "evaluation-compat")]
            if command == "gateway" {
                if recover || parent.is_some() || budget_directory.is_some() { bail!("gateway excludes socket recovery, parent-pid and separate budget options"); }
                return gateway::serve(auth, run, policy,barrier);
            }
            if messages::selected(&policy) {bail!("native Messages profile requires gateway");}
            return server::serve(auth, run, policy, recover, parent, budget_directory);
        }
        #[cfg(not(feature = "native-oauth"))]
        bail!("native OAuth is not compiled in");
    }
    if command == "--help" || command == "-h" {
        if cfg!(feature = "native-oauth") {
            if !cfg!(feature = "evaluation-compat") {
                println!("hrns-control <status|resume-usage|refresh|login|login-anthropic|login-gemini|login-openai|login-cloudflare|login-openrouter> [--auth-dir PATH]\nhrns-control serve --run-dir PATH --model MODEL [--budget-dir PATH] [--models JSON_ARRAY] [--efforts JSON_ARRAY] [--decision JSON_OBJECT] [--auth-dir PATH] [--effort default|low|medium|high|xhigh|max] [--reasoning-summary auto] [--verbosity low|medium|high] [--max-requests N] [--max-tokens N] [--max-output-tokens N] [--input-token-bound N] [--anthropic-thinking adaptive|disabled] [--timeout SECONDS] [--total-timeout SECONDS] [--recover-stale-socket]\nLogin, refresh and inference run natively. Login prints a browser authorization URL. Evaluation gateway requires evaluation-compat.");
                return Ok(());
            }
            println!(
                "hrns-control <status|resume-usage|refresh|login|login-anthropic|login-gemini|login-openai|login-cloudflare|login-openrouter> [--auth-dir PATH]\nhrns-control serve --run-dir PATH --model MODEL [--budget-dir PATH] [--models JSON_ARRAY] [--efforts JSON_ARRAY] [--decision JSON_OBJECT] [--auth-dir PATH] [--effort default|low|medium|high|xhigh|max] [--reasoning-summary auto] [--verbosity low|medium|high] [--max-requests N] [--max-tokens N] [--max-output-tokens N] [--input-token-bound N] [--anthropic-thinking adaptive|disabled] [--timeout SECONDS] [--total-timeout SECONDS] [--recover-stale-socket] [--request-profile hrns-strict-v1|opencode-mcp-v2|opencode-native-v1|codex-native-v1|codex-common-mcp-v1|codex-anthropic-text-mcp-v1|pi-anthropic-text-v1|opencode-anthropic-text-v1|claude-messages-v1]\nhrns-control gateway accepts the same model/budget options as serve and writes a private http-access.json (strict hrns by default; explicit client profiles; buffered validated client SSE events). Native claude-messages-v1 requires gateway, explicit thinking/input bound and exact optional --messages-beta / --messages-browser-access true grants; preserves original native JSON/SSE with a 256 KiB response buffer.\nPortable codex-anthropic-text-mcp-v1 requires one Claude model, disabled thinking and explicit input/output bounds; rejects opaque history and returns text/tool-only Responses.\n--input-token-bound freezes a parent-proved input allowance for a single direct Anthropic model; reserves input plus unchanged output and halts on unknown usage.\nLogin, refresh and inference run natively. Login prints a browser authorization URL."
            );
        } else {
            println!(
                "hrns-control <status|resume-usage> [--auth-dir PATH]\nNative local state only; build with native-oauth for refresh. Build with native-oauth for native login and inference."
            );
        }
        return Ok(());
    }
    if !matches!(
        command.as_str(),
        "status" | "resume-usage" | "refresh" | "login" | "login-anthropic" | "login-gemini" | "login-openai" | "login-cloudflare" | "login-openrouter" | "logout"
    ) {
        bail!("unsupported native controller command");
    }
    let mut args = args.peekable();
    if matches!(command.as_str(), "login" | "login-anthropic" | "login-gemini" | "login-openai" | "login-cloudflare" | "login-openrouter")
        && matches!(args.peek().map(String::as_str), Some("--help" | "-h"))
    {
        args.next();
        if args.next().is_some() { bail!("unexpected argument after help"); }
        println!("hrns control {command} [--auth-dir PATH]");
        if command == "login" {
            println!("ChatGPT アカウントをブラウザで認証します。期限が切れたら同じコマンドで新しい認証を開始できます。");
        } else if command == "login-openrouter" {
            println!("Jev の判定に使う OpenRouter API キーを標準入力から読み込みます。対話端末では入力を表示しません。");
        } else if command == "login-cloudflare" {
            println!("Cloudflare のアカウント ID と API トークンを標準入力から順に 1 行ずつ読み込みます。対話端末では入力を表示しません。");
        } else if command == "login-gemini" {
            println!("Gemini API キーを標準入力から読み込みます。");
        } else if command == "login-openai" {
            println!("OpenAI API キーを標準入力から読み込みます。computer use の要求だけに使います（従量課金）。");
        } else {
            println!("Anthropic API キーを標準入力から読み込みます。対話端末では入力は表示されません。");
        }
        println!("既定の保存先は ~/.local/share/hrns-control/auth です。");
        if cfg!(feature = "full") && !matches!(command.as_str(), "login-cloudflare" | "login-openrouter") {
            println!("セッション画面では /login で接続先を追加し、/accounts で切り替えられます。");
        }
        if !cfg!(feature = "native-oauth") { println!("この接続には native-oauth 機能が必要です。"); }
        return Ok(());
    }
    if matches!(command.as_str(), "refresh" | "login" | "login-anthropic" | "login-gemini" | "login-openai" | "login-cloudflare" | "login-openrouter") && !cfg!(feature = "native-oauth") {
        bail!("native OAuth is not compiled in");
    }
    let mut directory = None;
    if let Some(option) = args.next() {
        if option != "--auth-dir" {
            bail!("expected --auth-dir PATH");
        }
        directory = Some(PathBuf::from(
            args.next().context("auth directory missing")?,
        ));
    }
    if args.next().is_some() {
        bail!("unexpected argument");
    }
    let directory = match directory {
        Some(directory) => directory,
        None => std::env::var_os("HOME")
            .map(PathBuf::from)
            .context("set HOME or --auth-dir")?
            .join(".local/share/hrns-control/auth"),
    };
    if matches!(command.as_str(), "login-anthropic" | "login-gemini" | "login-openai" | "login-cloudflare" | "login-openrouter") {
        let openrouter = command == "login-openrouter";
        let cloudflare = command == "login-cloudflare";
        let gemini = command == "login-gemini";
        let openai = command == "login-openai";
        // The key is read from stdin with terminal echo off, stored only in the
        // parent's protected auth store, and never printed.
        use std::io::{BufRead, Read};
        let tty = unsafe { libc::isatty(0) } == 1;
        let mut saved: libc::termios = unsafe { std::mem::zeroed() };
        if tty {
            unsafe {
                if libc::tcgetattr(0, &mut saved) != 0 {bail!("cannot read terminal settings");}
                let mut quiet = saved;
                quiet.c_lflag &= !libc::ECHO;
                if libc::tcsetattr(0, libc::TCSANOW, &quiet) != 0 {bail!("cannot hide key input");}
            }
        }
        let mut input = std::io::stdin().lock();
        let mut read = |label: &str| -> Result<String> {
            if tty { eprint!("{label} (input hidden): "); }
            let mut line = String::new();
            (&mut input).take(1025).read_line(&mut line)?;
            if tty { eprintln!(); }
            if line.len() > 1024 { bail!("credential input too long"); }
            Ok(line.trim().to_owned())
        };
        let result = if cloudflare {
            read("Cloudflare account ID").and_then(|id| read("Cloudflare API token").map(|token| (Some(id), token)))
        } else {
            read(if openrouter { "OpenRouter API key" } else if gemini { "Gemini API key" } else if openai { "OpenAI API key" } else { "Anthropic API key" })
                .map(|key| (None, key))
        };
        if tty { unsafe { libc::tcsetattr(0, libc::TCSANOW, &saved); } }
        let (account, line) = result?;
        // Open (and lock) the store only after input: a prompt left open must not block other agents.
        let store = Store::open(&directory)?;
        let key = line.as_str();
        if let Some(id) = account {
            let value = json!({"account_id":id, "api_token":key});
            cloudflare_credentials(&value)?;
            store.save("cloudflare.json", &value)?;
            println!("Cloudflare credentials stored.");
            return Ok(());
        }
        if openrouter {
            let value = json!({"api_key":key});
            openrouter_key(&value)?;
            store.save("openrouter.json", &value)?;
            println!("OpenRouter API key stored.");
            return Ok(());
        }
        if openai {
            if !computer::valid_api_key(key) { bail!("that does not look like an OpenAI API key (sk-...)"); }
            store.save("openai.json", &json!({"api_key":key}))?;
            println!("OpenAI API key stored; computer use requests now use it (pay-as-you-go).");
            return Ok(());
        }
        if gemini {
            if key.is_empty() || key.len()>512 || !key.bytes().all(|b| b.is_ascii_graphic()) { bail!("invalid Gemini API key"); }
            store.save("gemini.json", &json!({"api_key":key}))?;
            println!("Gemini API key stored.");
            return Ok(());
        }
        if !key.starts_with("sk-ant-") || key.len() > 512 || key.chars().any(|c| c.is_whitespace() || c.is_control()) {
            bail!("that does not look like an Anthropic API key (sk-ant-...)");
        }
        store.save("anthropic.json", &json!({"api_key":key}))?;
        println!("Anthropic API key stored; claude-* models now use the Anthropic Messages route.");
        return Ok(());
    }
    let store = Store::open(&directory)?;
    if command == "login" {
        #[cfg(feature = "native-oauth")]
        {
            return login::login(&store);
        }
        #[cfg(not(feature = "native-oauth"))]
        bail!("rebuild with native-oauth for login");
    }
    if command == "logout" {
        #[cfg(feature = "native-oauth")]
        {
            store.remove("account.json")?;
            store.remove("anthropic.json")?;
            store.remove("gemini.json")?;
            store.remove("openai.json")?;
            store.remove("cloudflare.json")?;
            store.remove("openrouter.json")?;
            println!("Stored credentials removed.");
            return Ok(());
        }
        #[cfg(not(feature = "native-oauth"))]
        bail!("rebuild with native-oauth for logout");
    }
    if command == "refresh" {
        #[cfg(feature = "native-oauth")]
        {
            let refreshed = oauth::refresh(&store, &mut oauth::Http::new())?;
            println!(
                "{}",
                json!({"refreshed":refreshed,"status":status(&store)?})
            );
            return Ok(());
        }
        #[cfg(not(feature = "native-oauth"))]
        bail!("rebuild with native-oauth for credential refresh");
    }
    if command == "resume-usage" {
        store.save("inference-pause.json", &json!({"paused":false}))?;
        println!("Operator cleared the local usage pause; provider limits still apply.");
    } else {
        println!("{}", status(&store)?);
    }
    Ok(())
}
