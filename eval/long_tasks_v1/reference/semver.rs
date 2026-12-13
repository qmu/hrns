#[derive(Eq, Ord, PartialEq, PartialOrd)]
enum Identifier<'a> {
    Number(u32),
    Text(&'a str),
}

fn number(s: &str) -> Option<u32> {
    if (s.len() > 1 && s.starts_with('0')) || !s.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

fn identifiers(s: &str) -> Option<impl Iterator<Item = &str>> {
    s.split('.')
        .all(|part| {
            !part.is_empty() && part.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
        })
        .then(|| s.split('.'))
}

type Precedence<'a> = ([u32; 3], bool, Vec<Identifier<'a>>);

fn precedence(version: &str) -> Option<Precedence<'_>> {
    let version = if let Some((head, build)) = version.split_once('+') {
        let _ = identifiers(build)?;
        head
    } else {
        version
    };
    let (core, pre) = version
        .split_once('-')
        .map_or((version, None), |(c, p)| (c, Some(p)));
    let mut components = core.split('.');
    let key = [
        number(components.next()?)?,
        number(components.next()?)?,
        number(components.next()?)?,
    ];
    if components.next().is_some() {
        return None;
    }
    let mut ids = Vec::new();
    if let Some(pre) = pre {
        for id in identifiers(pre)? {
            ids.push(if id.bytes().all(|b| b.is_ascii_digit()) {
                Identifier::Number(number(id)?)
            } else {
                Identifier::Text(id)
            });
        }
    }
    Some((key, pre.is_none(), ids))
}

fn sort(input: &str) -> Option<String> {
    let mut entries: Vec<_> = input
        .split(',')
        .map(|v| Some((precedence(v)?, v)))
        .collect::<Option<_>>()?;
    entries.sort_by(|a, b| a.0.cmp(&b.0));
    Some(
        entries
            .into_iter()
            .map(|(_, v)| v)
            .collect::<Vec<_>>()
            .join(","),
    )
}

pub(super) fn run(input: &str) -> String {
    sort(input).unwrap_or_else(|| "ERR".into())
}
