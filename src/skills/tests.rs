use super::*;
use std::{
    ffi::CString,
    fs,
    os::unix::ffi::{OsStrExt, OsStringExt},
    os::unix::fs::symlink,
};

const DOCUMENT: &str = "---\nname: sample\ndescription: A skill\n---\nInstructions\n";

struct Fixture {
    temp: PathBuf,
    roots: Roots,
}

impl Fixture {
    fn new() -> Self {
        let template = std::env::temp_dir().join("hrns-skills-XXXXXX");
        let mut bytes = CString::new(template.as_os_str().as_bytes())
            .unwrap()
            .into_bytes_with_nul();
        assert!(!unsafe { libc::mkdtemp(bytes.as_mut_ptr().cast()) }.is_null());
        bytes.pop();
        let temp = PathBuf::from(std::ffi::OsString::from_vec(bytes));
        let base = temp.canonicalize().unwrap();
        let workspace = base.join("workspace");
        let home = base.join("home");
        fs::create_dir(&workspace).unwrap();
        fs::create_dir(&home).unwrap();
        Self {
            temp,
            roots: Roots {
                workspace,
                home: Some(home),
                protected: Vec::new(),
            },
        }
    }

    fn project(&self, relative: &str) -> PathBuf {
        self.roots.workspace.join(relative)
    }

    fn add(&self, relative: &str, text: &str) -> PathBuf {
        write_skill(self.project(relative), text)
    }

    fn scan(&self) -> Discovery {
        discover(&self.roots, &AtomicBool::new(false))
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.temp).unwrap();
    }
}

fn write_skill(dir: PathBuf, text: &str) -> PathBuf {
    fs::create_dir_all(&dir).unwrap();
    fs::write(dir.join("SKILL.md"), text).unwrap();
    dir
}

#[test]
fn activation_refuses_replaced_directories() {
    for link in [false, true] {
        let fixture = Fixture::new();
        let dir = fixture.add(".skills/sample", DOCUMENT);
        let scan = fixture.scan();
        let old = dir.with_file_name("old");
        fs::rename(&dir, &old).unwrap();
        if link {
            symlink(&old, &dir).unwrap();
        } else {
            write_skill(dir, DOCUMENT);
        }
        let error = scan.activate("sample").err().expect("replacement accepted");
        assert!(error.to_string().contains("changed"), "{error}");
    }
}

#[test]
fn discovery_diagnoses_linked_documents() {
    for hard_link in [false, true] {
        let fixture = Fixture::new();
        let target = fixture.project("outside.md");
        fs::write(&target, DOCUMENT).unwrap();
        let dir = fixture.project(".skills/sample");
        fs::create_dir_all(&dir).unwrap();
        let doc = dir.join("SKILL.md");
        if hard_link {
            fs::hard_link(&target, doc).unwrap();
        } else {
            symlink(&target, doc).unwrap();
        }
        let scan = fixture.scan();
        assert!(scan.skills.is_empty());
        let code = if hard_link {
            "unreadable_skill"
        } else {
            "symlink_skipped"
        };
        assert!(scan.diagnostics.iter().any(|d| d.code == code));
    }
}

#[test]
fn active_reads_refuse_links_and_invalid_paths() {
    let fixture = Fixture::new();
    let dir = fixture.add(".skills/sample", DOCUMENT);
    fs::write(dir.join("plain.txt"), "visible\nnext\n").unwrap();
    symlink(dir.join("plain.txt"), dir.join("linked.txt")).unwrap();
    symlink(&dir, dir.join("linked-dir")).unwrap();
    let scan = fixture.scan();
    let activation = scan.activate("sample").unwrap();
    assert_eq!(activation.resources, ["plain.txt"]);
    assert_eq!(
        scan.read_page("sample", "plain.txt", 0, 4).unwrap().content,
        "visi"
    );
    assert_eq!(
        scan.read_lines("sample", "plain.txt", 1, Some(1), 128)
            .unwrap()
            .content,
        "1: visible"
    );
    assert_eq!(
        scan.read_page("sample", "./plain.txt", 0, 4)
            .unwrap()
            .content,
        "visi"
    );
    for path in [
        "linked.txt",
        "linked-dir/plain.txt",
        "../sample/plain.txt",
        "/abs",
        "a\0b",
    ] {
        assert!(scan.read_page("sample", path, 0, 4).is_err(), "{path:?}");
        assert!(
            scan.read_lines("sample", path, 1, None, 128).is_err(),
            "{path:?}"
        );
    }
}

#[test]
fn protected_file_inside_skill_is_refused() {
    let mut fixture = Fixture::new();
    let dir = fixture.add(".skills/sample", DOCUMENT);
    let key = dir.join("key.txt");
    fs::write(&key, "fixture secret").unwrap();
    fixture.roots.protected.push(key);
    let scan = fixture.scan();
    assert!(scan.activate("sample").unwrap().resources.is_empty());
    assert!(scan.read_page("sample", "key.txt", 0, 4).is_err());
    assert!(scan.read_lines("sample", "key.txt", 1, None, 128).is_err());
}

fn parse(text: &str) -> frontmatter::Parsed {
    frontmatter::parse(text).unwrap()
}

fn parse_error(text: &str) -> &'static str {
    frontmatter::parse(text)
        .err()
        .expect("invalid YAML accepted")
        .0
}

#[test]
fn discovery_loads_top_level_plain_colons_with_warnings() {
    let fixture = Fixture::new();
    fixture.add(
        ".skills/sample",
        "---\nname: sample\n\
         description: Use this skill when: asked about PDFs # trailing\n\
         license: Terms: # trailing\n\
         compatibility: 'Platform: macOS'\n\
         custom: Kind: value#literal\n\
         ---\nInstructions\n",
    );
    let scan = fixture.scan();
    let skill = scan.get("sample").expect("skill with plain colon skipped");
    assert_eq!(skill.description, "Use this skill when: asked about PDFs");
    assert_eq!(skill.license.as_deref(), Some("Terms:"));
    assert_eq!(skill.compatibility.as_deref(), Some("Platform: macOS"));
    assert_eq!(scan.diagnostics.len(), 3);
    assert!(
        scan.diagnostics
            .iter()
            .all(|d| { matches!(d.level, Level::Warning) && d.code == "yaml_colon_fallback" })
    );
    assert_eq!(scan.activate("sample").unwrap().body, "Instructions\n");
}

#[test]
fn discovery_skips_invalid_names_and_other_malformed_yaml_with_colons() {
    for (fields, code) in [
        ("name: bad: name\n", "invalid_name"),
        ("metadata:\n  author: Ada: Example\n", "unsupported_yaml"),
        ("allowed-tools:\n  - Read: Grep\n", "unsupported_yaml"),
        (
            "license: Terms: value\n  continuation\n",
            "unsupported_yaml",
        ),
        ("license: Terms\n  note: value\n", "unsupported_yaml"),
        ("license: {one: two}\n", "unsupported_yaml"),
        ("license: &anchor one: two\n", "unsupported_yaml"),
        ("license: !tag one: two\n", "unsupported_yaml"),
        ("license: - one: two\n", "unsupported_yaml"),
        ("license: \"missing: close\n", "unsupported_yaml"),
        ("license: one:\ttwo\n", "unsupported_yaml"),
        ("license:one: two\n", "unsupported_yaml"),
    ] {
        let fixture = Fixture::new();
        fixture.add(
            ".skills/sample",
            &format!("---\ndescription: A skill\n{fields}---\n"),
        );
        let scan = fixture.scan();
        assert!(scan.skills.is_empty(), "{fields:?}");
        assert_eq!(scan.diagnostics.len(), 1, "{fields:?}");
        assert_eq!(scan.diagnostics[0].code, code, "{fields:?}");
    }
}

#[test]
fn parser_supports_scalars_lists_comments_bom_and_crlf() {
    let raw = "\u{feff}---\r\n\
        name: sample # comment\r\n\
        description: A plain # comment\r\n  continuation with a # comment\r\n\
        license: 'It''s # literal' # trailing\r\n\
        compatibility: \"a\\n\\t\\u3042\\\\\\\"b\" # trailing\r\n\
        metadata:\r\n  author: \"Ada # literal\"\r\n  version: '1.0'\r\n\
        allowed-tools:\r\n  - Read\r\n  - 'Two words'\r\n\
        disable-model-invocation: true\r\n\
        ignored: ignored\r\n\
        ---\r\nBody\r\n";
    let parsed = parse(raw);
    assert_eq!(parsed.name.as_deref(), Some("sample"));
    assert_eq!(
        parsed.description.as_deref(),
        Some("A plain continuation with a")
    );
    assert_eq!(parsed.license.as_deref(), Some("It's # literal"));
    assert_eq!(parsed.compatibility.as_deref(), Some("a\n\tあ\\\"b"));
    assert_eq!(parsed.allowed_tools, ["Read", "Two words"]);
    assert_eq!(
        parsed.metadata,
        [
            ("author".into(), "Ada # literal".into()),
            ("version".into(), "1.0".into())
        ]
    );
    assert!(parsed.disable_model_invocation);
    assert_eq!(&raw[parsed.body_offset..], "Body\r\n");

    let raw = "---\ndescription: \"One\\u0000two\\u0085three\"\nallowed-tools: Read Grep\n---\n";
    let parsed = parse(raw);
    assert_eq!(parsed.description.as_deref(), Some("One two three"));
    assert_eq!(parsed.allowed_tools, ["Read", "Grep"]);
}

#[test]
fn parser_supports_literal_and_folded_blocks_with_chomping() {
    let values = [
        ("|", "one\ntwo\n\nthree\n"),
        ("|-", "one\ntwo\n\nthree"),
        ("|+", "one\ntwo\n\nthree\n\n"),
        (">", "one two\nthree\n"),
        (">-", "one two\nthree"),
        (">+", "one two\nthree\n\n"),
    ];
    for (style, value) in values {
        let text = format!(
            "---\ndescription: yes\nlicense: {style} # style\n  one\n  two\n\n  three\n\n---\n"
        );
        assert_eq!(parse(&text).license.as_deref(), Some(value), "{style}");
    }
    let text = "---\ndescription: >-\n  Extract text\n  from files.\n\n  Supports tables.\n---\n";
    assert_eq!(
        parse(text).description.as_deref(),
        Some("Extract text from files. Supports tables.")
    );
}

#[test]
fn parser_rejects_duplicate_and_unsupported_yaml() {
    assert_eq!(parse_error("description: hi\n"), "missing_frontmatter");
    assert_eq!(
        parse_error("---\ndescription: hi\n"),
        "unclosed_frontmatter"
    );
    assert_eq!(
        parse_error("---\ndescription: # empty\n---\n"),
        "missing_description"
    );
    for fields in [
        "description: hi\ndescription: twice\n",
        "metadata:\n  k: a\n  k: b\n",
    ] {
        let raw = format!("---\n{fields}---\n");
        assert_eq!(parse_error(&raw), "duplicate_key");
    }
    for value in [
        "&anchor hello",
        "*anchor",
        "!tag hello",
        "[one, two]",
        "{one: two}",
        "\"bad\\q\"",
    ] {
        let raw = format!("---\ndescription: {value}\n---\n");
        assert_eq!(parse_error(&raw), "unsupported_yaml", "{value}");
    }
    assert_eq!(
        parse_error("---\ndescription: yes\nmetadata:\n  k:\n    child: v\n---\n"),
        "unsupported_yaml"
    );
    let parsed = parse("---\ndescription: yes\ndisable-model-invocation: on\n---\n");
    assert!(!parsed.disable_model_invocation);
    assert_eq!(parsed.warnings[0].0, "ambiguous_bool");
}

#[test]
fn names_are_validated_and_display_fields_clipped() {
    for name in [
        String::new(),
        ".hidden".into(),
        "-bad".into(),
        "bad/name".into(),
        "é".into(),
        "x".repeat(129),
    ] {
        let raw = format!("---\nname: \"{name}\"\ndescription: yes\n---\n");
        assert_eq!(parse_error(&raw), "invalid_name", "{name}");
    }
    let mut raw = format!(
        "---\nname: {}\ndescription: {}\ncompatibility: {}\nmetadata:\n",
        "A".repeat(65),
        "あ".repeat(1025),
        "日".repeat(501)
    );
    for i in 0..33 {
        raw.push_str(&format!("  key{i}: value\n"));
    }
    raw.push_str("---\n");
    let parsed = parse(&raw);
    assert_eq!(parsed.description.unwrap().chars().count(), 1024);
    assert_eq!(parsed.compatibility.unwrap().chars().count(), 500);
    assert_eq!(parsed.metadata.len(), 32);
    assert_eq!(
        parsed.warnings.iter().map(|w| w.0).collect::<Vec<_>>(),
        [
            "name_too_long",
            "name_format",
            "description_clipped",
            "compatibility_clipped",
            "metadata_clipped"
        ]
    );

    let fixture = Fixture::new();
    fixture.add(".skills/fallback", "---\ndescription: fallback\n---\n");
    fixture.add(".skills/different", DOCUMENT);
    let scan = fixture.scan();
    assert!(scan.get("fallback").is_some());
    assert!(scan.diagnostics.iter().any(|d| d.code == "missing_name"));
    assert!(
        scan.diagnostics
            .iter()
            .any(|d| d.code == "name_dir_mismatch")
    );
}

#[test]
fn managed_and_symlinked_roots_are_skipped() {
    let mut fixture = Fixture::new();
    let target = fixture.add("outside/sample", DOCUMENT);
    fs::create_dir_all(fixture.project(".agents")).unwrap();
    symlink(target.parent().unwrap(), fixture.project(".agents/skills")).unwrap();
    fs::create_dir_all(fixture.project(".skills/managed")).unwrap();
    fixture
        .roots
        .protected
        .push(fixture.project(".skills/managed"));
    symlink(target.parent().unwrap(), fixture.project(".claude")).unwrap();
    let scan = fixture.scan();
    assert!(scan.skills.is_empty());
    assert!(
        scan.diagnostics
            .iter()
            .any(|d| d.code == "managed_root" && d.path == ".skills")
    );
    for path in [".agents/skills", ".claude/skills"] {
        assert!(
            scan.diagnostics
                .iter()
                .any(|d| d.code == "symlink_skipped" && d.path == path),
            "{path}"
        );
    }
}

#[test]
fn resume_requires_the_document_sha_and_directory_identity() {
    let fixture = Fixture::new();
    let dir = fixture.add(".skills/sample", DOCUMENT);
    fs::write(dir.join("guide.txt"), "hello").unwrap();
    let scan = fixture.scan();
    assert!(scan.read_page("sample", "guide.txt", 0, 4).is_err());
    assert!(
        scan.read_lines("sample", "guide.txt", 1, None, 128)
            .is_err()
    );
    assert!(scan.mark_active("sample", "wrong").is_err());
    assert!(scan.read_page("sample", "guide.txt", 0, 4).is_err());

    let activation = scan.activate("sample").unwrap();
    assert_eq!(activation.body, "Instructions\n");
    assert_eq!(
        activation.sha256,
        format!("{:x}", Sha256::digest(DOCUMENT.as_bytes()))
    );
    let resumed = fixture.scan();
    resumed.mark_active("sample", &activation.sha256).unwrap();
    assert_eq!(
        resumed
            .read_page("sample", "guide.txt", 0, 4)
            .unwrap()
            .content,
        "hell"
    );
    fs::rename(&dir, dir.with_file_name("old")).unwrap();
    write_skill(dir, DOCUMENT);
    assert!(resumed.read_page("sample", "guide.txt", 0, 4).is_err());
    assert!(resumed.mark_active("sample", &activation.sha256).is_err());
}

#[test]
fn precedence_and_session_view_use_the_winning_skill() {
    let fixture = Fixture::new();
    let home = fixture.roots.home.as_ref().unwrap();
    let manual = "---\nname: sample\ndescription: Native user skill\nlicense: MIT\ncompatibility: shell\n\
                  metadata:\n  author: Ada\nallowed-tools: Read\ndisable-model-invocation: true\n---\n";
    for root in [
        ".local/share/hrns/skills",
        ".agents/skills",
        ".claude/skills",
    ] {
        write_skill(home.join(root).join("sample"), manual);
    }
    fixture.add(".agents/skills/sample", DOCUMENT);
    fixture.add(
        ".skills/other",
        "---\nname: other\ndescription: Other skill\n---\n",
    );
    let scan = fixture.scan();
    assert_eq!(
        scan.skills
            .iter()
            .map(|s| s.name.as_str())
            .collect::<Vec<_>>(),
        ["sample", "other"]
    );
    assert_eq!(
        scan.diagnostics
            .iter()
            .filter(|d| d.code == "shadowed")
            .count(),
        3
    );
    assert!(scan.diagnostics.iter().all(|d| {
        d.message
            .contains("~/.local/share/hrns/skills/sample/SKILL.md")
    }));
    let view = scan.view(Some(
        &json!({"id":"test", "skills":{"manual":["sample"], "pins":[{"name":"sample"}]}}),
    ));
    assert_eq!(view["session"], "test");
    assert_eq!(
        view["roots"][0],
        json!({"scope":"user", "path":"~/.local/share/hrns/skills", "present":true})
    );
    assert_eq!(
        view["skills"][0],
        json!({
            "name":"sample", "description":"Native user skill", "scope":"user",
            "model_invocable":false, "in_session":true, "active":true,
            "display_path":"~/.local/share/hrns/skills/sample/SKILL.md", "license":"MIT",
            "compatibility":"shell", "allowed_tools":["Read"], "metadata":{"author":"Ada"}
        })
    );
    assert_eq!(view["skills"][1]["in_session"], false);
    assert_eq!(scan.view(None)["skills"][1]["in_session"], true);
    assert_eq!(view["diagnostics"][0]["level"], "warning");
    assert_eq!(
        scan.commands(&|name| name == "/other"),
        [(
            "/sample".into(),
            "スキル · Native user skill".into(),
            "/skill sample $ARGUMENTS".into()
        ),]
    );
}

fn has_scan_limit(scan: &Discovery) -> bool {
    scan.diagnostics
        .iter()
        .any(|d| d.code == "scan_limit_reached")
}

#[test]
fn discovery_limits_depth_and_stops_at_skill_directories() {
    let fixture = Fixture::new();
    fixture.add(".skills/a/b/c/sample", DOCUMENT);
    for dir in [
        ".skills/d/e/f/g/deep",
        ".skills/a/b/c/sample/nested",
        ".skills/.hidden",
        ".skills/node_modules",
    ] {
        fixture.add(dir, "---\nname: skipped\ndescription: skipped\n---\n");
    }
    let scan = fixture.scan();
    assert_eq!(scan.skills.len(), 1);
    assert_eq!(scan.skills[0].name, "sample");
    assert!(has_scan_limit(&scan));
}

#[test]
fn discovery_limits_skills_entries_and_total_directories() {
    let fixture = Fixture::new();
    for i in 0..MAX_SKILLS + 1 {
        let skill = format!("skill-{i:03}");
        fixture.add(
            &format!(".skills/{skill}"),
            &format!("---\nname: {skill}\ndescription: Test\n---\n"),
        );
    }
    let scan = fixture.scan();
    assert_eq!(scan.skills.len(), MAX_SKILLS);
    assert!(has_scan_limit(&scan));

    let fixture = Fixture::new();
    let root = fixture.project(".skills");
    fs::create_dir(&root).unwrap();
    for i in 0..MAX_ENTRIES + 10 {
        fs::write(root.join(format!("entry-{i:03}")), "").unwrap();
    }
    let tree = ReadOnlyTree::open(&fixture.roots.workspace, Path::new(".skills"), &[])
        .unwrap()
        .unwrap();
    let (entries, truncated) = tree.entries(MAX_ENTRIES).unwrap();
    assert_eq!(entries.len(), MAX_ENTRIES);
    assert!(truncated);
    assert!(has_scan_limit(&fixture.scan()));

    let fixture = Fixture::new();
    for branch in ["a", "b", "c"] {
        for i in 0..400 {
            fs::create_dir_all(fixture.project(&format!(".skills/{branch}/{i:03}"))).unwrap();
        }
    }
    fixture.add(".skills/z/sample", DOCUMENT);
    let scan = fixture.scan();
    assert!(scan.skills.is_empty());
    assert!(has_scan_limit(&scan));
}

#[test]
fn discovery_limits_document_frontmatter_total_bytes_and_diagnostics() {
    let fixture = Fixture::new();
    fixture.add(
        ".skills/large",
        &format!("{DOCUMENT}{}", "x".repeat(MAX_SKILL_MD)),
    );
    fixture.add(
        ".skills/header",
        &format!("---\ndescription: {}\n---\n", "x".repeat(MAX_FRONTMATTER)),
    );
    let scan = fixture.scan();
    assert!(scan.skills.is_empty());
    assert_eq!(
        scan.diagnostics
            .iter()
            .filter(|d| d.code == "file_too_large")
            .count(),
        2
    );

    let fixture = Fixture::new();
    let large = format!("{DOCUMENT}{}", "x".repeat(MAX_FRONTMATTER));
    for i in 0..MAX_SCAN_BYTES / MAX_FRONTMATTER {
        fixture.add(&format!(".skills/{i:03}"), &large);
    }
    fixture.add(
        ".skills/z",
        "---\nname: z\ndescription: Beyond total byte budget\n---\n",
    );
    let scan = fixture.scan();
    assert!(scan.get("z").is_none());
    assert!(has_scan_limit(&scan));

    let fixture = Fixture::new();
    for i in 0..MAX_DIAGNOSTICS + 10 {
        fixture.add(&format!(".skills/{i:03}"), "---\n---\n");
    }
    let scan = fixture.scan();
    assert_eq!(scan.diagnostics.len(), MAX_DIAGNOSTICS);
    assert!(has_scan_limit(&scan));
}

#[test]
fn resources_respect_file_depth_and_count() {
    let fixture = Fixture::new();
    let skill = fixture.add(".skills/sample", DOCUMENT);
    for path in [
        "a/b/depth-three",
        "a/b/c/depth-four",
        "a/.hidden",
        "node_modules/cache",
        "__pycache__/cache",
        ".hidden/cache",
    ] {
        let path = skill.join(path);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, "").unwrap();
    }
    let scan = fixture.scan();
    let receipt = scan.activate("sample").unwrap();
    assert_eq!(receipt.resources, ["a/b/depth-three"]);
    assert!(!receipt.resources_truncated);
    for i in 0..MAX_RESOURCES {
        fs::write(skill.join(format!("resource-{i:02}")), "").unwrap();
    }
    let receipt = scan.activate("sample").unwrap();
    assert_eq!(receipt.resources.len(), MAX_RESOURCES);
    assert!(receipt.resources_truncated);
}
