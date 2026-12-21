use std::{
    fs,
    os::unix::fs::{DirBuilderExt, PermissionsExt},
    path::{Path, PathBuf},
};

pub fn create_home(home: &Path) {
    fs::DirBuilder::new().mode(0o700).create(home).unwrap();
}

// Cargo's binary may be hard-linked or group-writable. Keep one private copy
// outside the workspace for both approval and launch.
pub fn copy_hrns(home: &Path) -> PathBuf {
    let path = home.join("hrns");
    fs::copy(env!("CARGO_BIN_EXE_hrns"), &path).unwrap();
    fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).unwrap();
    path
}
