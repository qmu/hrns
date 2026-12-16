use crate::{
    config::Config,
    error::{Context, Result},
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Job {
    pub goal: String,
    pub target_app: String,
    #[serde(default)]
    pub mode: Mode,
    pub max_steps: Option<u64>,
}

#[derive(Default, Deserialize, Serialize, PartialEq)]
#[serde(rename_all = "kebab-case")]
pub(super) enum Mode {
    #[default]
    DryRun,
    Background,
}

impl Job {
    pub fn parse(input: &str, config: &Config) -> Result<Self> {
        if input.len() > 16384 {
            bail!("input too large")
        }
        let job: Self = serde_json::from_str(input)?;
        if job.goal.trim().is_empty()
            || job.goal.len() > 4096
            || job.goal.contains("{{")
            || job.target_app.trim().is_empty()
            || job.target_app.len() > 256
            || job.target_app.chars().any(char::is_control)
            || job
                .max_steps
                .is_some_and(|n| !(1..=config.computer_max_steps).contains(&n))
        {
            bail!("invalid desktop request")
        }
        Ok(job)
    }
}

pub(super) fn denied(name: &str) -> bool {
    let key = name
        .to_lowercase()
        .replace(|c: char| !c.is_alphanumeric(), "");
    key.is_empty()
        || [
            "hrns",
            "terminal",
            "iterm",
            "ghostty",
            "alacritty",
            "kitty",
            "wezterm",
            "warpterminal",
            "warpdotdev",
            "devwarp",
            "hyperterm",
            "rioapp",
            "tabby",
            "termius",
            "shellfish",
            "contourterminal",
            "securityagent",
            "securityauthorization",
            "coreauth",
            "authorizationhost",
            "systemsettings",
            "systempreferences",
            "keychain",
            "password",
            "1passwd",
            "agilebits",
            "bitwarden",
            "lastpass",
            "dashlane",
            "keepass",
            "strongbox",
            "protonpass",
            "enpass",
            "nordpass",
            "keepersecurity",
            "roboform",
            "safeincloud",
            "macpass",
            "keypass",
            "secretsapp",
            "システム設定",
            "システム環境設定",
            "キーチェーン",
            "パスワード",
            "ターミナル",
        ]
        .iter()
        .any(|token| key.contains(token))
        || matches!(
            key.as_str(),
            "warp" | "hyper" | "rio" | "keeper" | "pass" | "secrets" | "authy"
        )
}

#[derive(Clone, Debug, Serialize, PartialEq)]
pub(super) struct Element {
    pub id: String,
    pub role: String,
    pub label: String,
    pub enabled: bool,
    pub focused: bool,
    pub rect: [f64; 4],
    pub press: bool,
    pub focus: bool,
    pub set: bool,
}

#[derive(Clone, Debug, PartialEq)]
pub(super) enum Command {
    Press(usize),
    Focus(usize),
    Set(usize, String),
    Done(String),
    Fail(String),
}

impl Command {
    pub fn parse(line: &str) -> Result<Self> {
        let line = line.strip_suffix('\n').unwrap_or(line);
        if line.len() > 4096 || line.chars().any(char::is_control) {
            bail!("invalid actor line")
        }
        let (verb, rest) = line.split_once(' ').context("missing argument")?;
        let id = |s: &str| -> Result<usize> {
            let n: usize = s.strip_prefix('#').context("missing #")?.parse()?;
            if !(1..=96).contains(&n) || s != format!("#{n}") {
                bail!("invalid id")
            }
            Ok(n)
        };
        let quoted = |s: &str| -> Result<String> {
            let text: String = serde_json::from_str(s)?;
            if !s.starts_with('"')
                || !s.ends_with('"')
                || text.len() > 2048
                || text.contains("{{")
                || text.chars().any(char::is_control)
            {
                bail!("invalid argument")
            }
            Ok(text)
        };
        Ok(match verb {
            "press" => Self::Press(id(rest)?),
            "focus" => Self::Focus(id(rest)?),
            "set" => {
                let (n, text) = rest.split_once(' ').context("missing text")?;
                Self::Set(id(n)?, quoted(text)?)
            }
            "done" | "fail" => {
                let text = quoted(rest)?;
                if text.trim().is_empty() {
                    bail!("empty answer")
                }
                if verb == "done" {
                    Self::Done(text)
                } else {
                    Self::Fail(text)
                }
            }
            _ => bail!("unsupported actor command"),
        })
    }

    pub fn action(&self) -> String {
        match self {
            Self::Press(n) => format!("press #{n}"),
            Self::Focus(n) => format!("focus #{n}"),
            Self::Set(n, _) => format!("set #{n}"),
            Self::Done(_) => "done".into(),
            Self::Fail(_) => "fail".into(),
        }
    }

    pub fn target<'a>(&self, elements: &'a [Element]) -> Option<(usize, &'a Element)> {
        let n = match self {
            Self::Press(n) | Self::Focus(n) | Self::Set(n, _) => *n,
            _ => return None,
        };
        let e = elements.get(n.checked_sub(1)?)?;
        let permitted = match self {
            Self::Press(_) => e.press,
            Self::Focus(_) => e.focus,
            Self::Set(..) => e.set && matches!(e.role.as_str(), "AXTextField" | "AXTextArea"),
            _ => false,
        };
        (permitted && e.enabled && e.id == format!("#{n}") && !e.role.contains("Secure"))
            .then_some((n - 1, e))
    }
}

pub(super) fn unchanged(expected: &Element, current: Option<&Element>, same_handle: bool) -> bool {
    same_handle && expected.enabled && current == Some(expected)
}

pub(super) fn consequential(label: &str) -> bool {
    let lower = label.to_lowercase();
    [
        "send",
        "delete",
        "remove",
        "erase",
        "trash",
        "pay",
        "purchase",
        "buy",
        "checkout",
        "order now",
        "submit",
        "publish",
        "share",
        "transfer",
        "password",
        "passcode",
        "sign in",
        "log in",
        "credential",
        "permission",
        "authorize",
        "allow",
        "grant",
        "install",
        "confirm",
        "unlock",
        "送信",
        "削除",
        "消去",
        "購入",
        "支払",
        "決済",
        "注文",
        "許可",
        "パスワード",
        "ログイン",
        "投稿",
        "公開",
        "共有",
        "承認",
        "ゴミ箱",
        "確定",
    ]
    .iter()
    .any(|word| lower.contains(word))
}

pub(super) fn candidates(ax: &[Element]) -> (Value, Vec<Command>) {
    let mut choices =
        json!({"ask_actor":"None suffices, need text, an answer or a different control"});
    let mut actions = vec![];
    for (i, e) in ax.iter().enumerate().take(96) {
        if !e.enabled || e.role.contains("Secure") {
            continue;
        }
        let cmd = if e.press {
            Command::Press(i + 1)
        } else if e.focus && !e.focused {
            Command::Focus(i + 1)
        } else {
            continue;
        };
        choices[format!("c{}", actions.len() + 1)] =
            json!(format!("{} ({} {})", cmd.action(), e.role, e.label));
        actions.push(cmd);
        if actions.len() == 15 {
            break;
        }
    }
    (choices, actions)
}

pub(super) fn probability(v: &Value) -> Option<f64> {
    v.as_f64().filter(|n| (0.0..=1.0).contains(n))
}

pub(super) fn confident(answer: &Value) -> bool {
    answer["choice"].as_str().is_some_and(|choice| {
        probability(&answer["confidence"]).is_some_and(|v| v >= 0.60)
            && probability(&answer["probabilities"][choice]).is_some_and(|v| v >= 0.75)
    })
}

pub(super) fn pick(answer: &Value, actions: &[Command]) -> Option<Command> {
    let choice = answer["choice"].as_str()?;
    let n: usize = choice.strip_prefix('c')?.parse().ok()?;
    if choice != format!("c{n}") || !confident(answer) {
        return None;
    }
    actions.get(n.checked_sub(1)?).cloned()
}

pub(super) fn safe(risk: &Value) -> bool {
    let p = &risk["probabilities"];
    if p.get("consequential").is_some() && p.get("2").is_some() {
        return false;
    }
    let consequential = if p.is_array() {
        &p[2]
    } else if p.get("consequential").is_some() {
        &p["consequential"]
    } else {
        &p["2"]
    };
    risk["score"]
        .as_f64()
        .is_some_and(|s| (0.0..1.15).contains(&s))
        && probability(consequential).is_some_and(|p| p < 0.25)
        && probability(&risk["confidence"]).is_some_and(|p| p >= 0.50)
}
