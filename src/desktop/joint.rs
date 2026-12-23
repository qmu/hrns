//! Parse against the exact controls in the request. Only the runner resolves live handles.
use super::{policy::*, run::View, spoken};
use crate::error::{Context, Result};
use serde_json::{Value, json};
use std::collections::VecDeque;

#[derive(Clone)]
pub(super) struct Window {
    pub view: View,
    pub ids: Vec<u64>,
    pub data: Value,
    pub recent: u64,
    pub calculator: bool,
}

impl Window {
    pub fn bind(&self, n: usize, live: &Window) -> Option<usize> {
        let e = self.view.ax.get(n - 1)?;
        let mut matches = live.view.ax.iter().enumerate().filter(|(_, other)|
            other.role == e.role && other.label == e.label && other.enabled == e.enabled);
        if let Some(id) = self.ids.get(n - 1)
            && let Some((i, _)) = matches.clone().find(|(i, _)| live.ids.get(*i) == Some(id))
        {
            return Some(i + 1);
        }
        let (i, _) = matches.next()?;
        matches.next().is_none().then_some(i + 1)
    }

    fn button(&self, ch: char) -> Option<usize> {
        let mut buttons = self.view.ax.iter().enumerate().filter(|(i, _)| self.can(i + 1, "press")).filter(|(_, e)| {
            e.enabled && e.press && e.role == "AXButton" && (e.label == ch.to_string()
                || matches!((ch, e.label.as_str()), ('*', "×") | ('/', "÷"))
                || self.calculator && calculator_char(&e.label) == Some(ch))
        });
        let (i, _) = buttons.next()?;
        buttons.next().is_none().then_some(i + 1)
    }

    /// Every character that `type` can enter here.
    pub fn keypad(&self) -> String { ('!'..='~').filter(|c| self.button(*c).is_some()).collect() }

    // Ids and focus move whenever a control appears. They are not news.
    fn shows(&self) -> Vec<String> {
        let list = |field: &str| self.data[field].as_array().into_iter().flatten();
        list("static_text").filter_map(Value::as_str).map(str::to_owned)
            .chain(list("controls").map(|c| {
                let mut s = format!("{} {}", c["role"].as_str().unwrap_or("").trim_start_matches("AX"), c["label"]);
                for key in ["value", "selected"] {
                    if !c[key].is_null() { s += &format!(" {key}={}", c[key]); }
                }
                if c["enabled"] == false { s += " disabled"; }
                s
            })).collect()
    }

    pub fn changed(&self, next: &Window) -> bool { self.shows() != next.shows() }

    // Count repeats: a second "Flagged" is news even while the first one stays.
    pub fn news(&self, next: &Window) -> Vec<String> {
        let mut old = self.shows();
        next.shows().into_iter().filter(|v| {
            old.iter().position(|o| o == v).map(|i| old.swap_remove(i)).is_none()
        }).collect()
    }

    fn can(&self, n: usize, what: &str) -> bool {
        self.data["controls"][n - 1]["can"].as_array().is_some_and(|a| a.iter().any(|v| v == what))
    }

    /// The number shown after a label, on its own line or the next one.
    pub fn reading(&self, label: &str) -> Option<f64> {
        let label = label.trim().to_lowercase();
        let lines: Vec<_> = self.data["static_text"].as_array()?.iter()
            .filter_map(Value::as_str).map(str::to_lowercase).collect();
        let mut hits = lines.iter().enumerate().filter(|(_, l)| l.contains(&label));
        let (i, line) = hits.next()?;
        if label.is_empty() || hits.next().is_some() { return None; }
        number(line.split_once(&label)?.1).or_else(|| number(lines.get(i + 1)?))
    }

    pub fn delta(&self, next: &Window, action: &str, label: &str, slot: usize) -> String {
        let mut changes = self.news(next);
        if changes.is_empty() {
            changes.push(if self.view.pixels_changed(&next.view) {
                "the picture changed, but no text or control did"
            } else { "nothing visible changed" }.into());
        }
        let action = action.split(" #").next().unwrap_or_default();
        format!("{action} {label:?} in app {} -> {}", slot + 1, changes.join(" | ")).chars().take(300).collect()
    }
}

fn number(s: &str) -> Option<f64> {
    let s = s.trim_start_matches([' ', ':', '=', '：', '¥', '$']);
    let end = s.find(|c: char| !matches!(c, '0'..='9' | '.' | ',' | '-')).unwrap_or(s.len());
    s[..end].replace(',', "").parse().ok()
}

// A clock or a live reading must not void a review. What a control does
// depends on the words around it, so only runs of digits are ignored.
pub(super) fn words(lines: &[String]) -> Vec<String> {
    lines.iter().map(|line| {
        let mut out = String::new();
        for c in line.chars() {
            if !c.is_ascii_digit() { out.push(c) } else if !out.ends_with('0') { out.push('0') }
        }
        out
    }).collect()
}

fn calculator_char(label: &str) -> Option<char> {
    Some(match spoken::normalized(label).as_str() {
        "plus" | "add" | "加算" | "プラス" => '+',
        "minus" | "subtract" | "−" | "減算" | "マイナス" => '-',
        "times" | "multiply" | "multiply by" | "乗算" | "掛ける" => '*',
        "divide" | "divide by" | "除算" | "割る" => '/',
        "equal" | "equals" | "等号" | "イコール" | "計算実行" => '=',
        "decimal point" | "point" | "小数点" => '.',
        "percent" | "パーセント" => '%',
        "clear" | "all clear" | "ac" | "消去" | "全消去" => 'C',
        _ => return None,
    })
}

/// What was sent, in the planner's own words, and what it made visible.
pub(super) struct Entry { pub sent: Option<String>, pub result: String }

/// The planner's own earlier commands come back as its own turns. Given only a
/// list of them, a small model presses the same "Next" again.
pub(super) fn messages(system: &str, goal: &str, history: &VecDeque<Entry>, state: &Value) -> Value {
    let mut out = vec![json!({"role": "system", "content": system})];
    let mut seen = json!({"goal": goal});
    for entry in history {
        if let Some(sent) = &entry.sent {
            out.push(json!({"role": "user", "content": seen.to_string()}));
            out.push(json!({"role": "assistant", "content": sent}));
            seen = json!({"result": entry.result});
        }
    }
    // The state holds the last result too, under "already_done".
    out.push(json!({"role": "user", "content": state.to_string()}));
    json!(out)
}

pub(super) fn state(goal: &str, windows: &[Window], history: &VecDeque<Entry>, problem: Option<&str>) -> Result<Value> {
    let done: Vec<_> = history.iter().map(|e| &e.result).collect();
    let mut state = json!({"goal": goal, "already_done": done,
        "windows": windows.iter().map(|w| &w.data).collect::<Vec<_>>()});
    if let Some(reason) = problem { state["last_problem"] = json!(reason); }
    let mut order: Vec<_> = (0..windows.len()).collect();
    order.sort_by_key(|i| windows[*i].recent);
    for field in ["static_text", "controls"] {
        for &i in &order {
            if serde_json::to_vec(&state)?.len() <= 65536 { return Ok(state); }
            state["windows"][i][field] = json!([]);
            state["windows"][i]["trimmed"] = json!(true);
        }
    }
    if serde_json::to_vec(&state)?.len() > 65536 { bail!("state_too_large") }
    Ok(state)
}

#[derive(Clone)]
pub(super) struct Step {
    pub slot: usize,
    pub cmd: Command,
    pub copy: Option<(usize, usize)>,
    pub character: Option<char>,
    pub when: Option<When>,
}

/// Wait for a displayed number, then press without another plan.
#[derive(Clone)]
pub(super) struct When { pub slot: usize, pub label: String, pub above: bool, pub limit: f64 }

impl Step {
    /// The command as the planner writes it, with the ids it was shown.
    pub fn sent(&self) -> String {
        let app = self.slot + 1;
        match &self.cmd {
            Command::Press(n) => format!("press @{app}#{n}"),
            Command::Set(n, s) => format!("set @{app}#{n} {}", json!(s)),
            Command::Scroll(_, _, dy) => format!("scroll @{app} {}", if *dy > 0 { "up" } else { "down" }),
            cmd => cmd.action().replacen("key ", &format!("key @{app} "), 1),
        }
    }

    pub fn resolve(&self, shown: &Window, live: &Window) -> Option<Command> {
        Some(match &self.cmd {
            Command::Press(n) => {
                let current = shown.bind(*n, live)?;
                if self.character.is_some_and(|c| live.button(c) != Some(current)) { return None; }
                Command::Press(current)
            }
            Command::Set(n, s) => Command::Set(shown.bind(*n, live)?, s.clone()),
            Command::Read(n) => Command::Read(shown.bind(*n, live)?),
            cmd => cmd.clone(),
        })
    }
}

fn app(s: &str, windows: &[Window]) -> Result<usize> {
    let n: usize = s.strip_prefix('@').context("expected @app")?.parse()?;
    if n == 0 || n > windows.len() || s != format!("@{n}") { bail!("unknown app") }
    Ok(n - 1)
}

fn target(s: &str, windows: &[Window], state: &Value) -> Result<(usize, usize)> {
    let (a, id) = s.split_once('#').context("expected @app#id")?;
    let i = app(a, windows)?;
    let n: usize = id.parse()?;
    if n == 0 || id != n.to_string() || state["windows"][i]["controls"].get(n - 1).is_none() {
        bail!("control not shown")
    }
    Ok((i, n))
}

fn line(s: &str, windows: &[Window], state: &Value, current: usize, alone: bool) -> Result<Vec<Step>> {
    if s.len()>4096 || s.chars().any(char::is_control) { bail!("invalid line") }
    let (verb, args) = s.split_once(' ').unwrap_or((s, ""));
    let (addr, rest) = args.split_once(' ').unwrap_or((args, ""));
    let mut step = Step { slot: current, cmd: Command::Wait, copy: None, character: None, when: None };
    match verb {
        "wait" | "done" | "fail" => {
            if verb == "done" && !alone { bail!("done must be alone, after seeing the result") }
            step.cmd = Command::parse(s)?;
        }
        "press" | "copy" | "set" => {
            let (i, n) = target(addr, windows, state)?;
            let need = match verb { "copy" => "", "set" => "set", _ => "press" };
            if !need.is_empty() && !windows[i].can(n, need) { bail!("@{}#{n} cannot be used for {verb}", i + 1) }
            step.slot = i;
            if verb == "copy" {
                step.copy = Some(target(rest, windows, state)?);
                step.cmd = Command::Read(n);
            } else if verb == "press" && args == addr {
                step.cmd = Command::Press(n);
            } else if verb == "set" && rest.starts_with('"') {
                step.cmd = Command::parse(&format!("set #{n} {rest}"))?;
            } else { bail!("invalid control command") }
        }
        "when" => {
            let slot = app(addr, windows)?;
            let (label, rest) = rest.strip_prefix('"').and_then(|s| s.split_once("\" ")).context("expected a quoted label")?;
            let (test, press) = rest.split_once(" press ").context("expected press")?;
            let (above, limit) = match test.split_once(' ') {
                Some((">", v)) => (true, v),
                Some(("<", v)) => (false, v),
                _ => bail!("expected > or < and a number"),
            };
            let limit: f64 = limit.trim_end_matches('%').parse()?;
            if !limit.is_finite() { bail!("expected a number") }
            if windows[slot].reading(label).is_none() { bail!("no single number is shown after {label:?}") }
            step = line(&format!("press {press}"), windows, state, current, alone)?.remove(0);
            step.when = Some(When { slot, label: label.into(), above, limit });
        }
        "key" | "type" | "scroll" => {
            step.slot = app(addr, windows)?;
            let w = &windows[step.slot];
            match verb {
                "key" if !rest.starts_with('"') => step.cmd = Command::parse(&format!("key {rest}"))?,
                "scroll" => {
                    let dy = match rest { "up" => 1, "down" => -1, _ => bail!("expected up or down") };
                    let [x, y, width, height] = w.view.window;
                    step.cmd = Command::Scroll([(x+width/2.) as i32, (y+height/2.) as i32], 0, dy);
                }
                "type" => {
                    let Command::Type(text) = Command::parse(&format!("type {rest}"))? else { unreachable!() };
                    return text.chars().map(|c| {
                        let Some(n) = w.button(c) else {
                            let have = w.keypad();
                            bail!("no usable button for {c:?} in app {}; there are buttons for {have:?}", step.slot + 1)
                        };
                        if state["windows"][step.slot]["controls"].get(n - 1).is_none() { bail!("button not shown") }
                        Ok(Step { cmd: Command::Press(n), character: Some(c), ..step.clone() })
                    }).collect();
                }
                _ => bail!("invalid command"),
            }
        }
        _ => bail!("unknown command"),
    }
    Ok(vec![step])
}

pub(super) fn parse(text: &str, windows: &[Window], state: &Value, current: usize) -> (VecDeque<Step>, Option<String>) {
    let text = text.strip_suffix('\n').unwrap_or(text);
    let mut steps = VecDeque::new();
    let mut slot = current;
    for (i, s) in text.split('\n').enumerate() {
        if i == 12 { return (steps, Some("at most 12 lines".into())); }
        match line(s, windows, state, slot, !text.contains('\n')) {
            Ok(cmds) => {
                if let Some(last) = cmds.last() {
                    slot = last.copy.map_or(last.slot, |(i, _)| i);
                }
                steps.extend(cmds);
            }
            Err(e) => {
                // Do not leave half of a sum in a calculator.
                if s.starts_with("press ") || s.starts_with("type ") {
                    while steps.back().is_some_and(|s: &Step| windows[s.slot].calculator && matches!(s.cmd, Command::Press(_))) { steps.pop_back(); }
                }
                return (steps, Some(format!("line {}: {e}", i + 1)));
            }
        }
    }
    (steps, None)
}
