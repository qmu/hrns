use super::*;
use serde_json::json;

fn entry(path: &str, name: &str) -> Value {
    json!({"uri":format!("skill://{path}/SKILL.md"),
        "frontmatter":{"name":name,"description":"Release: safely"},
        "resources":[{"uri":format!("skill://{path}/SKILL.md"),"digest":format!("sha256:{}", "a".repeat(64)),"size":128}]})
}

fn origin(server: &str) -> Origin {
    Origin::bind(server, &json!(server)).unwrap()
}

#[test]
fn mcp_manifest_bounds_and_nested_subjects() {
    let origin = origin("one");
    let mut raw = entry("team/release", "release");
    let files = raw["resources"].as_array_mut().unwrap();
    files.push(json!({"uri":"skill://team/release/child/SKILL.md","digest":format!("sha256:{}", "b".repeat(64)),"size":32}));
    files.push(json!({"uri":"skill://team/release/child/refs.txt","digest":format!("sha256:{}", "c".repeat(64)),"size":16}));
    let skill = RemoteSkill::parse(&origin, &raw).unwrap();
    assert_eq!(skill.manifest.files().len(), 3);
    assert!(!skill.owns("skill://team/release/child/refs.txt"));
    assert!(skill.owns("skill://team/release/SKILL.md"));
    for uri in [
        "skill://team/%2e%2e/release/SKILL.md",
        "skill://team//release/SKILL.md",
        "skill://team/release/../SKILL.md",
    ] {
        assert!(entry_path(uri).is_err());
    }
    raw["resources"][2]["uri"] = json!("skill://team/release/child/release%20notes.txt");
    assert!(RemoteSkill::parse(&origin, &raw).is_ok());
    raw["resources"][2]["size"] = json!(MAX_BYTES);
    assert!(RemoteSkill::parse(&origin, &raw).is_err());
    raw["resources"] = json!("dynamic");
    assert!(RemoteSkill::parse(&origin, &raw).is_err());
}

#[test]
fn mcp_manifest_verifies_exact_frontmatter_with_colon_fallback() {
    let skill = RemoteSkill::parse(&origin("one"), &entry("release", "release")).unwrap();
    assert!(
        skill
            .verify_frontmatter("---\nname: release\ndescription: Release: safely\n---\nbody")
            .is_ok()
    );
    assert!(
        skill
            .verify_frontmatter(
                "---\nname: release\ndescription: Release: safely\nlicense: MIT\n---\nbody"
            )
            .is_err()
    );
    assert!(
        skill
            .verify_frontmatter("---\nname: release\ndescription: Release safely\n---\nbody")
            .is_err()
    );
}

#[test]
fn mcp_catalog_keeps_origins_and_reports_collisions() {
    let a = origin("a");
    let b = origin("b");
    let rows = [
        RemoteSkill::parse(&a, &entry("org/release", "release")).unwrap(),
        RemoteSkill::parse(&a, &entry("ops/release", "release")).unwrap(),
        RemoteSkill::parse(&b, &entry("release", "release")).unwrap(),
    ];
    let (rows, warnings) = namespace(rows.into_iter().map(|skill| (skill, false)), ["release"]);
    assert_eq!(
        rows.iter().map(|row| row.id.as_str()).collect::<Vec<_>>(),
        ["a:ops/release", "a:org/release", "b:release"]
    );
    assert!(
        warnings
            .iter()
            .any(|line| line.contains("same_server_name_collision"))
    );
    assert!(
        warnings
            .iter()
            .any(|line| line.contains("cross_origin_same_name"))
    );
}
