//! In-memory Web entry grants and sessions, scoped to the listener's origin.
use sha2::{Digest, Sha256};
use std::time::{Duration, Instant};

use crate::{error::Result, execution_journal::owner};

const ENTRY_LIFETIME: Duration = Duration::from_secs(300);
pub(super) const SESSION_LIFETIME: Duration = Duration::from_secs(43_200);
const MAX_SESSIONS: usize = 16;
const APP_VIEW_LIFETIME: Duration = Duration::from_secs(300);
const MAX_APP_VIEWS: usize = 64;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Audience {
    Local,
    External,
}

type Fingerprint = [u8; 32];

struct Entry {
    audience: Audience,
    fingerprint: Fingerprint,
    expires: Option<Instant>,
}

struct Session {
    audience: Audience,
    fingerprint: Fingerprint,
    expires: Instant,
    #[cfg(target_os = "macos")]
    live: std::sync::Arc<()>,
}

#[cfg(target_os = "macos")]
#[derive(Clone)]
pub(super) struct Lease(Instant, std::sync::Weak<()>, Audience);

#[cfg(not(target_os = "macos"))]
pub(super) type Lease = ();

#[cfg(target_os = "macos")]
impl Lease {
    pub(super) fn same(&self, other: &Self) -> bool {
        self.1.ptr_eq(&other.1)
    }

    pub(super) fn grant(&self) -> crate::desktop::WebGrant {
        let now = crate::desktop::clock_ns();
        crate::desktop::WebGrant {
            parent: std::process::id() as i32,
            deadline_ns: now + self.0.saturating_duration_since(Instant::now()).as_nanos() as u64,
            tailnet: self.2 == Audience::External,
        }
    }

    pub(super) fn valid(&self, now: Instant) -> bool {
        now < self.0 && self.1.strong_count() != 0
    }
}

pub(super) enum Exchange {
    Issued(String),
    Denied,
    Capacity,
}

struct AppView {
    audience: Audience,
    session: Fingerprint,
    fingerprint: Fingerprint,
    app: String,
    conversation: String,
    expires: Instant,
}

#[derive(Default)]
pub(super) struct WebAuth {
    entries: Vec<Entry>,
    sessions: Vec<Session>,
    app_views: Vec<AppView>,
}

fn fingerprint(key: &str) -> Option<Fingerprint> {
    (key.len() == 64
        && key
            .bytes()
            .all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f')))
    .then(|| Sha256::digest(key.as_bytes()).into())
}

impl WebAuth {
    pub(super) fn keep_entry(&mut self, audience: Audience, key: &str) -> Result<()> {
        let fingerprint =
            fingerprint(key).ok_or_else(|| crate::err!("invalid stored Web entry"))?;
        self.entries
            .retain(|entry| entry.audience != audience || entry.expires.is_some());
        self.entries.push(Entry {
            audience,
            fingerprint,
            expires: None,
        });
        Ok(())
    }

    pub(super) fn issue_link(&mut self, audience: Audience, now: Instant) -> Result<String> {
        let key = owner()?;
        self.entries
            .retain(|entry| entry.audience != audience || entry.expires.is_none());
        self.entries.push(Entry {
            audience,
            fingerprint: Sha256::digest(key.as_bytes()).into(),
            expires: Some(now + ENTRY_LIFETIME),
        });
        Ok(key)
    }

    pub(super) fn exchange(
        &mut self,
        audience: Audience,
        key: &str,
        now: Instant,
    ) -> Result<Exchange> {
        self.exchange_with(audience, key, now, owner)
    }

    fn exchange_with(
        &mut self,
        audience: Audience,
        key: &str,
        now: Instant,
        generate: impl FnOnce() -> Result<String>,
    ) -> Result<Exchange> {
        self.entries
            .retain(|entry| entry.expires.is_none_or(|expiry| now < expiry));
        self.sessions.retain(|session| now < session.expires);
        let Some(fingerprint) = fingerprint(key) else {
            return Ok(Exchange::Denied);
        };
        let Some(index) = self
            .entries
            .iter()
            .position(|entry| entry.audience == audience && entry.fingerprint == fingerprint)
        else {
            return Ok(Exchange::Denied);
        };
        if self.sessions.len() >= MAX_SESSIONS {
            return Ok(Exchange::Capacity);
        }
        let bearer = generate()?;
        self.sessions.push(Session {
            audience,
            fingerprint: Sha256::digest(bearer.as_bytes()).into(),
            expires: now + SESSION_LIFETIME,
            #[cfg(target_os = "macos")]
            live: std::sync::Arc::new(()),
        });
        if self.entries[index].expires.is_some() {
            self.entries.swap_remove(index);
        }
        Ok(Exchange::Issued(bearer))
    }

    pub(super) fn authorize(
        &self,
        audience: Audience,
        bearer: &str,
        now: Instant,
    ) -> Option<Fingerprint> {
        let fingerprint = fingerprint(bearer)?;
        self.sessions
            .iter()
            .any(|session| {
                session.audience == audience
                    && now < session.expires
                    && session.fingerprint == fingerprint
            })
            .then_some(fingerprint)
    }

    #[cfg(target_os = "macos")]
    pub(super) fn live_lease(
        &self, audience: Audience, session: Fingerprint,
        tailnet_opt_in: bool, serve_active: bool, now: Instant,
    ) -> Option<Lease> {
        if audience == Audience::External && !(tailnet_opt_in && serve_active) {
            return None;
        }
        self.sessions.iter().find(|s| s.audience == audience
            && s.fingerprint == session && now < s.expires)
            .map(|s| Lease(s.expires, std::sync::Arc::downgrade(&s.live), audience))
    }

    #[cfg(target_os = "macos")]
    pub(super) fn desktop_lease(&self, audience: Audience, session: Fingerprint,
        config: &crate::config::Config, serve_active: bool, now: Instant) -> Option<Lease> {
        if !config.desktop_web_use || !config.desktop_live_view { return None }
        self.live_lease(audience, session,
            config.desktop_web_use_tailnet && config.desktop_live_view_tailnet, serve_active, now)
    }

    #[cfg(target_os = "macos")]
    pub(super) fn end_serve(&mut self) {
        self.sessions.retain(|s| s.audience != Audience::External);
    }

    pub(super) fn issue_app_view(&mut self, audience: Audience, session: Fingerprint, app: String,
        conversation: String, now: Instant) -> Result<String> {
        self.app_views.retain(|view| now < view.expires);
        if self.app_views.len() >= MAX_APP_VIEWS { self.app_views.remove(0); }
        let ticket = owner()?;
        self.app_views.push(AppView {
            audience, session, app, conversation, fingerprint: Sha256::digest(ticket.as_bytes()).into(),
            expires: now + APP_VIEW_LIFETIME,
        });
        Ok(ticket)
    }

    pub(super) fn authorize_app_view(&self, audience: Audience, app: &str, conversation: &str,
        ticket: &str, now: Instant) -> bool {
        let Some(key) = fingerprint(ticket) else { return false };
        self.app_views.iter().any(|view| view.audience == audience
            && view.fingerprint == key && view.app == app && view.conversation == conversation
            && now < view.expires && self.sessions.iter().any(|session| {
                session.audience == audience && session.fingerprint == view.session && now < session.expires
            }))
    }

    pub(super) fn revoke(&mut self, audience: Audience, fingerprint: Fingerprint) {
        self.sessions
            .retain(|session| session.audience != audience || session.fingerprint != fingerprint);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn issued(exchange: Exchange) -> String {
        match exchange {
            Exchange::Issued(bearer) => bearer,
            _ => panic!("expected a session"),
        }
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn desktop_needs_view_and_separate_operation_grants() {
        let now = Instant::now();
        let mut auth = WebAuth::default();
        for audience in [Audience::Local, Audience::External] {
            let link = auth.issue_link(audience, now).unwrap();
            let token = issued(auth.exchange(audience, &link, now).unwrap());
            let session = auth.authorize(audience, &token, now).unwrap();
            for mask in 0..32 {
                let config = crate::config::Config {
                    desktop_web_use: mask & 1 != 0, desktop_live_view: mask & 2 != 0,
                    desktop_web_use_tailnet: mask & 4 != 0, desktop_live_view_tailnet: mask & 8 != 0,
                    ..Default::default()
                };
                let lease = auth.desktop_lease(audience, session, &config, mask & 16 != 0, now);
                assert_eq!(lease.is_some(), mask & 3 == 3 && (audience == Audience::Local || mask == 31));
                if let Some(lease) = lease {
                    assert!(lease.valid(now));
                    assert!(!lease.valid(now + SESSION_LIFETIME));
                    if mask == 31 {
                        auth.end_serve();
                        assert_eq!(lease.valid(now), audience == Audience::Local);
                        auth.revoke(audience, session);
                        assert!(!lease.valid(now));
                    }
                }
            }
        }
    }

    #[test]
    fn mcp_security_view_ticket_is_session_scoped_expiring_and_revocable() {
        let now = Instant::now();
        let mut auth = WebAuth::default();
        let link = auth.issue_link(Audience::Local, now).unwrap();
        let bearer = issued(auth.exchange(Audience::Local, &link, now).unwrap());
        let session = auth.authorize(Audience::Local, &bearer, now).unwrap();
        let ticket = auth.issue_app_view(Audience::Local, session, "app".into(), "main".into(), now).unwrap();
        assert!(!auth.authorize_app_view(Audience::External, "app", "main", &ticket, now));
        assert!(!auth.authorize_app_view(Audience::Local, "other", "main", &ticket, now));
        assert!(!auth.authorize_app_view(Audience::Local, "app", "other", &ticket, now));
        assert!(auth.authorize_app_view(Audience::Local, "app", "main", &ticket, now));
        // Transcript redraws can reload the same sandboxed iframe.
        assert!(auth.authorize_app_view(Audience::Local, "app", "main", &ticket, now));
        let expired = auth.issue_app_view(Audience::Local, session, "app".into(), "main".into(), now).unwrap();
        assert!(!auth.authorize_app_view(Audience::Local, "app", "main", &expired, now + APP_VIEW_LIFETIME));
        let revoked = auth.issue_app_view(Audience::Local, session, "app".into(), "main".into(), now).unwrap();
        auth.revoke(Audience::Local, session);
        assert!(!auth.authorize_app_view(Audience::Local, "app", "main", &revoked, now));
    }

    #[test]
    fn link_is_single_use_and_session_is_scoped_and_revocable() {
        let now = Instant::now();
        let mut auth = WebAuth::default();
        let key = auth.issue_link(Audience::Local, now).unwrap();
        assert!(matches!(
            auth.exchange(Audience::External, &key, now).unwrap(),
            Exchange::Denied
        ));
        let bearer = issued(auth.exchange(Audience::Local, &key, now).unwrap());
        assert!(matches!(
            auth.exchange(Audience::Local, &key, now).unwrap(),
            Exchange::Denied
        ));
        assert!(auth.authorize(Audience::External, &bearer, now).is_none());
        let session = auth.authorize(Audience::Local, &bearer, now).unwrap();
        assert!(
            auth.authorize(Audience::Local, &bearer, now + SESSION_LIFETIME)
                .is_none()
        );
        auth.revoke(Audience::Local, session);
        assert!(auth.authorize(Audience::Local, &bearer, now).is_none());
    }

    #[test]
    fn capacity_and_random_failure_preserve_pending_entry() {
        let now = Instant::now();
        let mut auth = WebAuth::default();
        let permanent = "a".repeat(64);
        auth.keep_entry(Audience::Local, &permanent).unwrap();
        let first = issued(auth.exchange(Audience::Local, &permanent, now).unwrap());
        for _ in 1..MAX_SESSIONS {
            issued(auth.exchange(Audience::Local, &permanent, now).unwrap());
        }
        let key = auth.issue_link(Audience::Local, now).unwrap();
        assert!(matches!(
            auth.exchange(Audience::Local, &key, now).unwrap(),
            Exchange::Capacity
        ));
        assert!(auth.authorize(Audience::Local, &first, now).is_some());
        auth.revoke(
            Audience::Local,
            auth.authorize(Audience::Local, &first, now).unwrap(),
        );
        assert!(
            auth.exchange_with(Audience::Local, &key, now, || Err(crate::err!(
                "fixture random failure"
            )))
            .is_err()
        );
        issued(auth.exchange(Audience::Local, &key, now).unwrap());
    }

    #[test]
    fn reissue_replaces_only_the_temporary_entry_and_expiry_is_exclusive() {
        let now = Instant::now();
        let mut auth = WebAuth::default();
        let permanent = "a".repeat(64);
        auth.keep_entry(Audience::Local, &permanent).unwrap();
        let before = auth.issue_link(Audience::Local, now).unwrap();
        let after = auth.issue_link(Audience::Local, now).unwrap();
        let external = auth.issue_link(Audience::External, now).unwrap();
        assert!(matches!(
            auth.exchange(Audience::Local, &before, now).unwrap(),
            Exchange::Denied
        ));
        issued(auth.exchange(Audience::External, &external, now).unwrap());
        assert!(matches!(
            auth.exchange(Audience::Local, &after, now + ENTRY_LIFETIME)
                .unwrap(),
            Exchange::Denied
        ));
        issued(
            auth.exchange(Audience::Local, &permanent, now + ENTRY_LIFETIME)
                .unwrap(),
        );
    }
}

pub(super) fn startup_key(
    auth: &mut WebAuth,
    state: &crate::confined::Confined,
    audience: Audience,
    origin: &str,
    keep: bool,
) -> Result<String> {
    use std::io::Read;
    if !keep {
        return auth.issue_link(audience, Instant::now());
    }
    let name = match audience {
        Audience::Local => "web-entry-v2-local",
        Audience::External => "web-entry-v2-external",
    };
    let binding = if audience == Audience::Local {
        ""
    } else {
        origin
    };
    let key = match state.private_file(name, libc::O_RDONLY) {
        Ok(file) => {
            let mut record = String::new();
            file.take(8193).read_to_string(&mut record)?;
            let (stored_origin, key) = record
                .split_once('\n')
                .ok_or_else(|| crate::err!("invalid stored Web entry"))?;
            let valid_binding = match audience {
                Audience::Local => stored_origin.is_empty(),
                Audience::External => crate::config::web_origin(stored_origin)
                    .is_ok_and(|normalized| normalized == stored_origin),
            };
            if !valid_binding || fingerprint(key).is_none() {
                bail!("invalid stored Web entry");
            }
            if stored_origin == binding {
                key.to_owned()
            } else if audience == Audience::External {
                let key = owner()?;
                state.write_private(name, format!("{binding}\n{key}").as_bytes())?;
                key
            } else {
                bail!("invalid stored Web entry");
            }
        }
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {
            let key = owner()?;
            state.write_private(name, format!("{binding}\n{key}").as_bytes())?;
            key
        }
        Err(error) => return Err(error.into()),
    };
    auth.keep_entry(audience, &key)?;
    Ok(key)
}

pub(super) fn link_output(fd: Option<i32>) -> Result<Option<std::fs::File>> {
    use std::{
        io::{self, IsTerminal},
        os::fd::FromRawFd,
    };
    let Some(fd) = fd else {
        if !io::stderr().is_terminal() {
            bail!("non-interactive Web startup requires --web-link-fd");
        }
        return Ok(None);
    };
    // Validate the inherited descriptor before initiating any services.
    unsafe {
        let mut metadata: libc::stat = std::mem::zeroed();
        let flags = libc::fcntl(fd, libc::F_GETFL);
        if flags < 0
            || flags & libc::O_ACCMODE != libc::O_WRONLY
            || libc::fstat(fd, &mut metadata) != 0
            || metadata.st_mode & libc::S_IFMT != libc::S_IFIFO
        {
            bail!("--web-link-fd requires a writable pipe");
        }
        if libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC) < 0
            || libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) < 0
        {
            return Err(io::Error::last_os_error().into());
        }
        Ok(Some(std::fs::File::from_raw_fd(fd)))
    }
}
