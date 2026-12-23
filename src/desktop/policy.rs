use crate::{
    config::Config,
    error::{Context, Result},
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    goal: String,
    #[serde(default, deserialize_with = "present")]
    target_app: Option<String>,
    #[serde(default, deserialize_with = "present")]
    target_apps: Option<Vec<String>>,
    #[serde(default)]
    mode: Mode,
    max_steps: Option<u64>,
}

// An explicit null is not an omitted target.
fn present<'de, T: Deserialize<'de>, D: serde::Deserializer<'de>>(
    d: D,
) -> std::result::Result<Option<T>, D::Error> {
    T::deserialize(d).map(Some)
}

pub(super) struct Job {
    pub goal: String,
    pub apps: Vec<String>,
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

pub(super) const SETTINGS: &str = "com.apple.systempreferences";

pub(super) fn settings_name(name: &str) -> bool {
    matches!(
        name,
        SETTINGS | "System Settings" | "System Preferences" | "システム設定" | "システム環境設定"
    )
}

impl Job {
    pub fn multi(&self) -> bool {
        self.apps.len() > 1
    }

    pub fn answer_only(&self, config: &Config, goal: &str) -> bool {
        (!self.multi() && config.ax_pairs(&self.apps[0]).is_some_and(<[_]>::is_empty))
            || matches!(&config.desktop_ax_targets, Some(crate::config::AxTargets::Flat(p)) if p.is_empty())
            || super::spoken::question(goal)
    }

    pub fn can_observe_app(&self, config: &Config, goal: &str, app: &str) -> bool {
        !denied(app)
            || (settings_name(app)
                && if self.multi()
                    || matches!(
                        &config.desktop_ax_targets,
                        Some(crate::config::AxTargets::PerApp(_))
                    )
                {
                    config.ax_pairs(app).is_some_and(<[_]>::is_empty)
                } else {
                    self.answer_only(config, goal)
                })
    }

    pub fn can_observe(&self, config: &Config, goal: &str) -> bool {
        self.apps
            .iter()
            .all(|app| self.can_observe_app(config, goal, app))
    }

    pub fn parse(input: &str, config: &Config) -> Result<Self> {
        if input.len() > 16384 {
            bail!("input too large")
        }
        let Request {
            goal,
            target_app,
            target_apps,
            mode,
            max_steps,
        } = serde_json::from_str(input)?;
        let apps = match (target_app, target_apps) {
            (Some(app), None) => vec![app],
            (None, Some(apps)) => apps,
            _ => bail!("invalid_request"),
        };
        let apps = config.narrow_desktop_apps(&apps)?;
        if apps.len() > 1 {
            if matches!(mode, Mode::Drive | Mode::Guide) {
                bail!("unsupported_mode_for_multi_app")
            }
            if matches!(&config.desktop_ax_targets, Some(crate::config::AxTargets::Flat(p)) if !p.is_empty())
            {
                bail!("invalid_request")
            }
        }
        let job = Self {
            goal,
            apps,
            mode,
            max_steps,
        };
        if job.mode == Mode::Drive && !config.desktop_allow_drive {
            bail!("drive_disabled")
        }
        if job.goal.trim().is_empty()
            || job.goal.len() > 4096
            || job.goal.contains("{{")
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

// A text field is an item only as a file name (see Owned::list_item).
pub(super) fn item_role(role: &str) -> bool {
    matches!(role, "AXRow" | "AXCell" | "AXIcon" | "AXStaticText" | "AXImage" | "AXTextField")
}

#[derive(Clone, Debug, PartialEq)]
pub(super) enum Command {
    App(usize),
    Read(usize),
    SetFrom(usize, u8),
    Press(usize),
    Focus(usize),
    Set(usize, String),
    Rename(usize, String),
    Circle(usize, String),
    Label(Point, String),
    Arrow(Point, Point),
    Say(String),
    Click(Point),
    Drag(Point, Point),
    Wait,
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

pub(super) fn bounded_label(label: &str) -> String {
    label.chars().filter(|c| !c.is_control()).take(48).collect()
}

impl Element {
    pub fn same_table_button(&self, current: &Self) -> bool {
        let mut moved = self.clone();
        moved.rect[..2].copy_from_slice(&current.rect[..2]);
        self.role == "AXButton"
            && self.press
            && self.enabled
            && !self.label.trim().is_empty()
            && current.rect.iter().all(|v| v.is_finite())
            && moved == *current
    }

    pub fn canvas(&self) -> bool {
        self.role == "AXCanvas" || (self.role == "AXImage" && self.focus && !self.press)
    }

    // A web canvas with mouse handlers can advertise AXPress. Focus here
    // means actual keyboard focus, not permission to set AXFocused.
    pub fn focused_image(&self) -> bool {
        self.role == "AXImage" && self.focused
    }

    pub fn center(&self) -> Point {
        let [x, y, w, h] = self.rect;
        [(x + w / 2.).floor() as i32, (y + h / 2.).floor() as i32]
    }
}

// Diagnostics only for rejected lines. Never return provider text.
pub fn line_shape(line: &str) -> &'static str {
    const VERBS: &[&str] = &[
        "wait", "circle", "label", "arrow", "drag", "scroll", "say", "click", "type", "key",
        "app", "read", "press", "focus", "set", "rename", "done", "fail",
    ];
    fn known_verb(s: &str) -> bool {
        s.split_whitespace()
            .next()
            .is_some_and(|v| VERBS.contains(&v))
    }

    fn embedded(s: &str) -> bool {
        // Only probe word boundaries after a prefix. Cap parser calls even
        // for a line full of verbs or a long quoted argument.
        let separator = |c: char| !c.is_alphanumeric() && c != '_';
        let mut probes = 0;
        for (i, sep) in s.match_indices(separator) {
            let tail = &s[i + sep.len()..];
            let verb = tail.split(separator).next().unwrap_or_default();
            if !VERBS.contains(&verb) {
                continue;
            }
            let ends = tail.match_indices(separator).map(|(j, _)| j);
            for end in std::iter::once(tail.len()).chain(ends) {
                if probes == 64 {
                    return false;
                }
                probes += 1;
                if Command::parse(&tail[..end]).is_ok() {
                    return true;
                }
            }
        }
        false
    }

    if line.strip_suffix('\n').unwrap_or(line).len() > 4096 {
        return "too_long";
    }
    let s = line.trim();
    if s.is_empty() {
        "empty"
    } else if s.len() >= 2 && s.starts_with('`') && s.ends_with('`') {
        "fenced"
    } else if s.lines().filter(|l| !l.trim().is_empty()).nth(1).is_some() {
        "multiline"
    } else if s != line && Command::parse(s).is_ok() {
        "surrounding_space"
    } else if s
        .strip_suffix(['.', '。'])
        .is_some_and(|t| Command::parse(t).is_ok())
    {
        "trailing_punctuation"
    } else if s.starts_with(['{', '[']) {
        "json"
    } else if known_verb(s) {
        "bad_argument"
    } else if s
        .strip_prefix('>')
        .or_else(|| s.split_once([':', '：']).map(|(_, t)| t))
        .is_some_and(known_verb)
    {
        "prefixed"
    } else if s
        .split_whitespace()
        .next()
        .is_some_and(|v| VERBS.iter().any(|verb| verb.eq_ignore_ascii_case(v)))
    {
        "wrong_case"
    } else if embedded(s.lines().next().unwrap_or_default()) {
        "embedded"
    } else {
        "unknown_verb"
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

    pub fn save(&self) -> bool {
        matches!(self, Self::Key(k) if k == "cmd+s")
    }

    pub fn locked_menu(&self) -> bool {
        matches!(self, Self::Key(k) if k.starts_with("cmd+") && key_code(k).is_some())
    }

    pub fn point(&self, target: &Element) -> Point {
        match self {
            Self::Click(p) | Self::Drag(p, _) | Self::Scroll(p, ..) => *p,
            _ => target.center(),
        }
    }

    pub fn parse(line: &str) -> Result<Self> {
        let line = line.strip_suffix('\n').unwrap_or(line);
        let line = line.strip_suffix('\r').unwrap_or(line);
        if line.len() > 4096 || line.chars().any(char::is_control) {
            bail!("invalid actor line")
        }
        if line == "wait" {
            return Ok(Self::Wait);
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
            "label" | "arrow" | "drag" | "scroll" => {
                let mut fields = rest.splitn(3, ' ');
                let x = fields.next().unwrap();
                let y = fields.next().context("missing y")?;
                let p = pair(&format!("{x} {y}"))?;
                let arg = fields.next().context("missing argument")?;
                match verb {
                    "label" => Self::Label(p, nonempty(arg)?),
                    "drag" => Self::Drag(p, pair(arg)?),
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
            "key" => {
                let key = if rest.starts_with('"') {
                    quoted(rest)?
                } else {
                    rest.into()
                };
                let key = key.to_ascii_lowercase();
                if key == "enter" {
                    return Ok(Self::Key("return".into()));
                }
                if actor_key(&key).is_none() && !matches!(key.as_str(), "cmd+f" | "cmd+z" | "escape") {
                    bail!("unsupported actor command")
                }
                Self::Key(key)
            }
            "app" => Self::App(
                rest.parse()
                    .ok()
                    .filter(|n: &usize| rest == n.to_string())
                    .context("invalid app index")?,
            ),
            "read" => Self::Read(id(rest)?),
            "press" => Self::Press(id(rest)?),
            "focus" => Self::Focus(id(rest)?),
            "rename" => {
                let (n, text) = rest.split_once(' ').context("missing name")?;
                Self::Rename(id(n)?, quoted(text)?)
            }
            "set" => {
                let (n, text) = rest.split_once(' ').context("missing text")?;
                if let [b'$', b'm', slot @ b'1'..=b'8'] = text.as_bytes() {
                    Self::SetFrom(id(n)?, slot - b'0')
                } else {
                    Self::Set(id(n)?, quoted(text)?)
                }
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
            Self::App(k) => format!("app {k}"),
            Self::Read(n) => format!("read #{n}"),
            Self::SetFrom(n, k) => format!("set #{n} $m{k}"),
            Self::Press(n) => format!("press #{n}"),
            Self::Focus(n) => format!("focus #{n}"),
            Self::Set(n, _) => format!("set #{n}"),
            Self::Rename(n, _) => format!("rename #{n}"),
            Self::Circle(n, _) => format!("circle #{n}"),
            Self::Label([x, y], _) => format!("label {x} {y}"),
            Self::Arrow([x, y], [a, b]) => format!("arrow {x} {y} {a} {b}"),
            Self::Say(_) => "say".into(),
            Self::Wait => "wait".into(),
            Self::Drag([x, y], [a, b]) => format!("drag {x} {y} {a} {b}"),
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
            | Self::Rename(_, t)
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
            Self::App(_) | Self::Read(_) | Self::SetFrom(..) => {
                matches!(mode, Mode::Background | Mode::DryRun)
            }
            Self::Press(_) | Self::Focus(_) | Self::Set(..) => {
                matches!(mode, Mode::DryRun | Mode::Background | Mode::Drive)
            }
            Self::Circle(..) | Self::Say(_) => mode == Mode::Guide,
            Self::Label(p, _) => mode == Mode::Guide && contains(window, *p),
            Self::Wait => mode == Mode::Background,
            Self::Drag(p, q) => {
                mode == Mode::Drive && p != q && contains(window, *p) && contains(window, *q)
            }
            Self::Arrow(p, q) => {
                mode == Mode::Guide && p != q && contains(window, *p) && contains(window, *q)
            }
            Self::Click(p) | Self::Scroll(p, ..) => {
                matches!(mode, Mode::Background | Mode::Drive) && contains(window, *p)
            }
            Self::Rename(..) => mode == Mode::Drive,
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
            Self::Press(n) | Self::Focus(n) | Self::Set(n, _) | Self::Circle(n, _)
            | Self::Rename(n, _) => *n,
            _ => return None,
        };
        let e = elements.get(n.checked_sub(1)?)?;
        let permitted = match self {
            Self::Circle(..) => true,
            Self::Rename(..) => item_role(&e.role),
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
        "postmessage",
        "reply",
        "approve",
        "final approval",
        "upload",
        "subscribe",
        "subscription",
        "sign up",
        "place order",
        "withdraw",
        "discard",
        "delete",
        "remove",
        "overwrite",
        "replace",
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
        "unlock",
        "送信",
        "返信",
        "提出",
        "送る",
        "登録",
        "アップロード",
        "破棄",
        "削除",
        "取り除",
        "上書き",
        "置き換",
        "置換",
        "消去",
        "購入",
        "購読",
        "サブスクリプション",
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
    ]
    .iter()
    .any(|word| lower.contains(word))
        || lower
            .split(|c: char| !c.is_alphanumeric())
            .any(|word| word == "post")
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

#[derive(Debug, PartialEq)]
pub(super) enum Steer {
    Stop,
    Redirect,
    Pause,
    Ignore,
}

impl Steer {
    pub fn label(&self) -> &'static str {
        match self {
            Self::Stop => "stop",
            Self::Redirect => "redirect",
            Self::Pause => "pause",
            Self::Ignore => "ignore",
        }
    }
}

pub(super) fn route(answers: &Value, mode: Mode, origin: crate::steer::NoteOrigin) -> Steer {
    if origin == crate::steer::NoteOrigin::Typed {
        return match answers["intent"]["choice"].as_str() {
            Some("stop_now") => Steer::Stop,
            Some("approve_pending" | "ignore") => Steer::Ignore,
            // Unknown or missing intent still goes through the redirect checks.
            _ => Steer::Redirect,
        };
    }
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
