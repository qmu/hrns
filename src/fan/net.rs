//! A nonblocking HTTP/1.1 GET: one small state machine per request, no thread per request.
use crate::error::{Context, Result};
use rustls::pki_types::ServerName;
use std::io::{self, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::os::fd::{AsRawFd, FromRawFd, RawFd};
use std::sync::{Arc, OnceLock};
use std::time::Instant;

const HEADER_LIMIT: usize = 64 * 1024;

pub struct Url { pub tls: bool, pub host: String, pub port: u16, pub target: String }

pub fn parse_url(url: &str) -> Result<Url> {
    let (scheme, rest) = url.split_once("://").context("URL needs a scheme")?;
    let tls = match scheme { "https" => true, "http" => false, _ => bail!("unsupported URL scheme {scheme}") };
    let rest = rest.split('#').next().unwrap_or("");
    let (authority, target) = match rest.find(['/', '?']) {
        Some(index) if rest.as_bytes()[index] == b'/' => (&rest[..index], rest[index..].to_string()),
        Some(index) => (&rest[..index], format!("/{}", &rest[index..])),
        None => (rest, "/".to_string()),
    };
    if authority.contains('@') { bail!("URL credentials are not accepted"); }
    let (host, port) = match authority.rsplit_once(':') {
        Some((host, port)) => (host, port.parse().context("bad URL port")?),
        None => (authority, if tls { 443 } else { 80 }),
    };
    let clean = |text: &str| text.bytes().all(|b| b > 32 && b != 127);
    if host.is_empty() || !clean(host) || !clean(&target) { bail!("bad URL"); }
    Ok(Url { tls, host: host.to_string(), port, target })
}

/// Where a redirect's Location points, seen from `base`.
pub fn join(base: &Url, location: &str) -> String {
    if location.contains("://") { return location.to_string(); }
    let scheme = if base.tls { "https" } else { "http" };
    let authority = format!("{scheme}://{}:{}", base.host, base.port);
    if let Some(rest) = location.strip_prefix("//") { return format!("{scheme}://{rest}"); }
    if location.starts_with('/') { return format!("{authority}{location}"); }
    let path = base.target.split('?').next().unwrap_or("/");
    format!("{authority}{}{location}", &path[..path.rfind('/').map_or(1, |index| index + 1)])
}

fn tls_config() -> Arc<rustls::ClientConfig> {
    static CONFIG: OnceLock<Arc<rustls::ClientConfig>> = OnceLock::new();
    CONFIG.get_or_init(|| {
        let roots = rustls::RootCertStore { roots: webpki_roots::TLS_SERVER_ROOTS.to_vec() };
        Arc::new(rustls::ClientConfig::builder_with_provider(Arc::new(rustls::crypto::ring::default_provider()))
            .with_safe_default_protocol_versions().expect("TLS versions")
            .with_root_certificates(roots).with_no_client_auth())
    }).clone()
}

/// Starts a connect that finishes later; POLLOUT reports the outcome.
fn connect(addr: SocketAddr) -> Result<TcpStream> {
    unsafe {
        let family = if addr.is_ipv4() { libc::AF_INET } else { libc::AF_INET6 };
        let fd = libc::socket(family, libc::SOCK_STREAM, 0);
        if fd < 0 { return Err(io::Error::last_os_error().into()); }
        let stream = TcpStream::from_raw_fd(fd);
        stream.set_nonblocking(true)?;
        libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC);
        let mut storage: libc::sockaddr_storage = std::mem::zeroed();
        let length = match addr {
            SocketAddr::V4(v4) => {
                let raw = &mut *(&mut storage as *mut _ as *mut libc::sockaddr_in);
                raw.sin_family = libc::AF_INET as _;
                raw.sin_port = v4.port().to_be();
                raw.sin_addr.s_addr = u32::from_ne_bytes(v4.ip().octets());
                size_of::<libc::sockaddr_in>()
            }
            SocketAddr::V6(v6) => {
                let raw = &mut *(&mut storage as *mut _ as *mut libc::sockaddr_in6);
                raw.sin6_family = libc::AF_INET6 as _;
                raw.sin6_port = v6.port().to_be();
                raw.sin6_addr.s6_addr = v6.ip().octets();
                size_of::<libc::sockaddr_in6>()
            }
        };
        if libc::connect(fd, &storage as *const _ as *const libc::sockaddr, length as _) != 0 {
            let error = io::Error::last_os_error();
            if error.raw_os_error() != Some(libc::EINPROGRESS) { return Err(error.into()); }
        }
        Ok(stream)
    }
}

#[derive(Debug)]
pub struct Response { pub status: u16, pub location: Option<String>, pub body: Vec<u8>, pub truncated: bool }

pub struct Conn {
    pub url: Url,
    pub fiber: usize,
    pub redirects: u8,
    pub limit: usize,
    pub deadline: Instant,
    addrs: Vec<SocketAddr>,
    stream: Option<TcpStream>,
    connected: bool,
    tls: Option<Box<rustls::ClientConnection>>,
    request: Vec<u8>,
    sent: usize,
    response: Vec<u8>,
    body_at: Option<usize>,
    length: Option<usize>,
    chunked: bool,
}

impl Conn {
    pub fn new(url: Url, fiber: usize, redirects: u8, limit: usize, deadline: Instant) -> Self {
        let request = format!("GET {} HTTP/1.1\r\nHost: {}\r\nUser-Agent: hrns-fan/0.1\r\nAccept: text/html,*/*;q=0.5\r\n\
            Accept-Encoding: identity\r\nConnection: close\r\n\r\n", url.target, url.host).into_bytes();
        Self { url, fiber, redirects, limit, deadline, addrs: Vec::new(), stream: None, connected: false, tls: None,
            request, sent: 0, response: Vec::new(), body_at: None, length: None, chunked: false }
    }

    pub fn resolved(&mut self, mut addrs: Vec<SocketAddr>) -> Result<()> {
        addrs.sort_by_key(|addr| std::cmp::Reverse(addr.is_ipv6())); // popped from the end: IPv4 first
        self.addrs = addrs;
        self.next_addr()
    }

    fn next_addr(&mut self) -> Result<()> {
        loop {
            let addr = self.addrs.pop().context("cannot connect")?;
            if let Ok(stream) = connect(addr) { self.stream = Some(stream); self.connected = false; return Ok(()); }
        }
    }

    /// The descriptor and poll events, once name resolution is over.
    pub fn poll_interest(&self) -> Option<(RawFd, i16)> {
        let stream = self.stream.as_ref()?;
        let write = !self.connected || self.tls.as_ref().map_or(self.sent < self.request.len(), |tls| tls.wants_write());
        Some((stream.as_raw_fd(), if self.connected { libc::POLLIN } else { 0 } | if write { libc::POLLOUT } else { 0 }))
    }

    /// Moves as far as the socket allows. `Some` means this request is over.
    pub fn drive(&mut self, scratch: &mut [u8]) -> Option<Result<Response>> {
        match self.step(scratch) {
            Ok(true) => Some(self.finish()),
            Ok(false) => None,
            Err(error) => {
                // A short body with no clean TLS close still counts when its end was readable.
                if self.body_at.is_some() && self.length.is_none() && !self.chunked { return Some(self.finish()); }
                Some(Err(error))
            }
        }
    }

    fn step(&mut self, scratch: &mut [u8]) -> Result<bool> {
        if !self.connected {
            let stream = self.stream.as_ref().context("no socket")?;
            if let Some(error) = stream.take_error()? {
                if self.addrs.is_empty() { return Err(error.into()); }
                self.next_addr()?;
                return Ok(false);
            }
            if stream.peer_addr().is_err() { return Ok(false); }
            self.connected = true;
            if self.url.tls {
                let name = ServerName::try_from(self.url.host.clone()).context("bad TLS name")?;
                let mut tls = rustls::ClientConnection::new(tls_config(), name).context("TLS setup")?;
                tls.writer().write_all(&self.request)?;
                self.request = Vec::new();
                self.tls = Some(Box::new(tls));
            }
        }
        let stream = self.stream.as_mut().context("no socket")?;
        let mut eof = false;
        if let Some(tls) = &mut self.tls {
            loop {
                let mut moved = false;
                while tls.wants_write() {
                    match tls.write_tls(stream) {
                        Ok(_) => moved = true,
                        Err(error) if error.kind() == io::ErrorKind::WouldBlock => break,
                        Err(error) => return Err(error.into()),
                    }
                }
                if tls.wants_read() {
                    match tls.read_tls(stream) {
                        Ok(0) => eof = true,
                        Ok(_) => { moved = true; tls.process_new_packets().context("TLS")?; }
                        Err(error) if error.kind() == io::ErrorKind::WouldBlock => {}
                        Err(error) => return Err(error.into()),
                    }
                }
                loop {
                    match tls.reader().read(scratch) {
                        Ok(0) => { eof = true; break; }
                        Ok(size) => { self.response.extend_from_slice(&scratch[..size]); moved = true; }
                        Err(error) if error.kind() == io::ErrorKind::WouldBlock => break,
                        Err(error) if error.kind() == io::ErrorKind::UnexpectedEof => { eof = true; break; }
                        Err(error) => return Err(error.into()),
                    }
                    if self.response.len() >= self.limit + HEADER_LIMIT { break; }
                }
                if eof || !moved || self.response.len() >= self.limit + HEADER_LIMIT { break; }
            }
        } else {
            while self.sent < self.request.len() {
                match stream.write(&self.request[self.sent..]) {
                    Ok(size) => self.sent += size,
                    Err(error) if error.kind() == io::ErrorKind::WouldBlock => break,
                    Err(error) => return Err(error.into()),
                }
            }
            loop {
                match stream.read(scratch) {
                    Ok(0) => { eof = true; break; }
                    Ok(size) => self.response.extend_from_slice(&scratch[..size]),
                    Err(error) if error.kind() == io::ErrorKind::WouldBlock => break,
                    Err(error) => return Err(error.into()),
                }
                if self.response.len() >= self.limit + HEADER_LIMIT { break; }
            }
        }
        self.read_headers()?;
        if eof && self.body_at.is_none() { bail!("connection closed before a response"); }
        if eof && (self.chunked || self.length.is_some()) && !self.complete() { bail!("connection closed mid-body"); }
        Ok(eof || self.complete() || self.body_len() >= self.limit)
    }

    fn body_len(&self) -> usize { self.body_at.map_or(0, |at| self.response.len() - at) }

    fn complete(&self) -> bool {
        let Some(at) = self.body_at else { return false };
        if self.chunked { return self.response[at..].ends_with(b"0\r\n\r\n"); }
        self.length.is_some_and(|length| self.body_len() >= length)
    }

    fn read_headers(&mut self) -> Result<()> {
        if self.body_at.is_some() { return Ok(()); }
        let Some(end) = self.response.windows(4).position(|window| window == b"\r\n\r\n") else {
            if self.response.len() > HEADER_LIMIT { bail!("response headers too large"); }
            return Ok(());
        };
        let head = String::from_utf8_lossy(&self.response[..end]).to_ascii_lowercase();
        self.length = header(&head, "content-length").and_then(|value| value.parse().ok());
        self.chunked = header(&head, "transfer-encoding").is_some_and(|value| value.contains("chunked"));
        self.body_at = Some(end + 4);
        Ok(())
    }

    fn finish(&mut self) -> Result<Response> {
        let at = self.body_at.context("no response")?;
        let head = String::from_utf8_lossy(&self.response[..at - 4]).into_owned();
        let status = head.split_whitespace().nth(1).and_then(|code| code.parse().ok()).context("bad status line")?;
        let lower = head.to_ascii_lowercase();
        let location = lower.find("\r\nlocation:").map(|index| {
            let rest = &head[index + 11..];
            rest[..rest.find("\r\n").unwrap_or(rest.len())].trim().to_string()
        });
        let mut body = self.response.split_off(at);
        self.response = Vec::new();
        if self.chunked { body = dechunk(&body); }
        let truncated = body.len() > self.limit || (!self.complete_after_split(&body) && body.len() >= self.limit);
        body.truncate(self.limit);
        Ok(Response { status, location, body, truncated })
    }

    fn complete_after_split(&self, body: &[u8]) -> bool { self.length.is_none_or(|length| body.len() >= length) }
}

fn header<'a>(lower: &'a str, name: &str) -> Option<&'a str> {
    lower.split("\r\n").skip(1).find_map(|line| {
        let (key, value) = line.split_once(':')?;
        (key.trim() == name).then(|| value.trim())
    })
}

/// Tolerates a truncated tail: a limit can cut the body mid-chunk.
fn dechunk(mut raw: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(raw.len());
    while let Some(end) = raw.windows(2).position(|window| window == b"\r\n") {
        let size = std::str::from_utf8(&raw[..end]).ok()
            .and_then(|line| usize::from_str_radix(line.split(';').next().unwrap_or("").trim(), 16).ok());
        let Some(size) = size.filter(|size| *size > 0) else { break };
        raw = &raw[end + 2..];
        let take = size.min(raw.len());
        out.extend_from_slice(&raw[..take]);
        raw = raw.get(take + 2..).unwrap_or(&[]);
    }
    out
}

/// Readable text and title of an HTML page, bounded by `limit` bytes.
pub fn html_text(html: &[u8], limit: usize) -> (String, String) {
    let html = String::from_utf8_lossy(html);
    let lower = html.to_ascii_lowercase();
    let (mut text, mut title, mut at) = (String::new(), String::new(), 0);
    let mut space = true;
    let mut push = |piece: &str, text: &mut String| {
        for ch in decode(piece).chars() {
            if ch.is_whitespace() {
                if !space { text.push(' '); space = true; }
            } else { text.push(ch); space = false; }
        }
    };
    while at < html.len() && text.len() < limit {
        let Some(open) = lower[at..].find('<').map(|index| at + index) else {
            push(&html[at..], &mut text);
            break;
        };
        push(&html[at..open], &mut text);
        let rest = &lower[open..];
        let skip_to = |closer: &str| rest.find(closer).map_or(html.len(), |index| open + index + closer.len());
        at = if rest.starts_with("<!--") { skip_to("-->") }
            else if rest.starts_with("<script") { skip_to("</script>") }
            else if rest.starts_with("<style") { skip_to("</style>") }
            else if rest.starts_with("<svg") { skip_to("</svg>") }
            else if rest.starts_with("<noscript") { skip_to("</noscript>") }
            else if rest.starts_with("<title") && title.is_empty() {
                let end = skip_to("</title>");
                let inner = &html[open..end];
                if let Some(start) = inner.find('>') {
                    title = decode(inner[start + 1..].split("</").next().unwrap_or("")).split_whitespace().collect::<Vec<_>>().join(" ");
                }
                end
            } else {
                push(" ", &mut text);
                rest.find('>').map_or(html.len(), |index| open + index + 1)
            };
    }
    let mut cut = limit.min(text.len());
    while !text.is_char_boundary(cut) { cut -= 1; }
    text.truncate(cut);
    (title, text.trim().to_string())
}

fn decode(text: &str) -> String {
    if !text.contains('&') { return text.to_string(); }
    text.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"")
        .replace("&#39;", "'").replace("&amp;", "&")
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn urls_parse_and_redirects_join() {
        let url = parse_url("https://a.example/x/y?q=1#f").unwrap();
        assert_eq!((url.tls, url.host.as_str(), url.port, url.target.as_str()), (true, "a.example", 443, "/x/y?q=1"));
        assert_eq!(parse_url("http://a:8080").unwrap().target, "/");
        assert!(parse_url("ftp://a").is_err() && parse_url("http://u:p@a/").is_err() && parse_url("http://a/b c").is_err());
        assert_eq!(join(&url, "z"), "https://a.example:443/x/z");
        assert_eq!(join(&url, "/z"), "https://a.example:443/z");
        assert_eq!(join(&url, "http://b/"), "http://b/");
    }
    #[test]
    fn chunked_bodies_decode_and_tolerate_a_cut() {
        assert_eq!(dechunk(b"3\r\nabc\r\n2;x\r\nde\r\n0\r\n\r\n"), b"abcde");
        assert_eq!(dechunk(b"5\r\nabc"), b"abc");
    }
    #[test]
    fn html_keeps_text_and_drops_code() {
        let (title, text) = html_text(b"<title>T &amp; U</title><style>x</style><p>Hello <b>big</b>\n world</p><script>bad()</script><!-- no -->end", 1000);
        assert_eq!(title, "T & U");
        assert_eq!(text, "Hello big world end");
        assert_eq!(html_text("<p>日本語です</p>".as_bytes(), 7).1, "日本");
    }
}
