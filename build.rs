//! Records which commit a binary was built from, so `hrns --version` can say it.
fn main() {
    if std::env::var_os("CARGO_FEATURE_FULL").is_some()
        && std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        desktop_capture();
    }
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

// ScreenCaptureKit's completion handlers use Objective-C blocks. Keep that ABI
// in a small native bridge compiled with the system toolchain.
fn desktop_capture() {
    use std::{env, path::PathBuf, process::Command};
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    let arch = match env::var("CARGO_CFG_TARGET_ARCH").unwrap().as_str() {
        "aarch64" => "arm64",
        "x86_64" => "x86_64",
        _ => panic!("unsupported macOS architecture"),
    };
    for name in ["capture", "overlay", "voice", "live"] {
        let obj = out.join(format!("{name}.o"));
        let source = format!("src/desktop/{name}.m");
        assert!(Command::new("xcrun")
            .args(["clang", "-arch", arch, "-mmacosx-version-min=11.0", "-fobjc-arc", "-Os", "-c", &source, "-o"])
            .arg(&obj).status().unwrap().success());
        println!("cargo:rustc-link-arg-bin=hrns={}", obj.display());
        println!("cargo:rerun-if-changed={source}");
    }
    println!("cargo:rerun-if-changed=src/desktop/voice.plist");
    println!("cargo:rustc-link-arg-bin=hrns=-Wl,-sectcreate,__TEXT,__info_plist,src/desktop/voice.plist");
    println!("cargo:rustc-link-arg-bin=hrns=-Wl,-framework,Speech,-framework,AVFoundation");
    println!("cargo:rustc-link-arg-bin=hrns=-Wl,-framework,CoreMedia,-framework,CoreVideo,-framework,ImageIO");
    // @available uses Clang's platform check. Rust's optimized link does
    // not necessarily pull in the compiler runtime that provides it.
    let runtime = Command::new("xcrun")
        .args(["clang", "-print-file-name=libclang_rt.osx.a"])
        .output().expect("locate the macOS Clang runtime");
    assert!(runtime.status.success());
    let runtime = String::from_utf8(runtime.stdout).unwrap();
    println!("cargo:rustc-link-arg-bin=hrns={}", runtime.trim());
    println!("cargo:rustc-link-arg-bin=hrns=-lobjc");
    println!("cargo:rustc-link-arg-bin=hrns=-Wl,-framework,Foundation,-framework,AppKit");
    println!("cargo:rustc-link-arg-bin=hrns=-Wl,-weak_framework,ScreenCaptureKit");
}
