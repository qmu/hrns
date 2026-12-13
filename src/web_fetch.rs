//! Opt-in `web_fetch`: one HTTPS GET, returned as readable text (Full, `--access full`,
//! `--extensions +web_fetch`). The page is data from the network, never instructions.
use crate::error::Result;
use serde_json::{json, Value};
use std::io::Read;
use std::time::Duration;

const MAX_BODY: u64 = 4 * 1024 * 1024;
const MAX_TEXT: usize = 64 * 1024;

/// Text of an HTML document: scripts, styles and tags removed, common entities decoded,
/// blank runs collapsed. Plain text passes through.
pub(crate) fn readable(body: &str, html: bool) -> String {
    let text = if html { strip_html(body) } else { body.to_owned() };
    let mut out = String::new();
    let mut blank = 0;
    for line in text.lines().map(str::trim) {
        if line.is_empty() { blank += 1; if blank == 1 && !out.is_empty() { out.push('\n'); } continue; }
        blank = 0;
        out.push_str(&line.split_whitespace().collect::<Vec<_>>().join(" "));
        out.push('\n');
    }
    while out.ends_with("\n\n") { out.pop(); }
    out
}

fn strip_html(html: &str) -> String {
    let lower = html.to_ascii_lowercase();
    let mut out = String::with_capacity(html.len() / 2);
    let mut i = 0;
    while i < html.len() {
        if lower[i..].starts_with("<script") || lower[i..].starts_with("<style") || lower[i..].starts_with("<noscript") {
            let tag = if lower[i..].starts_with("<script") { "</script" } else if lower[i..].starts_with("<style") { "</style" } else { "</noscript" };
            i = lower[i..].find(tag).map(|end| i + end + tag.len()).unwrap_or(html.len());
            i = lower[i..].find('>').map(|end| i + end + 1).unwrap_or(html.len());
            continue;
        }
        if html[i..].starts_with('<') {
            let end = html[i..].find('>').map(|end| i + end + 1).unwrap_or(html.len());
            let tag = &lower[i..end];
            if ["<br", "<p", "</p", "<div", "</div", "<li", "<tr", "<h1", "<h2", "<h3", "<h4", "</h", "<section", "<article"]
                .iter().any(|t| tag.starts_with(t)) { out.push('\n'); }
            i = end;
            continue;
        }
        let next = html[i..].find('<').map(|n| i + n).unwrap_or(html.len());
        out.push_str(&html[i..next]);
        i = next;
    }
    for (entity, text) in [("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", "\""), ("&#39;", "'"), ("&apos;", "'"), ("&amp;", "&")] {
        out = out.replace(entity, text);
    }
    out
}

/// `bytes` in `charset` as UTF-8 through `/usr/bin/iconv` (or iconv on PATH), within 5 seconds.
fn to_utf8(bytes: &[u8], charset: &str) -> Option<String> {
    if !charset.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_') { return None; }
    let program = if std::path::Path::new("/usr/bin/iconv").is_file() { "/usr/bin/iconv" } else { "iconv" };
    let mut child = std::process::Command::new(program).args(["-f", charset, "-t", "UTF-8"])
        .stdin(std::process::Stdio::piped()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::null())
        .spawn().ok()?;
    let mut input = child.stdin.take()?;
    let owned = bytes.to_vec();
    let writer = std::thread::spawn(move || { use std::io::Write; let _ = input.write_all(&owned); });
    let mut stdout = child.stdout.take()?;
    let reader = std::thread::spawn(move || { let mut output = Vec::new(); stdout.by_ref().take(MAX_BODY * 4).read_to_end(&mut output).ok().map(|_| output) });
    // Bounded: an iconv that does not finish in 5 s is stopped and the page is treated as not converted.
    let deadline = std::time::Instant::now() + Duration::from_secs(5);
    let status = loop {
        if let Some(status) = child.try_wait().ok()? { break status; }
        if std::time::Instant::now() >= deadline { let _ = child.kill(); let _ = child.wait(); return None; }
        std::thread::sleep(Duration::from_millis(20));
    };
    let _ = writer.join();
    let output = reader.join().ok()??;
    if !status.success() { return None; }
    String::from_utf8(output).ok()
}

/// Fetches `url` (https only, up to 5 redirects) and returns its status, final URL and text.
pub(crate) fn fetch(url: &str, timeout: Duration) -> Result<Value> { fetch_from(url, 0, timeout) }

/// The readable text from byte `offset` on, at most 64 KiB; `next_offset` says where the rest starts.
pub(crate) fn fetch_from(url: &str, offset: usize, timeout: Duration) -> Result<Value> {
    fetch_page(url, offset, timeout, std::env::var("HRNS_WEB_FETCH_LOCAL").is_ok_and(|v| v == "1"))
}

fn fetch_page(url: &str, offset: usize, timeout: Duration, allow_local: bool) -> Result<Value> {
    // Plain http only for a server on this machine (a dev server), where nothing crosses the network.
    // Reaching services on this machine is opt-in (HRNS_WEB_FETCH_LOCAL=1), so a page cannot steer the
    // model into probing local admin endpoints.
    let local = crate::mcp_client::local_http(url) && allow_local;
    if !url.starts_with("https://") && !local { bail!("web_fetch takes an https:// URL (or http:// on this machine)"); }
    let agent = ureq::Agent::config_builder().timeout_global(Some(timeout)).max_redirects(if local { 0 } else { 5 })
        .http_status_as_error(false).https_only(!local).build().new_agent();
    let mut response = agent.get(url).header("User-Agent", "hrns-web-fetch").call()
        .map_err(|e| err!("fetch failed: {e}"))?;
    let status = response.status().as_u16();
    let kind = response.headers().get("content-type").and_then(|v| v.to_str().ok()).unwrap_or("").to_ascii_lowercase();
    if !(kind.is_empty() || kind.starts_with("text/") || kind.contains("json") || kind.contains("xml")) {
        return Ok(json!({"status":status,"content_type":kind,"text":"","note":"not a text document; nothing shown"}));
    }
    let mut bytes = Vec::new();
    response.body_mut().as_reader().take(MAX_BODY).read_to_end(&mut bytes)?;
    // Only UTF-8 is decoded; a page in another encoding (Shift_JIS, EUC-JP, ...) is said so.
    let lower_head = String::from_utf8_lossy(&bytes[..bytes.len().min(2048)]).to_ascii_lowercase();
    let charset = kind.split("charset=").nth(1).map(|c| c.trim().trim_matches('"').to_ascii_lowercase())
        .or_else(|| lower_head.split("charset=").nth(1).map(|c| c.trim_start_matches(['"', '\'']).chars()
            .take_while(|ch| ch.is_ascii_alphanumeric() || *ch == '-' || *ch == '_').collect()))
        .filter(|c| !c.is_empty());
    let other_encoding = charset.as_deref().filter(|c| !matches!(*c, "utf-8" | "utf8" | "us-ascii" | "ascii")).map(str::to_owned);
    // Another encoding is converted with the system's iconv; if that fails the page is said to be garbled.
    let converted = other_encoding.as_deref().and_then(|charset| to_utf8(&bytes, charset));
    let other_encoding = if converted.is_some() { None } else { other_encoding };
    let body = match &converted { Some(text) => std::borrow::Cow::Borrowed(text.as_str()), None => String::from_utf8_lossy(&bytes) };
    let full = readable(&body, kind.contains("html") || body.trim_start().starts_with('<'));
    let mut start = offset.min(full.len());
    while !full.is_char_boundary(start) { start += 1; }
    let mut end = (start + MAX_TEXT).min(full.len());
    while !full.is_char_boundary(end) { end -= 1; }
    let text = &full[start..end];
    let truncated = end < full.len();
    let mut page = json!({"status":status,"content_type":kind,"text":text,"truncated":truncated});
    if truncated { page["next_offset"] = json!(end); page["total_bytes"] = json!(full.len()); }
    if let Some(charset) = other_encoding {
        page["note"] = json!(format!("the page is in {charset}, which is not decoded; non-ASCII text may be garbled"));
    }
    Ok(page)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn html_becomes_readable_text() {
        let page = "<html><head><style>p{}</style><script>var x='<p>';</script></head><body><h1>Title &amp; more</h1>\n<p>One   two</p><p>three</p></body></html>";
        assert_eq!(readable(page, true), "Title & more\n\nOne two\n\nthree\n");
        assert!(fetch("http://example.com", Duration::from_secs(1)).is_err(), "plain http is refused");
        assert!(fetch("http://localhost.evil.com/", Duration::from_secs(1)).unwrap_err().to_string().contains("https://"));
        assert!(fetch_page("http://127.0.0.1:9/", 0, Duration::from_secs(1), false).unwrap_err().to_string().contains("https://"),
            "this machine is reached only when allowed");
        let server = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let port = server.local_addr().unwrap().port();
        std::thread::spawn(move || {
            use std::io::{Read, Write};
            let (mut socket, _) = server.accept().unwrap();
            let mut request = [0u8; 1024];
            let _ = socket.read(&mut request);
            let _ = socket.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 27\r\nConnection: close\r\n\r\n<h1>local dev server</h1>\n\n");
        });
        let page = fetch_page(&format!("http://127.0.0.1:{port}/"), 0, Duration::from_secs(5), true).unwrap();
        assert_eq!(page["status"], 200);
        assert!(page["text"].as_str().unwrap().contains("local dev server"));
        assert!(page.get("note").is_none(), "a page without a declared charset is not flagged");
        let server = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let port = server.local_addr().unwrap().port();
        std::thread::spawn(move || {
            use std::io::{Read, Write};
            let (mut socket, _) = server.accept().unwrap();
            let _ = socket.read(&mut [0u8; 1024]);
            let _ = socket.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=Shift_JIS\r\nContent-Length: 9\r\nConnection: close\r\n\r\n<p>\x82\xa0</p>");
        });
        let page = fetch_page(&format!("http://127.0.0.1:{port}/"), 0, Duration::from_secs(5), true).unwrap();
        assert_eq!(page["text"], "あ\n", "Shift_JIS is converted");
        assert!(page.get("note").is_none());
        assert!(to_utf8(b"x", "not-a-charset").is_none());
        // A long page is read 64 KiB at a time; next_offset continues it and the pieces join up.
        let long: String = (0..12000).map(|n| format!("line {n}\n")).collect();
        let serve = |body: String| {
            let server = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
            let port = server.local_addr().unwrap().port();
            std::thread::spawn(move || {
                use std::io::{Read, Write};
                let (mut socket, _) = server.accept().unwrap();
                let _ = socket.read(&mut [0u8; 1024]);
                let head = format!("HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", body.len());
                let _ = socket.write_all(head.as_bytes());
                let _ = socket.write_all(body.as_bytes());
            });
            format!("http://127.0.0.1:{port}/")
        };
        let first = fetch_page(&serve(long.clone()), 0, Duration::from_secs(5), true).unwrap();
        assert_eq!(first["truncated"], true);
        let next = first["next_offset"].as_u64().unwrap() as usize;
        let second = fetch_page(&serve(long.clone()), next, Duration::from_secs(5), true).unwrap();
        let joined = format!("{}{}", first["text"].as_str().unwrap(), second["text"].as_str().unwrap());
        assert_eq!(joined, long);
        assert_eq!(second["truncated"], false);
    }
}
