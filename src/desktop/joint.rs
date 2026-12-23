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
        let mut buttons = self.view.ax.iter().enumerate().filter(|(_, e)| {
            e.enabled && e.press && e.role == "AXButton" && (e.label == ch.to_string()
                || matches!((ch, e.label.as_str()), ('*', "×") | ('/', "÷"))
                || self.calculator && calculator_char(&e.label) == Some(ch))
        });
        let (i, _) = buttons.next()?;
        buttons.next().is_none().then_some(i + 1)
    }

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

    pub fn delta(&self, next: &Window, action: &str, label: &str, slot: usize) -> String {
        let (old, new) = (self.shows(), next.shows());
        let mut changes: Vec<_> = new.into_iter().filter(|v| !old.contains(v)).collect();
        if changes.is_empty() { changes.push("nothing visible changed".into()); }
        let action = action.split(" #").next().unwrap_or_default();
        format!("{action} {label:?} in app {} -> {}", slot + 1, changes.join(" | ")).chars().take(300).collect()
    }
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

pub(super) fn state(goal: &str, windows: &[Window], history: &VecDeque<String>, problem: Option<&str>) -> Result<Value> {
    let mut state = json!({"goal": goal, "already_done": history,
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
}

impl Step {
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
    let mut step = Step { slot: current, cmd: Command::Wait, copy: None, character: None };
    match verb {
        "wait" | "done" | "fail" => {
            if verb == "done" && !alone { bail!("done must be alone, after seeing the result") }
            step.cmd = Command::parse(s)?;
        }
        "press" | "copy" | "set" => {
            let (i, n) = target(addr, windows, state)?;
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
                        let n = w.button(c).context("missing or ambiguous button")?;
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
            Err(e) => return (steps, Some(format!("line {}: {e}", i + 1))),
        }
    }
    (steps, None)
}
