fn name(s: &str) -> bool {
    !s.is_empty()
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

fn trim(s: &str) -> &str {
    s.trim_matches([' ', '\t'])
}

fn query(input: &str) -> Option<&str> {
    let mut lines = input.split('\n');
    let (section, key) = lines.next()?.split_once('.')?;
    if !name(section) || !name(key) {
        return None;
    }
    let (mut current, mut result) = ("", "MISSING");
    for line in lines.map(trim) {
        if line.is_empty() || line.starts_with(['#', ';']) {
            continue;
        }
        if let Some(heading) = line.strip_prefix('[') {
            current = trim(heading.strip_suffix(']')?);
            if !name(current) {
                return None;
            }
        } else {
            let (k, value) = line.split_once('=')?;
            let k = trim(k);
            if current.is_empty() || !name(k) {
                return None;
            }
            if current == section && k == key {
                result = trim(value);
            }
        }
    }
    Some(result)
}

pub(super) fn run(input: &str) -> String {
    query(input).unwrap_or("ERR").into()
}
