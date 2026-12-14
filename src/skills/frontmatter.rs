#[allow(dead_code)]
pub(crate) struct Parsed {
    pub name: Option<String>,
    pub description: Option<String>,
    pub license: Option<String>,
    pub compatibility: Option<String>,
    pub metadata: Vec<(String, String)>,
    pub allowed_tools: Vec<String>,
    pub disable_model_invocation: bool,
    pub body_offset: usize,
    pub warnings: Vec<(&'static str, String)>,
}

pub(crate) fn parse(raw: &str) -> std::result::Result<Parsed, (&'static str, String)> {
    let mut lines = raw.split_inclusive('\n');
    let opening = lines.next().unwrap_or_default();
    if opening.trim_end() != "---" {
        return Err((
            "missing_frontmatter",
            "Expected frontmatter starting with ---".into(),
        ));
    }
    let mut parsed = Parsed {
        name: None,
        description: None,
        license: None,
        compatibility: None,
        metadata: Vec::new(),
        allowed_tools: Vec::new(),
        disable_model_invocation: false,
        body_offset: opening.len(),
        warnings: Vec::new(),
    };
    for line in lines {
        parsed.body_offset += line.len();
        if line.trim_end() == "---" {
            return Ok(parsed);
        }
        if let Some((key, value)) = line.split_once(':') {
            let value = value.trim();
            match key {
                "name" => parsed.name = Some(value.to_owned()),
                "description" => {
                    let sanitized = value.replace(char::is_control, " ");
                    parsed.description =
                        Some(sanitized.split_whitespace().collect::<Vec<_>>().join(" "));
                }
                "disable-model-invocation" => parsed.disable_model_invocation = value == "true",
                _ => {}
            }
        }
    }
    Err(("unclosed_frontmatter", "Expected closing ---".into()))
}
