//! The chat route joins the safety judgment and its exact DSL command on one line.
use super::{decider, gate, policy::*, run::View, spoken};
use crate::{
    config::Config,
    error::{Context, Result},
};
use serde_json::{Value, json};

pub(super) const PREFIX: &str = include_str!("../../lua/desktop_plan.txt");
pub(super) const MAX_LINES: usize = 4;

pub(super) fn request(config: &Config, grammar: &str, state: &Value) -> Result<Value> {
    if serde_json::to_vec(state)?.len() > 64 * 1024 {
        bail!("decision_failed")
    }
    // The native stream transport authenticates a fixed warm-up prefix.
    // Direct chat needs only the current line protocol.
    let prefix = if config.broker_socket.is_some() || config.broker_stdio {
        PREFIX
    } else {
        ""
    };
    let cross = if state.get("active_app").is_some() {
        gate::CROSS_APP
    } else {
        ""
    };
    let prompt = format!(
        r#"{prefix}Use this binary line format in place of any earlier header and examples.
Plan only the user's goal. Return up to four newline-separated commands. Each line must start with a JSON array, one space, then the command. No prose.
["more" or "last" or "replan", goal_already_done, plan_stale, action_probability, action_confidence, risk_confidence, non_consequential, consequential] command
Numbers are probabilities from 0 to 1. The final two sum to 1. Assess each command independently. {} {}{cross} {}
Report stale on unexpected modals, errors or lost focus. Use "more" only for a predictable next step with unchanged controls, "last" if this effect would finish the goal, "replan" to inspect new content. Prefer AX IDs. Never repeat a landed action.
["more",0,0,1,1,1,1,0] set #1 "sample"
["last",0,0,1,1,1,1,0] press #2
{grammar}"#,
        gate::SAFE,
        gate::RISK,
        gate::JUDGE
    );
    Ok(json!({"messages":[{"role":"system","content":prompt},
        {"role":"user","content":state.to_string()}],"options":decider::options(config, 256, true)}))
}

#[derive(PartialEq, Clone, Copy, Debug)]
pub(super) enum Flow {
    More,
    Last,
    Replan,
}

pub(super) struct Line {
    pub flow: Flow,
    pub command: Command,
    pub scores: Value,
}

pub(super) fn parse(input: &str) -> Option<Line> {
    if input.len() > 4352 || input.chars().any(char::is_control) {
        return None;
    }
    let (header, command) = input.split_once("] ")?;
    let a = crate::controller::json::parse_bounded(format!("{header}]").as_bytes(), 256).ok()?;
    let [flow, done, stale, pick, confidence, risk, rev, cons] = a.as_array()?.as_slice() else {
        return None;
    };
    let flow = match flow.as_str()? {
        "more" => Flow::More,
        "last" => Flow::Last,
        "replan" => Flow::Replan,
        _ => return None,
    };
    for v in [done, stale, pick, confidence, risk] {
        probability(v)?;
    }
    if (probability(rev)? + probability(cons)? - 1.).abs() > 1e-6 {
        return None;
    }
    let command = Command::parse(command).ok()?;
    if flow == Flow::More && matches!(command, Command::Done(_) | Command::Fail(_)) {
        return None;
    }
    Some(Line {
        flow,
        command,
        scores: json!({
            "goal_done":{"noul":done},"plan_stale":{"noul":stale},
            "pick_action":{"probability":pick,"confidence":confidence},
            "risk_level":{"score":cons,"confidence":risk,"probabilities":[rev,cons]}
        }),
    })
}

// Consume complete lines only. The terminal response may repeat every byte of
// the stream. Reconcile it once, never replay an emitted line or a partial tail.
#[derive(Default)]
pub(super) struct Stream {
    text: String,
    offset: usize,
    count: usize,
}
impl Stream {
    // A streamed line is provisional until the entire model call succeeds.
    pub fn buffer(&mut self, delta: &str) -> Result<()> {
        if self.text.len() + delta.len() > 18 * 1024 {
            bail!("decision_failed")
        }
        self.text.push_str(delta);
        Ok(())
    }

    pub fn agrees(&self, final_text: &str) -> bool {
        final_text.starts_with(&self.text)
    }
    pub fn feed(
        &mut self,
        delta: &str,
        end: bool,
        mut emit: impl FnMut(Line) -> Result<bool>,
    ) -> Result<()> {
        let delta = if end {
            delta.strip_prefix(&self.text).context("decision_failed")?
        } else {
            delta
        };
        self.buffer(delta)?;
        while self.offset < self.text.len() {
            let rest = &self.text[self.offset..];
            let line = match rest.split_once('\n') {
                Some((line, _)) => {
                    self.offset += line.len() + 1;
                    line.strip_suffix('\r').unwrap_or(line)
                }
                None if end => {
                    self.offset = self.text.len();
                    rest
                }
                None => break,
            };
            self.count += 1;
            if self.count > MAX_LINES {
                bail!("decision_failed")
            }
            if line
                .split_once("] ")
                .is_some_and(|(_, cmd)| gate::blocked_submit(cmd))
            {
                bail!("confirmation_required")
            }
            if !emit(parse(line).context("decision_failed")?)? {
                break;
            }
        }
        if end && self.count == 0 {
            bail!("decision_failed")
        }
        Ok(())
    }
}

pub(super) fn visual(goal: &str, view: &View, complete: bool, has_text: bool) -> bool {
    let s = spoken::normalized(goal);
    !complete
        || (view.ax.is_empty() && !has_text)
        || (spoken::question(goal) && !has_text)
        || [
            "red", "blue", "green", "yellow", "purple", "orange", "black", "white",
        ]
        .iter()
        .any(|color| s.split_whitespace().any(|word| word == *color))
        || [
            "color",
            "colour",
            "icon",
            "image",
            "photo",
            "picture",
            "chart",
            "graph",
            "diagram",
            "screenshot",
            "looks like",
            "shape",
            "visual",
            "色",
            "赤い",
            "青い",
            "緑の",
            "黄色",
            "アイコン",
            "画像",
            "写真",
            "グラフ",
            "図",
            "見た目",
            "形",
        ]
        .iter()
        .any(|word| s.contains(word))
}

// Retained identities, bounded AX data and observed effects only. A JPEG
// difference by itself (e.g. a blinking caret) cannot prove a button press.
pub(super) fn effect(
    cmd: &Command,
    target: &Element,
    before: &View,
    after: &View,
    before_text: &[String],
    backend: &dyn super::run::Backend,
) -> Option<&'static str> {
    let same = before.surface.generation == after.surface.generation;
    match cmd {
        Command::Set(..) if same && backend.value_matches(cmd, target) => Some("value"),
        Command::Set(n, text) if !same && !after.surface.sheet && !after.surface.frontmost => {
            // A changed tree still invalidates the batch in stable(). Never
            // dispatch against this number or infer delivery from pixels.
            let current = backend.retained_set_number(*n)?;
            let mut field = target.clone();
            field.id = format!("#{current}");
            backend
                .value_matches(&Command::Set(current, text.clone()), &field)
                .then_some("value")
        }
        Command::Focus(_)
            if same
                && !target.focused
                && after.ax.iter().any(|e| e.id == target.id && e.focused) =>
        {
            Some("focus")
        }
        Command::Press(_) | Command::Click(_)
            if target.role == "AXButton"
                && backend.calculator()
                && same
                && before.window == after.window
                && before.surface.windows.is_some()
                && before.surface.windows == after.surface.windows
                && !before.surface.sheet
                && !after.surface.sheet
                && super::run::calculator_changed(before_text, backend.static_text()) =>
        {
            Some("calculator")
        }
        Command::Press(_) | Command::Click(_) if target.press => {
            // AXSheet also hosts alerts. A count alone cannot distinguish a
            // new document window from an error dialog that disables its parent.
            if after.surface.sheet || after.surface.windows.is_none() {
                None
            } else if before.surface.windows != after.surface.windows {
                (before.surface.windows == Some(1)
                    && after.surface.windows == Some(2)
                    && backend.other_standard_window())
                .then_some("window")
            } else if before.pixels_changed(after)
                && same
                && target.enabled
                && after
                    .ax
                    .iter()
                    .any(|e| e.id == target.id && e.role == target.role && !e.enabled)
            {
                Some("button")
            } else {
                None
            }
        }
        _ => None,
    }
}

pub(super) fn stable(before: &View, after: &View, cmd: &Command, target: &Element) -> bool {
    if before.window != after.window
        || before.surface != after.surface
        || after.surface.sheet
        || before.ax.len() != after.ax.len()
    {
        return false;
    }
    let focus = matches!(
        cmd,
        Command::Focus(_) | Command::Set(..) | Command::Click(_)
    ) && after.ax.iter().any(|e| e.id == target.id && e.focused);
    before.ax.iter().zip(&after.ax).all(|(old, new)| {
        let mut expected = old.clone();
        if focus {
            expected.focused = old.id == target.id;
        }
        expected == *new
    })
}
