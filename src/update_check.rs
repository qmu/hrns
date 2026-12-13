//! Tells a person at the screen that a newer hrns is out. Once a day at most, one request reads the
//! latest release tag from the redirect of GitHub's "latest release" page; nothing else is sent.
//! Off with HRNS_NO_UPDATE_CHECK=1. Only the TUI and the Web ask; `-p` runs never do.

use std::path::PathBuf;
use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const LATEST: &str = "https://github.com/qmu/hrns/releases/latest";
const DAY: u64 = 24 * 60 * 60;

static FOUND: Mutex<Option<String>> = Mutex::new(None);

/// Starts the check in the background: now if the last one is a day old, then once a day.
pub fn start() {
    if std::env::var_os("HRNS_NO_UPDATE_CHECK").is_some_and(|v| !v.is_empty() && v != "0") { return; }
    let Some(cache) = cache_path() else { return };
    if let Some((_, tag)) = read_cache(&cache) { remember(&tag); }
    let _ = std::thread::Builder::new().name("update-check".into()).spawn(move || loop {
        let fresh = read_cache(&cache).is_some_and(|(at, _)| now().saturating_sub(at) < DAY);
        if !fresh && let Some(tag) = fetch() {
            let _ = std::fs::create_dir_all(cache.parent().unwrap_or(&cache));
            let _ = std::fs::write(&cache, format!("{} {tag}\n", now()));
            remember(&tag);
        }
        std::thread::sleep(Duration::from_secs(DAY));
    });
}

/// The one-line notice, if a newer release is known.
pub fn notice() -> Option<String> {
    FOUND.lock().ok()?.clone().map(|tag| format!("hrns {tag} が出ています（いまは {}）。インストールスクリプトを再実行すると更新できます。", env!("CARGO_PKG_VERSION")))
}

/// The notice once per newly found release, for a log that should not repeat it.
pub fn take_notice() -> Option<String> {
    static TOLD: Mutex<Option<String>> = Mutex::new(None);
    let found = FOUND.lock().ok()?.clone()?;
    let mut told = TOLD.lock().ok()?;
    (told.as_deref() != Some(found.as_str())).then(|| { *told = Some(found); notice() }).flatten()
}

fn remember(tag: &str) {
    if newer(tag, env!("CARGO_PKG_VERSION")) && let Ok(mut found) = FOUND.lock() { *found = Some(tag.to_owned()); }
}

fn fetch() -> Option<String> {
    let agent = ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(10))).max_redirects(0)
        .http_status_as_error(false).build().new_agent();
    let response = agent.get(LATEST).call().ok()?;
    tag_of(response.headers().get("location")?.to_str().ok()?)
}

fn tag_of(location: &str) -> Option<String> {
    let tag = location.rsplit_once("/tag/")?.1.trim();
    version(tag).map(|_| tag.to_owned())
}

fn version(text: &str) -> Option<(u64, u64, u64)> {
    let mut parts = text.trim_start_matches('v').splitn(3, '.').map(|p| p.parse::<u64>().ok());
    Some((parts.next()??, parts.next()??, parts.next()??))
}

fn newer(tag: &str, current: &str) -> bool {
    matches!((version(tag), version(current)), (Some(a), Some(b)) if a > b)
}

fn cache_path() -> Option<PathBuf> {
    let home = PathBuf::from(std::env::var_os("HOME")?);
    home.is_absolute().then(|| home.join(".local/share/hrns/latest-release"))
}

fn read_cache(path: &PathBuf) -> Option<(u64, String)> {
    let text = std::fs::read_to_string(path).ok()?;
    let (at, tag) = text.trim().split_once(' ')?;
    Some((at.parse().ok()?, tag.to_owned()))
}

fn now() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0) }

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_the_tag_from_the_latest_release_redirect() {
        assert_eq!(tag_of("https://github.com/qmu/hrns/releases/tag/v0.2.0").as_deref(), Some("v0.2.0"));
        assert_eq!(tag_of("https://github.com/qmu/hrns/releases"), None);
        assert_eq!(tag_of("https://github.com/qmu/hrns/releases/tag/nightly"), None);
    }

    #[test]
    fn only_a_higher_version_counts_as_newer() {
        assert!(newer("v0.2.0", "0.1.0"));
        assert!(newer("v0.10.0", "0.9.3"));
        assert!(!newer("v0.1.0", "0.1.0"));
        assert!(!newer("v0.0.9", "0.1.0"));
        assert!(!newer("garbage", "0.1.0"));
    }

    #[test]
    fn the_cache_keeps_when_and_what() {
        let dir = std::env::temp_dir().join(format!("hrns-update-check-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("latest-release");
        std::fs::write(&path, "1700000000 v0.3.1\n").unwrap();
        assert_eq!(read_cache(&path), Some((1_700_000_000, "v0.3.1".into())));
        std::fs::write(&path, "broken").unwrap();
        assert_eq!(read_cache(&path), None);
        let _ = std::fs::remove_dir_all(dir);
    }
}
