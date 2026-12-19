//! A final voice command may select one operation. Never parse model text as speech.
use super::policy::*;
use serde_json::{Value, json};

fn width(c: char) -> char {
    match c {
        '！'..='～' => char::from_u32(c as u32 - 0xfee0).unwrap(),
        '　' => ' ',
        '｡'..='ﾟ' => "。「」、・ヲァィゥェォャュョッーアイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワン゙゚"
            .chars().nth(c as usize - '｡' as usize).unwrap(),
        _ => c,
    }
}

pub(super) fn normalized(s: &str) -> String {
    let mut folded = String::new();
    for c in s.chars().map(width) {
        if matches!(c, '\u{3099}' | '\u{309a}')
            && let Some(prev) = folded.pop()
        {
            let (base, voiced) = if c == '\u{3099}' {
                (
                    "カキクケコサシスセソタチツテトハヒフヘホウ",
                    "ガギグゲゴザジズゼゾダヂヅデドバビブベボヴ",
                )
            } else {
                ("ハヒフヘホ", "パピプペポ")
            };
            if let Some(i) = base.chars().position(|v| v == prev) {
                folded.push(voiced.chars().nth(i).unwrap());
                continue;
            }
            folded.push(prev);
        }
        folded.push(c);
    }
    folded
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_lowercase()
}

fn phrase(s: &str) -> &str {
    s.trim()
        .trim_end_matches(['。', '！', '？', '.', '!', '?'])
        .trim_end()
}

pub(super) fn speed_change(text: &str) -> Option<bool> {
    match normalized(phrase(text)).as_str() {
        "ゆっくり" | "slower" => Some(false),
        "速く" | "faster" => Some(true),
        _ => None,
    }
}

fn unquote(s: &str) -> Option<&str> {
    let s = s.trim();
    for (open, close) in [
        ('「', '」'),
        ('『', '』'),
        ('“', '”'),
        ('‘', '’'),
        ('"', '"'),
        ('\'', '\''),
        ('＂', '＂'),
    ] {
        if s.starts_with(open) || s.ends_with(close) {
            let inner = s.strip_prefix(open)?.strip_suffix(close)?;
            return (!inner.contains([open, close]) && !inner.trim().is_empty()).then_some(inner);
        }
    }
    (!s.is_empty()).then_some(s)
}

fn label_action(text: &str) -> Option<(String, Option<String>)> {
    if text.chars().any(char::is_control) || text.contains("{{") {
        return None;
    }
    let raw = phrase(text);
    // Keep payload case, width and internal spaces exactly as recognized.
    let syntax: String = raw.chars().map(|c| width(c).to_ascii_lowercase()).collect();
    let set = |label: &str, value: &str| {
        let value = unquote(value)?;
        if value.len() > 2048 {
            return None;
        }
        Some((normalized(unquote(label)?), Some(value.to_owned())))
    };
    if let Some(rest) = syntax.strip_prefix("type ") {
        let (value, _) = rest.rsplit_once(" into ")?;
        if value.contains(" into ") {
            return None;
        }
        // Folding changes UTF-8 byte lengths, but keeps one scalar per input.
        let mut chars = raw.chars();
        chars.nth(4)?;
        let literal: String = chars.by_ref().take(value.chars().count()).collect();
        chars.nth(5)?;
        return set(chars.as_str(), &literal);
    }
    for suffix in ["と入力して", "と入力"] {
        if let Some(rest) = raw.strip_suffix(suffix) {
            let (label, value) = rest.split_once('に')?;
            return set(label, value);
        }
    }
    let folded = normalized(raw);
    let s = folded
        .strip_prefix("could you ")
        .or_else(|| folded.strip_prefix("can you "))
        .unwrap_or(&folded);
    let s = s.strip_prefix("please ").unwrap_or(s);
    let label = ["press ", "click ", "tap "]
        .iter()
        .find_map(|v| s.strip_prefix(v))
        .or_else(|| {
            [
                "を押して",
                "をクリックして",
                "をクリック",
                "をタップして",
                "をタップ",
                "押して",
                "クリックして",
                "クリック",
            ]
            .iter()
            .find_map(|v| s.strip_suffix(v))
        })?;
    Some((unquote(label)?.to_owned(), None))
}

pub(super) fn exact(text: &str, ax: &[Element]) -> Option<Command> {
    let (label, value) = label_action(text)?;
    let mut hits = ax.iter().enumerate().filter_map(|(i, e)| {
        // A capped AX title can be a prefix. Do not infer an exact match from it.
        // Speech can omit the final particle in 次へ. Count both spellings
        // together so a second actionable match still blocks local selection.
        let name = normalized(&e.label);
        let next = value.is_none() && label == "次" && name == "次へ" && e.press;
        if e.label.chars().count() >= 48 || (name != label && !next) {
            return None;
        }
        let cmd = match &value {
            Some(value) => Command::Set(i + 1, value.clone()),
            None if e.press => Command::Press(i + 1),
            None => Command::Focus(i + 1),
        };
        cmd.target(ax).map(|_| cmd)
    });
    let cmd = hits.next()?;
    hits.next().is_none().then_some(cmd)
}

pub(super) fn browser(bundle: &str) -> bool {
    matches!(
        bundle,
        "com.apple.Safari"
            | "com.google.Chrome"
            | "org.mozilla.firefox"
            | "com.microsoft.edgemac"
            | "com.brave.Browser"
            | "org.chromium.Chromium"
    )
}

pub(super) fn shortcut(text: &str, browser: bool) -> Option<Command> {
    let s = normalized(phrase(text));
    let key = match s.strip_prefix("please ").unwrap_or(&s) {
        "scroll down" | "下にスクロール" | "下にスクロールして" | "下へスクロール" => {
            "pagedown"
        }
        "scroll up" | "上にスクロール" | "上にスクロールして" | "上へスクロール" => {
            "pageup"
        }
        "find" | "open find" | "open the find bar" | "検索" | "検索して" | "検索バーを開いて" => {
            "cmd+f"
        }
        "undo" | "undo that" | "元に戻す" | "元に戻して" | "取り消して" => "cmd+z",
        "back" | "go back" | "戻る" | "戻って" if browser => "cmd+[",
        "forward" | "go forward" | "進む" | "進んで" if browser => "cmd+]",
        "reload" | "reload the page" | "再読み込み" | "再読み込みして" | "更新して" if browser => {
            "cmd+r"
        }
        "new tab" | "open a new tab" | "新しいタブ" | "新しいタブを開いて" if browser => {
            "cmd+t"
        }
        _ => return None,
    };
    Some(Command::Key(key.into()))
}

// An explicit request for direct canvas manipulation cannot be implemented
// by pressing a nearby AX control. This guard never grants drive authority.
pub(super) fn canvas_input(text: &str) -> bool {
    let s = normalized(text);
    (s.split_whitespace()
        .any(|word| word.trim_matches(|c: char| !c.is_alphabetic()) == "canvas")
        || s.contains("キャンバス"))
        && (s
            .split_whitespace()
            .any(|word| matches!(word, "drag" | "draw" | "play" | "paint" | "crop"))
            || ["ドラッグ", "描", "操作", "トリミング"]
                .iter()
                .any(|word| s.contains(word)))
}

pub(super) fn followup_question(text: &str) -> bool {
    let s = normalized(phrase(text));
    s.starts_with("tell me ") || s.starts_with("and tell me ") || s.ends_with("を教えて")
}

pub(super) fn question(text: &str) -> bool {
    let s = normalized(phrase(text));
    let s = s.strip_prefix("please ").unwrap_or(&s);
    s.starts_with("what does ")
        || s.starts_with("what is on the screen")
        || s.starts_with("what is this")
        || s.starts_with("what's on the screen")
        || s.starts_with("read the screen")
        || s.starts_with("read this")
        || s.starts_with("what ") && s.contains("screen")
        || s.contains("画面") && (s.contains('何') || s.contains("なに") || s.contains("読んで"))
        // Ending at the topic particle asks about the topic (recognition may drop 「何」).
        || s.contains("画面") && s.trim_end_matches(['?', '？', '。']).ends_with('は')
        || matches!(s, "これは何" | "これを読んで" | "何て書いてある")
}

// A switch followed by a read is an action first. Never route it as a
// question about the pane visible before the switch.
pub(super) fn tab_read(text: &str) -> Option<String> {
    let text = normalized(phrase(text));
    let s = text.strip_prefix("please ").unwrap_or(&text);
    let (label, question) = if let Some(rest) = s.strip_prefix("switch to ") {
        rest.strip_prefix("the ")
            .unwrap_or(rest)
            .split_once(" tab and tell me ")?
    } else {
        let (label, rest) = s.split_once("タブに切り替えて")?;
        (
            label,
            rest.trim_start_matches(['、', ',', ' '])
                .strip_suffix("を教えて")?,
        )
    };
    if question.trim().is_empty() {
        return None;
    }
    Some(unquote(label)?.to_owned())
}

pub(super) fn read_verbatim(text: &str) -> bool {
    matches!(
        normalized(phrase(text)).as_str(),
        "what does this say"
            | "read the screen"
            | "read this"
            | "これを読んで"
            | "画面を読んで"
            | "何て書いてある"
            | "画面には何と書いてある"
    )
}

pub(crate) fn request(text: &str, app: &str, allow_drive: bool, locked: bool) -> Value {
    // A spoken question only reads the screen, with or without the drive grant.
    let mode = if question(text) && !locked {
        Mode::Guide
    } else if allow_drive && shortcut(text, true).is_some() {
        Mode::Drive
    } else {
        Mode::Background
    };
    json!({"goal":text,"target_app":app,"mode":mode})
}
