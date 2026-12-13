fn line(words: &[&str], letters: usize, width: usize) -> String {
    if words.len() == 1 {
        return format!("{}{}", words[0], " ".repeat(width - letters));
    }
    let gaps = words.len() - 1;
    let spaces = width - letters;
    let mut out = words[0].to_owned();
    for (i, word) in words[1..].iter().enumerate() {
        out.push_str(&" ".repeat(spaces / gaps + usize::from(i < spaces % gaps)));
        out.push_str(word);
    }
    out
}

fn wrap(input: &str) -> Option<String> {
    let (width, text) = input.split_once(' ')?;
    if !width.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let width: usize = width.parse().ok()?;
    if !(1..=120).contains(&width) {
        return None;
    }
    let mut lines = Vec::new();
    let mut words = Vec::new();
    let mut letters = 0;
    for word in text
        .split([' ', '\t', '\n', '\r', '\x0c'])
        .filter(|w| !w.is_empty())
    {
        let len = word.chars().count();
        if len > width {
            return None;
        }
        if letters + words.len() + len > width {
            lines.push(line(&words, letters, width));
            words.clear();
            letters = 0;
        }
        words.push(word);
        letters += len;
    }
    lines.push(words.join(" "));
    Some(lines.join("\n"))
}

pub(super) fn run(input: &str) -> String {
    wrap(input).unwrap_or_else(|| "ERR".into())
}
