//! The chat route joins the safety judgment and its exact DSL command on one line.
use super::{decider, gate, policy::*, run::View, spoken};
use crate::{
    config::Config,
    error::{Context, Result},
};
use serde_json::{Value, json};

pub(super) const PREFIX: &str = include_str!("../../lua/desktop_plan.txt");
pub(super) const SCREEN_COORDINATES: &str = "Use integer global screen coordinates inside window [left,top,width,height] (y down). With canvas metadata, rect is in screen coordinates. Convert image pixels to screen points by screen_origin + (pixel - image_origin) * screen_points_per_pixel.";
pub(super) const MAX_LINES: usize = 8;

pub(super) fn request(config: &Config, grammar: &str, state: &Value) -> Result<Value> {
    if serde_json::to_vec(state)?.len() > 64 * 1024 {
        bail!("decision_failed")
    }
    let cross = if state.get("active_app").is_some() {
        gate::CROSS_APP
    } else {
        ""
    };
    let image = state.get("window_image").is_some();
    let coordinates = if state["window_image"]["shows"] == "canvas" {
        "The attached image shows only the canvas. Every coordinate you return runs from 0 to 1000 across its full width and from 0 to 1000 down its full height, whatever its shape. Use other controls by id."
    } else if image {
        "Every rect, the window and every coordinate you return are pixels of the attached 1024x576 image. A rect is [left,top,width,height]; aim at its center."
    } else {
        SCREEN_COORDINATES
    };
    let prompt = format!(
        r#"{PREFIX}Numbers are probabilities from 0 to 1. The final two sum to 1. Assess each command independently. {} {}{cross} {}
Keep repeated safe local actions together, such as keypad presses, form edits and checkbox toggles. End the batch at any commit, save, submit, app switch, read, wait or point where new content must be inspected.
{coordinates}
Do not solve the whole goal now. In a game or puzzle, do not simulate or compare moves: return one plausible move with "replan". To adjust something you drew, choose reasonable coordinates once and return that single drag; small errors can be corrected later. If you are not sure how the app will respond, return only the first useful step with "replan"; you will see the result. Think briefly and return only the required format.
Report stale on unexpected modals, errors or lost focus. Use "more" only for a predictable next step with unchanged controls, "last" if this effect would finish the goal, "replan" to inspect new content. Prefer AX IDs. Never repeat a landed action.
["more",0,0,1,1,1,1,0] set #1 "sample"
["last",0,0,1,1,1,1,0] press #2
{grammar}"#,
        gate::SAFE,
        gate::RISK,
        gate::JUDGE
    );
    Ok(json!({"messages":[{"role":"system","content":prompt},
        {"role":"user","content":state.to_string()}],"options":decider::options(config, decider::REPLY_TOKENS, true)}))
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
    let input = input.strip_suffix('\r').unwrap_or(input);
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

const CANVAS: &str = include_str!("../../lua/desktop_canvas_plan.txt");

/// A canvas has its own short prompt. The goal keeps every request so far, and
/// earlier commands come back as the planner's own turns.
pub(super) fn canvas_request(config: &Config, goal: &str, sent: &[String], input: &Value) -> Value {
    let result = "the canvas changed";
    let mut messages = vec![json!({"role": "system", "content": CANVAS})];
    let mut seen = json!({"goal": goal});
    for command in sent {
        messages.push(json!({"role": "user", "content": seen.to_string()}));
        messages.push(json!({"role": "assistant", "content": command}));
        seen = json!({"result": result});
    }
    let mut state = json!({"goal": goal, "ax": input["ax"], "sheet": input["sheet"],
        "already_done": sent.iter().map(|_| format!("input on the canvas -> {result}")).collect::<Vec<_>>()});
    if !input["rejected_command"].is_null() { state["rejected_command"] = input["rejected_command"].clone(); }
    messages.push(json!({"role": "user", "content": state.to_string()}));
    json!({"messages": messages, "options": decider::options(config, decider::REPLY_TOKENS, true)})
}

/// One command with no ratings. "risky" stops it. Without the word it is
/// unsure, never safe, so the usual review still applies.
fn bare(input: &str) -> Option<Line> {
    let mut rest = input.trim_end();
    let (mut last, mut risky) = (false, false);
    loop {
        if let Some(s) = rest.strip_prefix("last ") { last = true; rest = s; }
        else if let Some(s) = rest.strip_prefix("risky ") { risky = true; rest = s; }
        else { break; }
    }
    let command = Command::parse(rest).ok()?;
    if !matches!(command, Command::Drag(..) | Command::Click(_) | Command::Key(_) | Command::Press(_)
        | Command::Done(_) | Command::Fail(_)) { return None; }
    let risk = if risky { 1. } else { 0.3 };
    Some(Line {
        flow: if last { Flow::Last } else { Flow::Replan },
        command,
        scores: json!({"goal_done":{"noul":0},"plan_stale":{"noul":0},
            "pick_action":{"probability":1,"confidence":1},
            "risk_level":{"score":risk,"confidence":1,"probabilities":[1. - risk,risk]}}),
    })
}

fn checked_line(line: &str, canvas: bool) -> Result<Line> {
    if canvas && !line.starts_with('[') {
        let command = line.trim_start_matches("last ").trim_start_matches("risky ").trim_start_matches("last ");
        if gate::blocked_submit(command) { bail!("confirmation_required") }
        return bare(line).context("decision_failed");
    }
    if line.split_once("] ").is_some_and(|(_, cmd)| gate::blocked_submit(cmd)) {
        bail!("confirmation_required")
    }
    parse(line).context("decision_failed")
}

// Consume complete lines only. The terminal response may repeat every byte of
// the stream. Reconcile it once, never replay an emitted line or a partial tail.
#[derive(Default)]
pub(super) struct Stream {
    text: String,
    offset: usize,
    count: usize,
    /// The canvas prompt answers with bare commands.
    pub canvas: bool,
}
impl Stream {
    // A streamed line is provisional until the entire model call succeeds.
    pub fn buffer(&mut self, delta: &str) -> Result<()> {
        if self.text.len() + delta.len() > MAX_LINES * 4354 {
            bail!("decision_failed")
        }
        self.text.push_str(delta);
        Ok(())
    }

    pub fn agrees(&self, final_text: &str) -> bool {
        final_text.starts_with(&self.text)
    }
    pub fn check_first(&self, text: &str) -> Result<()> {
        if text.len() > MAX_LINES * 4354 || text.lines().count() > MAX_LINES {
            bail!("decision_failed")
        }
        let line = text.split_once('\n')
            .map_or(text, |(line, _)| line.strip_suffix('\r').unwrap_or(line));
        checked_line(line, self.canvas)?;
        Ok(())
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
            if !emit(checked_line(line, self.canvas)?)? {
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
        Command::Rename(_, name)
            if !after.surface.sheet
                && !after.surface.dialog
                && before.surface.windows == after.surface.windows
                && backend.rename_observed(name, after) =>
        {
            Some("rename")
        }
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

// Local planner observations only. No editable values enter a model request
// or the journal. An unreadable non-target field cannot prove stability.
#[derive(Clone, Default, PartialEq)]
pub(super) struct ControlState {
    pub group: Option<usize>,
    pub value: Option<[u8; 32]>,
}

pub(super) fn stable(before: &View, after: &View, cmd: &Command, target: &Element) -> bool {
    if before.window != after.window
        || before.surface.generation != after.surface.generation
        || before.surface.frontmost != after.surface.frontmost
        || before.surface.windows != after.surface.windows
        || before.surface.scroll != after.surface.scroll
        || before.surface.sheet
        || after.surface.sheet
        || before.surface.dialog
        || after.surface.dialog
        || before.batch_controls.len() != after.batch_controls.len()
        || before.ax.len() != after.ax.len()
    {
        return false;
    }
    let press = matches!(cmd, Command::Press(_) | Command::Click(_));
    let Some(index) = after.ax.iter().position(|e| e.id == target.id) else {
        return false;
    };
    let current = &after.ax[index];
    let group = before.batch_controls.get(index).and_then(|state| state.group);
    let focus = (press || matches!(cmd, Command::Focus(_) | Command::Set(..)))
        && current.focused
        && !target.focused;
    let exclusive = press
        && matches!(target.role.as_str(), "AXRadioButton" | "AXTab")
        && target.selected != Some(true)
        && current.selected == Some(true);
    let mut deselected = false;
    before.ax.iter().zip(&after.ax).enumerate().all(|(i, (old, new))| {
        let old_state = before.batch_controls.get(i);
        let new_state = after.batch_controls.get(i);
        if let (Some(old_state), Some(new_state)) = (old_state, new_state)
            && (old_state.group != new_state.group
                || (old.id != target.id && old.set
                    && (old_state.value.is_none() || old_state.value != new_state.value)))
        {
            return false;
        }
        let mut expected = old.clone();
        if focus {
            expected.focused = old.id == target.id;
        }
        if old.id == target.id {
            expected.selected = new.selected;
            expected.enabled = new.enabled;
        } else if exclusive
            && !deselected
            && group.is_some()
            && old_state.and_then(|state| state.group) == group
            && old.role == target.role
            && old.selected == Some(true)
            && new.selected == Some(false)
        {
            expected.selected = new.selected;
            deselected = true;
        }
        expected == *new
    })
}

pub(super) fn selection_effect(
    cmd: &Command,
    target: &Element,
    before: &View,
    after: &View,
) -> Option<&'static str> {
    (matches!(cmd, Command::Press(_) | Command::Click(_))
        && matches!(target.role.as_str(), "AXCheckBox" | "AXRadioButton" | "AXTab")
        && after.ax.iter().any(|e| {
            e.id == target.id && matches!((target.selected, e.selected),
                (Some(false), Some(true)) | (Some(true), Some(false)))
        })
        && stable(before, after, cmd, target))
    .then_some("selection")
}

#[derive(Clone, Copy)]
pub(super) struct ImageSpace {
    window: [f64; 4],
    content: [f64; 4],
    // Screen points per unit, across and down.
    scale: [f64; 2],
    pub canvas: bool,
}

impl ImageSpace {
    pub fn new(window: [f64; 4]) -> Option<Self> {
        // capture.m fits the pinned window into a centered 1024x576 raster.
        let [_, _, w, h] = window;
        if w <= 0. || h <= 0. || !window.iter().all(|v| v.is_finite()) {
            return None;
        }
        let scale = (w / 1024.).max(h / 576.);
        let (width, height) = ((w / scale).min(1024.), (h / scale).min(576.));
        let content = [(1024. - width) / 2., (576. - height) / 2., width, height];
        Some(Self { window, content, scale: [scale; 2], canvas: false })
    }

    /// The image is the canvas alone. Models place points well on a 0-1000
    /// grid, and badly in the pixels of a padded picture of the whole window.
    pub fn canvas(rect: [f64; 4]) -> Option<Self> {
        let [_, _, w, h] = rect;
        (w > 0. && h > 0. && rect.iter().all(|v| v.is_finite())).then_some(Self {
            window: rect, content: [0., 0., 1000., 1000.], scale: [w / 1000., h / 1000.], canvas: true })
    }

    /// A point on the canvas in its own grid, for a reviewer who sees only that.
    pub fn grid(self, p: Point) -> Point {
        [0, 1].map(|i| ((f64::from(p[i]) - self.window[i]) / self.scale[i]).round() as i32)
    }

    fn rect(self, [x, y, w, h]: [f64; 4]) -> [f64; 4] {
        [
            (x - self.window[0]) / self.scale[0] + self.content[0],
            (y - self.window[1]) / self.scale[1] + self.content[1],
            w / self.scale[0],
            h / self.scale[1],
        ]
    }

    pub fn observation(self, input: &mut Value) {
        input["window_image"] = if self.canvas { json!({"shows":"canvas"}) } else { json!({"image_size":[1024,576]}) };
        input["window"] = json!(self.content.map(|v| v.round() as i64));
        let convert_rect = |entry: &mut Value| {
            if let Some(rect) = entry.get("rect").and_then(|v| serde_json::from_value(v.clone()).ok()) {
                // Whole pixels: fractions only add input tokens.
                entry["rect"] = json!(self.rect(rect).map(|v| v.round() as i64));
            }
        };
        if let Some(ax) = input["ax"].as_array_mut() {
            for control in ax {
                if self.canvas {
                    // Not in the picture, so a position would only mislead.
                    control.as_object_mut().map(|c| c.remove("rect"));
                } else {
                    convert_rect(control);
                }
            }
        }
        if let Some(canvas) = input.get_mut("canvas").filter(|v| v.is_object()) {
            *canvas = json!({"id":canvas["id"], "rect":canvas["rect"]});
            convert_rect(canvas);
        }
        // Historical actions may belong to a different app or frame.
        if let Some(recent) = input["recent"].as_array_mut() {
            for entry in recent {
                if let Some((kind, _)) = entry["action"].as_str().and_then(|a| a.split_once(' '))
                    && matches!(kind, "click" | "drag" | "scroll" | "label" | "arrow")
                {
                    entry["action"] = json!(kind);
                }
            }
        }
    }

    pub fn command(self, cmd: &mut Command) -> Result<()> {
        let point = |p: &mut Point| -> Result<()> {
            // 1000 is the last point inside the canvas, not the first outside it.
            let inside = if self.canvas { p.iter().all(|v| (0..=1000).contains(v)) } else { contains(self.content, *p) };
            if !inside {
                bail!("invalid_target")
            }
            for (axis, coordinate) in p.iter_mut().enumerate() {
                *coordinate = (self.window[axis]
                    + (f64::from(*coordinate) - self.content[axis]) * self.scale[axis]).round() as i32;
                if self.canvas {
                    let end = self.window[axis] + self.window[axis + 2];
                    *coordinate = (*coordinate).min(end.ceil() as i32 - 1);
                }
            }
            if !contains(self.window, *p) {
                bail!("invalid_target")
            }
            Ok(())
        };
        match cmd {
            Command::Click(p) | Command::Scroll(p, ..) | Command::Label(p, _) => point(p)?,
            Command::Drag(p, q) | Command::Arrow(p, q) => {
                point(p)?;
                point(q)?;
            }
            _ => {}
        }
        Ok(())
    }
}

pub(super) fn image_mapping(window: [f64; 4]) -> Option<Value> {
    let mapping = ImageSpace::new(window)?;
    Some(json!({
        "image_size":[1024,576], "image_origin":&mapping.content[..2],
        "screen_origin":&window[..2], "screen_points_per_pixel":mapping.scale[0]
    }))
}
