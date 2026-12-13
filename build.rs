//! Records which commit a binary was built from, so `hrns --version` can say it.
fn main() {
    let commit = std::process::Command::new("git").args(["rev-parse", "--short=9", "HEAD"]).output().ok()
        .filter(|out| out.status.success())
        .and_then(|out| String::from_utf8(out.stdout).ok())
        .map(|s| s.trim().to_owned())
        .filter(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_hexdigit()));
    let dirty = std::process::Command::new("git").args(["status", "--porcelain", "--untracked-files=no"]).output().ok()
        .is_some_and(|out| out.status.success() && !out.stdout.is_empty());
    let label = match commit { Some(c) if dirty => format!("{c}+changes"), Some(c) => c, None => "unknown".into() };
    println!("cargo:rustc-env=HRNS_COMMIT={label}");
    println!("cargo:rerun-if-changed=.git/HEAD");
    println!("cargo:rerun-if-changed=.git/index");
}
