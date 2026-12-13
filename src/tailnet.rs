//! `hrns --web --tailnet`: show the Web UI to the person's own tailnet.
//!
//! hrns still listens only on 127.0.0.1. It runs `tailscale serve` in the
//! foreground as its child, so Tailscale terminates HTTPS with the machine's
//! MagicDNS certificate and forwards to the local port; the serve entry exists
//! only while that child lives. Funnel (the public internet) is never used, an
//! HTTPS port already served is never replaced, and the capability URL is still
//! required on top of tailnet membership.
use crate::error::{Context, Result};
use serde_json::Value;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

const MAC_APP: &str = "/Applications/Tailscale.app/Contents/MacOS/Tailscale";

fn cli() -> Result<PathBuf> {
    let on_path = std::env::var_os("PATH").into_iter()
        .flat_map(|path| std::env::split_paths(&path).collect::<Vec<_>>())
        .map(|dir| dir.join("tailscale"))
        .find(|candidate| candidate.is_file());
    on_path.or_else(|| Some(PathBuf::from(MAC_APP)).filter(|path| path.is_file()))
        .context("tailscale コマンドが見つかりません。Tailscale を入れてから --tailnet を使ってください。")
}

fn json(cli: &PathBuf, args: &[&str]) -> Result<Value> {
    let output = Command::new(cli).args(args).stdin(Stdio::null()).stderr(Stdio::null()).output()
        .context("tailscale を実行できませんでした")?;
    if !output.status.success() {
        crate::bail!("tailscale {} が失敗しました", args.join(" "));
    }
    crate::json_bounds::parse(&output.stdout)
}

/// This machine's MagicDNS name, when Tailscale is connected.
pub(crate) fn host_name(status: &Value) -> Result<String> {
    if status["BackendState"] != "Running" {
        crate::bail!("Tailscale が接続されていません（状態: {}）。接続してからもう一度どうぞ。",
            status["BackendState"].as_str().unwrap_or("不明"));
    }
    let name = status["Self"]["DNSName"].as_str().unwrap_or("").trim_end_matches('.').to_ascii_lowercase();
    if name.is_empty() || !name.contains('.') {
        crate::bail!("この tailnet で MagicDNS の名前がありません。管理画面で MagicDNS と HTTPS 証明書を有効にしてください。");
    }
    Ok(name)
}

/// The port asked for, or for 0: 443 when free, else the first free port from 8444.
pub(crate) fn choose_port(serve_status: &Value, asked: u16) -> Result<u16> {
    if asked != 0 {
        port_free(serve_status, asked)?;
        return Ok(asked);
    }
    std::iter::once(443).chain(8444..=8543).find(|port| port_free(serve_status, *port).is_ok())
        .context("tailnet で空いている HTTPS ポートが見つかりません。--tailnet-port で選んでください。")
}

/// Whether `tailscale serve` uses this port, in the background or in any foreground session.
pub(crate) fn served(serve_status: &Value, port: u16) -> bool {
    let key = port.to_string();
    serve_status["TCP"].get(&key).is_some()
        || serve_status["Foreground"].as_object().is_some_and(|sessions|
            sessions.values().any(|session| session["TCP"].get(&key).is_some()))
}

/// Refuse an HTTPS port that `tailscale serve` already uses for something else.
pub(crate) fn port_free(serve_status: &Value, port: u16) -> Result<()> {
    if served(serve_status, port) {
        crate::bail!("tailnet の HTTPS ポート {port} はすでに tailscale serve で使われています。\
            --tailnet-port で別のポートを選ぶか、`tailscale serve status` で確認してください。");
    }
    Ok(())
}

pub(crate) struct Serve {
    child: Child,
    pub(crate) origin: String,
}

impl Serve {
    /// Start serving 127.0.0.1:`local` at https://MAGICDNS[:`port`] for this tailnet only (`port` 0: choose).
    pub(crate) fn start(local: u16, port: u16) -> Result<Self> {
        let cli = cli()?;
        let name = host_name(&json(&cli, &["status", "--json"])?)?;
        let port = choose_port(&json(&cli, &["serve", "status", "--json"])?, port)?;
        let mut child = Command::new(&cli)
            .arg("serve").arg(format!("--https={port}")).arg(format!("http://127.0.0.1:{local}"))
            .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::piped())
            .spawn().context("tailscale serve を起動できませんでした")?;
        // Wait until the entry is visible, or the child has given up.
        let until = Instant::now() + Duration::from_secs(10);
        loop {
            if let Some(status) = child.try_wait()? {
                let mut detail = String::new();
                if let Some(mut stderr) = child.stderr.take() {
                    use std::io::Read;
                    let _ = (&mut stderr).take(4096).read_to_string(&mut detail);
                }
                crate::bail!("tailscale serve が終了しました（{status}）: {}", detail.trim());
            }
            if json(&cli, &["serve", "status", "--json"]).is_ok_and(|status| served(&status, port)) {
                break;
            }
            if Instant::now() > until {
                let _ = child.kill();
                let _ = child.wait();
                crate::bail!("tailscale serve の準備が 10 秒で終わりませんでした");
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        let origin = if port == 443 { format!("https://{name}") } else { format!("https://{name}:{port}") };
        Ok(Self { child, origin })
    }

    /// The serve child stopped on its own; the tailnet address no longer works.
    pub(crate) fn ended(&mut self) -> bool {
        !matches!(self.child.try_wait(), Ok(None))
    }
}

impl Drop for Serve {
    fn drop(&mut self) {
        if matches!(self.child.try_wait(), Ok(None)) {
            // Foreground serve removes its entry when interrupted.
            unsafe { libc::kill(self.child.id() as i32, libc::SIGINT) };
            let until = Instant::now() + Duration::from_secs(5);
            while Instant::now() < until && matches!(self.child.try_wait(), Ok(None)) {
                std::thread::sleep(Duration::from_millis(50));
            }
            let _ = self.child.kill();
        }
        let _ = self.child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn host_name_needs_a_connected_magicdns_name() {
        let running = json!({"BackendState":"Running","Self":{"DNSName":"Mac-Studio.tail1.ts.net."}});
        assert_eq!(host_name(&running).unwrap(), "mac-studio.tail1.ts.net");
        assert!(host_name(&json!({"BackendState":"Stopped","Self":{"DNSName":"a.b."}})).is_err());
        assert!(host_name(&json!({"BackendState":"Running","Self":{"DNSName":""}})).is_err());
    }

    #[test]
    fn a_served_port_is_never_replaced() {
        let status = json!({"TCP":{"18309":{"HTTPS":true}}});
        assert!(port_free(&status, 18309).is_err());
        assert!(port_free(&status, 443).is_ok());
        assert!(port_free(&json!({}), 443).is_ok());
        assert_eq!(choose_port(&json!({}), 0).unwrap(), 443);
        assert_eq!(choose_port(&json!({"TCP":{"443":{},"8444":{}}}), 0).unwrap(), 8445);
        assert!(choose_port(&status, 18309).is_err());
        let foreground = json!({"Foreground":{"abc":{"TCP":{"443":{"HTTPS":true}}}}});
        assert!(served(&foreground, 443));
        assert_eq!(choose_port(&foreground, 0).unwrap(), 8444);
        assert_eq!(choose_port(&status, 9000).unwrap(), 9000);
    }
}
