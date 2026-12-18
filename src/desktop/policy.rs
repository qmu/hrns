use crate::{
    config::Config,
    error::{Context, Result},
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Job {
    pub goal: String,
    pub target_app: String,
    #[serde(default)]
    pub mode: Mode,
    pub max_steps: Option<u64>,
}

#[derive(Clone, Copy, Default, Deserialize, Serialize, PartialEq)]
#[serde(rename_all = "kebab-case")]
pub(super) enum Mode {
    #[default]
    DryRun,
    Background,
    Guide,
    Drive,
}

impl Job {
    pub fn parse(input: &str, config: &Config) -> Result<Self> {
        if input.len() > 16384 {
            bail!("input too large")
        }
        let job: Self = serde_json::from_str(input)?;
        if job.mode == Mode::Drive && !config.desktop_allow_drive {
            bail!("drive_disabled")
        }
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

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub(super) struct Element {
    pub id: String,
    pub role: String,
    pub label: String,
    pub enabled: bool,
    pub focused: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub selected: Option<bool>,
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
    Circle(usize, String),
    Label(Point, String),
    Arrow(Point, Point),
    Say(String),
    Click(Point),
    Type(String),
    Key(String),
    Scroll(Point, i32, i32),
    Done(String),
    Fail(String),
}

pub(super) type Point = [i32; 2];

pub(super) fn contains([x, y, w, h]: [f64; 4], [px, py]: Point) -> bool {
    let (px, py) = (px as f64, py as f64);
    px >= x && px < x + w && py >= y && py < y + h
}

// Only bounded, in-app shortcuts. No shell, app switching, paste or global hotkeys.
pub(super) fn key_code(key: &str) -> Option<(u16, u64)> {
    Some(match key {
        "pagedown" => (121, 0),
        "pageup" => (116, 0),
        "cmd+f" => (3, 1 << 20),
        "cmd+z" => (6, 1 << 20),
        "cmd+[" => (33, 1 << 20),
        "cmd+]" => (30, 1 << 20),
        "cmd+r" => (15, 1 << 20),
        "cmd+t" => (17, 1 << 20),
        _ => return actor_key(key),
    })
}

pub(super) fn actor_key(key: &str) -> Option<(u16, u64)> {
    Some(match key {
        "cmd+s" => (1, 1 << 20),
        "cmd+a" => (0, 1 << 20),
        "tab" => (48, 0),
        "return" => (36, 0),
        "delete" => (51, 0),
        "left" => (123, 0),
        "right" => (124, 0),
        "down" => (125, 0),
        "up" => (126, 0),
        _ => return None,
    })
}

impl Element {
    pub fn center(&self) -> Point {
        let [x, y, w, h] = self.rect;
        [(x + w / 2.).floor() as i32, (y + h / 2.).floor() as i32]
    }
}

impl Command {
    // Only unmodified navigation keys may cross the locked PID boundary.
    pub fn locked_scroll(&self) -> Option<&str> {
        match self {
            Self::Key(k)
                if matches!(
                    k.as_str(),
                    "pageup" | "pagedown" | "left" | "right" | "up" | "down"
                ) =>
            {
                Some(k)
            }
            Self::Scroll(_, dx, dy) if dx.abs() > dy.abs() => {
                Some(if *dx < 0 { "right" } else { "left" })
            }
            Self::Scroll(_, _, dy) if *dy != 0 => Some(if *dy < 0 { "pagedown" } else { "pageup" }),
            _ => None,
        }
    }

    pub fn locked_menu(&self) -> bool {
        matches!(self, Self::Key(k) if k.starts_with("cmd+") && key_code(k).is_some())
    }

    pub fn point(&self, target: &Element) -> Point {
        match self {
            Self::Click(p) | Self::Scroll(p, ..) => *p,
            _ => target.center(),
        }
    }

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
        let pair = |s: &str| -> Result<Point> {
            let (x, y) = s.split_once(' ').context("missing pair")?;
            let p = [x.parse::<i32>()?, y.parse::<i32>()?];
            if s != format!("{} {}", p[0], p[1]) {
                bail!("invalid pair")
            }
            Ok(p)
        };
        let nonempty = |s: &str| -> Result<String> {
            let t = quoted(s)?;
            if t.trim().is_empty() {
                bail!("empty argument")
            }
            Ok(t)
        };
        Ok(match verb {
            "circle" => {
                let (n, text) = rest.split_once(' ').context("missing hint")?;
                Self::Circle(id(n)?, nonempty(text)?)
            }
            "label" | "arrow" | "scroll" => {
                let mut fields = rest.splitn(3, ' ');
                let x = fields.next().unwrap();
                let y = fields.next().context("missing y")?;
                let p = pair(&format!("{x} {y}"))?;
                let arg = fields.next().context("missing argument")?;
                match verb {
                    "label" => Self::Label(p, nonempty(arg)?),
                    "arrow" => Self::Arrow(p, pair(arg)?),
                    _ => {
                        let [dx, dy] = pair(arg)?;
                        if (dx == 0 && dy == 0)
                            || dx.unsigned_abs() > 2048
                            || dy.unsigned_abs() > 2048
                        {
                            bail!("invalid scroll")
                        }
                        Self::Scroll(p, dx, dy)
                    }
                }
            }
            "say" => Self::Say(nonempty(rest)?),
            "click" => Self::Click(pair(rest)?),
            "type" => Self::Type(nonempty(rest)?),
            "key" if actor_key(rest).is_some() => Self::Key(rest.into()),
            "key" => {
                let key = if rest.starts_with('"') {
                    quoted(rest)?
                } else {
                    rest.into()
                };
                if !matches!(key.as_str(), "cmd+f" | "cmd+z" | "escape") {
                    bail!("unsupported actor command")
                }
                Self::Key(key)
            }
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
            Self::Circle(n, _) => format!("circle #{n}"),
            Self::Label([x, y], _) => format!("label {x} {y}"),
            Self::Arrow([x, y], [a, b]) => format!("arrow {x} {y} {a} {b}"),
            Self::Say(_) => "say".into(),
            Self::Click([x, y]) => format!("click {x} {y}"),
            Self::Scroll([x, y], dx, dy) => format!("scroll {x} {y} {dx} {dy}"),
            Self::Type(_) => "type".into(),
            Self::Key(key) => format!("key {key}"),
            Self::Done(_) => "done".into(),
            Self::Fail(_) => "fail".into(),
        }
    }

    pub fn text(&self) -> Option<&str> {
        match self {
            Self::Circle(_, t)
            | Self::Label(_, t)
            | Self::Say(t)
            | Self::Set(_, t)
            | Self::Type(t)
            | Self::Done(t)
            | Self::Fail(t) => Some(t),
            _ => None,
        }
    }

    pub fn line(&self) -> String {
        match self.text() {
            Some(t) => format!("{} {}", self.action(), json!(t)),
            None => self.action(),
        }
    }

    pub fn permitted(&self, mode: Mode, window: [f64; 4]) -> bool {
        match self {
            Self::Press(_) | Self::Focus(_) | Self::Set(..) => {
                matches!(mode, Mode::DryRun | Mode::Background | Mode::Drive)
            }
            Self::Circle(..) | Self::Say(_) => mode == Mode::Guide,
            Self::Label(p, _) => mode == Mode::Guide && contains(window, *p),
            Self::Arrow(p, q) => {
                mode == Mode::Guide && p != q && contains(window, *p) && contains(window, *q)
            }
            Self::Click(p) | Self::Scroll(p, ..) => {
                matches!(mode, Mode::Background | Mode::Drive) && contains(window, *p)
            }
            Self::Type(_) => matches!(mode, Mode::Background | Mode::Drive),
            Self::Key(key) => match mode {
                Mode::Background => key_code(key).is_some() || key == "escape",
                Mode::Drive => key_code(key).is_some(),
                _ => false,
            },
            Self::Done(_) | Self::Fail(_) => true,
        }
    }

    pub fn approval(&self, target: &Element, jpeg: &[u8]) -> [u8; 32] {
        let binding = json!([self.line(), target.role, target.label, target.rect]);
        Sha256::new()
            .chain_update(binding.to_string())
            .chain_update(Sha256::digest(jpeg))
            .finalize()
            .into()
    }

    pub fn target<'a>(&self, elements: &'a [Element]) -> Option<(usize, &'a Element)> {
        let n = match self {
            Self::Press(n) | Self::Focus(n) | Self::Set(n, _) | Self::Circle(n, _) => *n,
            _ => return None,
        };
        let e = elements.get(n.checked_sub(1)?)?;
        let permitted = match self {
            Self::Circle(..) => true,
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
    let lower = super::spoken::normalized(label);
    [
        "send",
        "post message",
        "approve",
        "upload",
        "subscribe",
        "sign up",
        "place order",
        "withdraw",
        "discard",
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
        "送る",
        "登録",
        "アップロード",
        "破棄",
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

pub(super) fn candidates(ax: &[Element], mode: Mode) -> (Value, Vec<Command>) {
    let mut choices =
        json!({"ask_actor":"None suffices, need text, an answer or a different control"});
    let mut actions = vec![];
    for (i, e) in ax.iter().enumerate().take(96) {
        if !e.enabled || e.role.contains("Secure") {
            continue;
        }
        let cmd = if mode == Mode::Guide {
            Command::Circle(i + 1, e.label.clone())
        } else if e.press {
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

/// The model rated the step consequential or gave no usable rating, as opposed
/// to a harmless rating it is merely unsure of (`safe` also asks confidence).
pub(super) fn rated_consequential(risk: &Value) -> bool {
    let mut sure = risk.clone();
    sure["confidence"] = serde_json::json!(1.0);
    probability(&risk["confidence"]).is_none() || !safe(&sure)
}

#[derive(Debug, PartialEq)]
pub(super) enum Steer {
    Stop,
    Redirect,
    Pause,
    Ignore,
}

pub(super) fn route(answers: &Value, mode: Mode) -> Steer {
    match probability(&answers["for_agent"]["noul"]) {
        Some(n) if n >= 0.70 => match answers["intent"]["choice"].as_str() {
            Some("stop_now") => Steer::Stop,
            Some("redirect_goal") => Steer::Redirect,
            // A classification is never a human click on a bound, pending pill.
            _ => Steer::Ignore,
        },
        Some(n) if n >= 0.40 && mode == Mode::Drive => Steer::Pause,
        _ => Steer::Ignore,
    }
}
