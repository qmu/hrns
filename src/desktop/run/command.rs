use super::*;

// Deserialize directly, never through Value (which collapses duplicate keys).
#[derive(serde::Deserialize)]
#[serde(tag = "command", rename_all = "snake_case", deny_unknown_fields)]
enum Action {
    Press { id: usize },
    Focus { id: usize },
    Read { id: usize },
    App { index: usize },
    Set { id: usize, text: String },
    Rename { id: usize, text: String },
    SetFrom { id: usize, slot: u8 },
    Circle { id: usize, text: String },
    Label { point: Point, text: String },
    Arrow { start: Point, end: Point },
    Drag { start: Point, end: Point },
    Scroll { point: Point, delta: Point },
    Click { point: Point },
    Key { key: String },
    Type { text: String },
    Say { text: String },
    Done { text: String },
    Fail { text: String },
    Wait {},
}

pub(super) fn parse(line: &str) -> Result<Command> {
    if !line.trim_start().starts_with('{') {
        return Command::parse(line);
    }
    let line = line.strip_suffix('\n').unwrap_or(line);
    let line = line.strip_suffix('\r').unwrap_or(line);
    if line.len() > 4096 || line.chars().any(char::is_control) {
        bail!("invalid_actor_command")
    }
    let cmd = match serde_json::from_str::<Action>(line)? {
        Action::Press { id } => Command::Press(id),
        Action::Focus { id } => Command::Focus(id),
        Action::Read { id } => Command::Read(id),
        Action::App {
            index: index @ 1..=4,
        } => Command::App(index),
        Action::Set { id, text } => Command::Set(id, text),
        Action::Rename { id, text } => Command::Rename(id, text),
        Action::SetFrom {
            id,
            slot: slot @ 1..=8,
        } => Command::SetFrom(id, slot),
        Action::Circle { id, text } => Command::Circle(id, text),
        Action::Label { point, text } => Command::Label(point, text),
        Action::Arrow { start, end } => Command::Arrow(start, end),
        Action::Drag { start, end } => Command::Drag(start, end),
        Action::Scroll {
            point,
            delta: [x, y],
        } => Command::Scroll(point, x, y),
        Action::Click { point } => Command::Click(point),
        Action::Key { key } if !key.contains('"') && !key.chars().any(char::is_control) => {
            Command::Key(key)
        }
        Action::Type { text } => Command::Type(text),
        Action::Say { text } => Command::Say(text),
        Action::Done { text } => Command::Done(text),
        Action::Fail { text } => Command::Fail(text),
        Action::Wait {} => Command::Wait,
        _ => bail!("invalid_actor_command"),
    };
    // Share the DSL's submit veto, ID ranges, quoting and payload limits.
    let canonical = cmd.line();
    if gate::blocked_submit(&canonical) {
        bail!("confirmation_required")
    }
    Command::parse(&canonical)
}

#[test]
fn rename_compact_command_round_trips() {
    assert_eq!(parse(r#"{"command":"rename","id":1,"text":"cover.txt"}"#).unwrap().line(), r#"rename #1 "cover.txt""#);
}

#[test]
fn carriage_return_only_at_line_end() {
    for line in ["wait\r", "wait\r\n", "{\"command\":\"wait\"}\r\n"] {
        assert_eq!(parse(line).unwrap(), Command::Wait);
    }
    assert!(parse("wa\rit").is_err());
    assert!(plan::parse("[\"last\",0,0,1,1,1,1,0] wait\r").is_some());
}
