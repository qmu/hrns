//! `scripts/package.py` copies the named Lua modules into a bundle; every name must exist.
use std::path::Path;

#[test]
fn package_script_names_only_existing_lua_modules() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let script = std::fs::read_to_string(root.join("scripts/package.py")).unwrap();
    let mut names = Vec::new();
    for list in ["CORE = (", "STANDARD = (", "FULL = ("] {
        let start = script.find(list).unwrap_or_else(|| panic!("{list} missing")) + list.len();
        let body = &script[start..start + script[start..].find(')').unwrap()];
        names.extend(body.split(',').map(|n| n.trim().trim_matches('"').to_owned()).filter(|n| !n.is_empty()));
    }
    assert!(names.contains(&"core".to_owned()), "{names:?}");
    let missing: Vec<_> = names.iter().filter(|n| !root.join(format!("lua/{n}.lua")).is_file()).collect();
    assert!(missing.is_empty(), "package.py names removed Lua modules: {missing:?}");
}
