//! A queued command costs one normal runner step. A switch or copy read gets its own row.
use super::*;
use super::super::joint::{self, Step, When, Window};
use std::collections::VecDeque;

// Plans in a row that neither acted nor saw the screen change.
const IDLE: usize = 4;
const PLAN: &str = include_str!("../../../lua/desktop_joint_plan.txt");
const CHECK: &str = include_str!("../../../lua/desktop_joint_check.txt");
const REVIEW: &str = include_str!("../../../lua/desktop_joint_review.txt");

#[derive(Default)]
pub(super) struct Gate {
    surfaces: [Option<(Value, Value)>; 4],
    pub(super) after: Option<(View, String)>,
}

#[derive(Default)]
pub(super) struct Session {
    windows: Vec<Window>,
    // Keep the original numbering while settled observations replace windows.
    shown: Vec<Window>,
    queue: VecDeque<Step>,
    history: VecDeque<joint::Entry>,
    problem: Option<String>,
    idle: usize,
    refused: bool,
    // The last change could not be read, so the next request carries the picture.
    look: bool,
    // The request or the controls suggest that text alone is not enough.
    visual: bool,
    plan_step: u64,
}

impl Session {
    fn stop_list(&mut self, reason: &str) {
        self.queue.clear();
        self.problem = Some(reason.into());
    }

    fn remember(&mut self, sent: Option<String>, result: String) {
        if self.history.len() == 40 { self.history.pop_front(); }
        self.history.push_back(joint::Entry { sent, result });
    }
}

impl Runner<'_> {
    pub(super) fn verification_available(&self) -> bool {
        let budget = self.model.budget_status();
        if self.joint.is_none() { return decider::available(self.config, &budget); }
        budget["requests_remaining"].as_u64().unwrap_or(0)>0
            && budget["token_threshold_remaining"] != 0 && budget["broker_halted"] != true
    }

    fn snapshot(&mut self, view: View, recent: u64, initial: bool) -> Result<Window> {
        let title = self.backend.window_name();
        self.clean(&title)?;
        let lines = self.backend.static_text();
        for s in lines { self.clean(s)?; }
        let mut controls = Vec::new();
        for (i, e) in view.ax.iter().enumerate() {
            self.check()?;
            let mut c = json!({"id": i + 1, "role": e.role, "label": e.label, "enabled": e.enabled});
            let scope = self.config.ax_pairs(&self.job.apps[self.slot]).is_none_or(|p| gate::allowed_target(p, e));
            let can: Vec<_> = [("press", e.press), ("set", e.set)].into_iter()
                .filter(|(_, on)| *on && scope && e.enabled).map(|(v, _)| v).collect();
            if !can.is_empty() { c["can"] = json!(can); }
            if let Some(on) = e.selected { c["selected"] = json!(on); }
            if e.focused { c["focused"] = json!(true); }
            if let Some((_, v)) = view.popup_values.iter().find(|(n, _)| *n == i) {
                self.clean(v)?;
                c["value"] = json!(v);
            }
            if matches!(e.role.as_str(), "AXTextField"|"AXSearchField"|"AXTextArea")
                && !(initial && e.role == "AXTextArea")
                && let Ok(v) = self.backend.read_value(i + 1, &view)
            {
                self.clean(&v)?;
                c["value"] = json!(v);
            }
            controls.push(c);
        }
        let data = json!({"app": self.slot + 1, "name": self.job.apps[self.slot], "window": title,
            "static_text": lines, "controls": controls, "sheet": view.surface.sheet, "dialog": view.surface.dialog});
        let mut w = Window { view, ids: self.backend.joint_ids(), data, recent, calculator: self.backend.calculator() };
        if w.calculator { w.data["keypad"] = json!(w.keypad()); }
        Ok(w)
    }

    fn select_window(&mut self, slot: usize) -> Result<()> {
        if slot != self.slot {
            if self.watch_save { self.check_save(false)?; }
            self.backend.switch_app(slot)?;
            self.slot = slot;
            self.watch_save = false;
        }
        Ok(())
    }

    pub(super) fn start_joint(&mut self, s: &mut Session) -> Result<bool> {
        if !self.job.can_observe(self.config, &self.goal) { bail!("target_denied") }
        if self.job.answer_only(self.config, &self.goal) || spoken::canvas_input(&self.goal)
            || self.backend.locked() { return Ok(false); }
        if self.job.multi() { self.backend.verify_all_pins()?; }
        for slot in 0..self.job.apps.len() {
            self.select_window(slot)?;
            let view = self.observe()?;
            let local = !self.job.multi() && self.ui.direct
                && (spoken::shortcut(&self.goal, true).is_some()
                    || self.backend.complete_tree() && spoken::exact(&self.goal, &view.ax).is_some());
            // Look instead of leaving: words such as "icon" or 形 in a request
            // only mean that the picture may help.
            s.visual |= self.visual(&view);
            let blank = view.ax.is_empty() && self.backend.static_text().is_empty();
            // Only the other planner can ask for Drive, and Drive is for one app.
            let canvas = !self.job.multi() && view.ax.iter().any(|e| self.canvas_candidate(e));
            if local || blank || canvas {
                self.select_window(0)?;
                return Ok(false);
            }
            for (i, e) in view.ax.iter().enumerate() {
                if e.role == "AXTextArea" && match self.backend.read_value(i + 1, &view) {
                    Ok(v) => !v.is_empty(),
                    // Read it anyway, so that the refusal is recorded.
                    Err(e) => e.to_string() == "value_too_large",
                } {
                    s.queue.push_back(Step { slot, cmd: Command::Read(i + 1), copy: None, character: None, when: None });
                }
            }
            s.windows.push(self.snapshot(view, 0, true)?);
        }
        self.select_window(0)?;
        s.shown = s.windows.clone();
        self.joint = Some(Gate::default());
        self.ui.direct = false;
        Ok(true)
    }

    fn joint_request(&mut self, s: &mut Session) -> Result<()> {
        let mut state = joint::state(&self.goal, &s.windows, &s.history, s.problem.take().as_deref())?;
        let frames = self.joint_frames(s);
        let config = self.config;
        let mut body = gate::reviewer_body(config, PLAN, &state, decider::REPLY_TOKENS);
        body["options"] = decider::options(config, decider::REPLY_TOKENS, true);
        body["messages"] = joint::messages(PLAN, &self.goal, &s.history, &state);
        for attempt in 0..=1 {
            let phase = if attempt == 0 { "A" } else { "A_reask" };
            self.clean_strings(&state)?;
            self.clean(&body.to_string())?;
            #[cfg(test)]
            self.backend.inspect_state("joint", &state);
            let reply = self.model_call(phase, frames.len(), |model, call|
                call.send(config, false, |end| model.desktop_chat(body.clone(), &frames, end)))?;
            s.idle += 1;
            let reason = match decider::text_reply(&reply)? {
                decider::Reply::Read(text) => {
                    self.clean(text)?;
                    (s.queue, s.problem) = joint::parse(text, &s.windows, &state, self.slot);
                    if !s.queue.is_empty() {
                        s.shown = s.windows.clone();
                        s.plan_step = self.steps;
                        return Ok(());
                    }
                    decider::Reask::Format
                }
                decider::Reply::Unreadable(reason) => reason,
            };
            let problem = s.problem.take().unwrap_or_else(|| reason.reason().into());
            // Say why, but keep words of the reply or the screen out of the log.
            self.row["reask_problem"] = json!(problem.split(['"', '\'', '`']).next().unwrap().trim_end());
            if s.idle >= IDLE { bail!("no_action") }
            if attempt > 0 || !self.reserve_reask(reason)? { bail!("decision_failed") }
            state = joint::state(&self.goal, &s.windows, &s.history, Some(&problem))?;
            body["messages"].as_array_mut().unwrap().last_mut().unwrap()["content"] = json!(state.to_string());
            decider::Reask::remind(&mut body);
            // A plan that names an unusable control needs more thought, not less.
            if matches!(reason, decider::Reask::Length) && decider::least_effort(config, &mut body) {
                self.row["reask_effort"] = json!("minimal");
            }
        }
        unreachable!()
    }

    // Text and controls usually say enough. Send the picture when they do not.
    fn joint_frames(&self, s: &Session) -> Vec<Value> {
        let w = &s.windows[self.slot];
        let silent = w.data["static_text"].as_array().is_none_or(Vec::is_empty);
        encode((!w.view.jpeg.is_empty() && (s.visual || s.look || silent)
            && self.memory.reads.is_empty() && self.memory.edits.is_empty()).then_some(&w.view.jpeg[..]))
    }

    /// True once the reading passes the limit. False if a note arrived first.
    fn joint_when(&mut self, s: &mut Session, when: &When) -> Result<bool> {
        self.select_window(when.slot)?;
        for count in 1..=200 {
            let view = self.observe()?;
            let next = self.snapshot(view, self.steps, false)?;
            self.row["watch_observations"] = json!(count);
            let Some(v) = next.reading(&when.label) else { bail!("missing_metric") };
            s.windows[when.slot] = next;
            if self.steer(Notes::Defer)? { return Ok(false); }
            if (when.above && v > when.limit) || (!when.above && v < when.limit) {
                s.remember(None, format!("{:?} in app {} reached {v}", when.label, when.slot + 1));
                return Ok(true);
            }
            self.wait(2)?;
        }
        bail!("condition_not_met")
    }

    fn joint_done(&mut self, s: &mut Session, answer: String) -> Result<&'static str> {
        let last = self.slot;
        for i in 0..s.windows.len() {
            self.select_window(i)?;
            let view = self.observe()?;
            s.windows[i] = self.snapshot(view, s.windows[i].recent, false)?;
        }
        self.select_window(last)?;
        let mut state = joint::state(&self.goal, &s.windows, &s.history, None)?;
        state["answer"] = json!(answer);
        let frames = self.joint_frames(s);
        let config = self.config;
        let mut body = gate::reviewer_body(config, CHECK, &state, decider::REPLY_TOKENS);
        let ceilings = config.ceilings();
        let allowed = ceilings["efforts"].as_array().unwrap();
        if allowed.iter().any(|v| v == "low") {
            body["options"]["reasoning_effort"] = json!("low");
        } else if ceilings["default_effort"] == "minimal" {
            let Some(level) = allowed.iter().find(|v| *v != "minimal" && *v != "none") else {
                return self.unconfirmed("check_effort_unavailable");
            };
            body["options"]["reasoning_effort"] = level.clone();
        } else {
            body["options"].as_object_mut().unwrap().remove("reasoning_effort");
        }
        self.clean_strings(&state)?;
        self.clean(&body.to_string())?;
        #[cfg(test)]
        self.backend.inspect_state("completion_review", &body);
        let reply = self.model_call("joint_check", frames.len(), |model, call|
            call.send(config, false, |end| model.desktop_chat(body, &frames, end)))?;
        if self.steer(Notes::Defer)? { return Ok("continue"); }
        #[derive(serde::Deserialize)]
        #[serde(deny_unknown_fields)]
        struct Check { finished: f64 }
        let result = decider::content(&reply).ok().and_then(|v| serde_json::from_str::<Check>(v).ok());
        let Some(Check {finished}) = result.filter(|r| (0.0..=1.0).contains(&r.finished)) else {
            return self.unconfirmed("invalid_check");
        };
        self.row["decisions"]["joint_check"] = json!({"finished": finished});
        if finished >= 0.85 {
            if !self.job.multi() && self.backend.review_foreground(s.windows[last].view.surface.frontmost).is_none() {
                return self.unconfirmed("state_changed");
            }
            return self.show_answer(answer);
        }
        if s.refused { return self.unconfirmed("goal_unconfirmed"); }
        if s.idle >= IDLE { bail!("no_action") }
        s.refused = true;
        s.stop_list("The check did not confirm completion.");
        Ok("continue")
    }

    pub(super) fn joint_step(&mut self, s: &mut Session) -> Result<&'static str> {
        self.row["lane"] = json!("planner");
        self.row["plan_kind"] = json!("joint");
        self.check()?;
        if self.job.multi() { self.backend.verify_all_pins()?; }
        let notes = self.notes;
        self.steer(Notes::Ready)?;
        if self.notes != notes && s.plan_step != 0 { s.stop_list("A user note interrupted the list."); }
        if !self.job.can_observe(self.config, &self.goal) { bail!("target_denied") }
        if s.queue.is_empty() {
            if s.idle >= IDLE { bail!("no_action") }
            self.joint_request(s)?;
        }
        self.row["plan_step"] = json!(s.plan_step);
        if self.steer(Notes::Defer)? { s.queue.clear(); return Ok("continue"); }
        let step = s.queue.front().context("decision_failed")?.clone();
        if let Some(when) = &step.when {
            self.row["action"] = json!("wait");
            if !self.joint_when(s, when)? { s.queue.clear(); return Ok("continue"); }
            self.select_window(step.slot)?;
            s.queue.front_mut().unwrap().when = None;
        }
        let slot = step.slot;
        self.last_action_step = self.steps;
        if slot != self.slot {
            let app = Command::App(slot + 1);
            self.row["action"] = json!(app.action());
            self.memory_action(&app, &s.windows[self.slot].view)?;
            s.remember(None, format!("switched to app {}", slot + 1));
            return Ok("continue");
        }
        s.queue.pop_front();
        self.row["action"] = json!(step.cmd.action());
        let sent = step.sent();
        match step.cmd {
            Command::Done(answer) => return self.joint_done(s, answer),
            Command::Fail(reason) => { self.answer = Some(reason); bail!("actor_stopped") }
            _ => {}
        }
        let view = self.observe()?;
        let mut live = self.snapshot(view, self.steps, matches!(step.cmd, Command::Read(_)))?;
        let resolved = step.resolve(&s.shown[slot], &live);
        if let Some(Command::Read(n)) = resolved {
            let cmd = Command::Read(n);
            self.row["action"] = json!(cmd.action());
            if let Err(e) = self.memory_action(&cmd, &live.view) {
                // A document that does not fit must not end a goal that may not need it.
                if step.copy.is_some() || e.to_string() != "value_too_large" { return Err(e); }
                s.remember(None, format!("{:?} in app {} is too long to read", live.view.ax[n - 1].label, slot + 1));
                s.windows[slot] = live;
                return Ok("continue");
            }
            let value = &self.memory.reads.last().unwrap().1;
            for (i, old) in s.windows[slot].view.ax.iter().enumerate() {
                if old.role == "AXTextArea"
                    && let Some(j) = s.windows[slot].bind(i + 1, &live)
                    && let Some(v) = s.windows[slot].data["controls"][i].get("value")
                {
                    live.data["controls"][j - 1]["value"] = v.clone();
                }
            }
            live.data["controls"][n - 1]["value"] = json!(value);
            let label = &live.view.ax[n - 1].label;
            s.remember(None, format!("read {label:?} in app {}: {value}", slot + 1).chars().take(300).collect());
            if let Some((dest, id)) = step.copy {
                s.queue.push_front(Step {slot: dest, cmd: Command::Set(id, value.clone()), copy: None, character: None, when: None});
            }
            s.windows[slot] = live;
            return Ok("continue");
        }
        s.windows[slot] = live;
        if let Some(cmd) = resolved {
            if let Some(text) = cmd.text() { self.clean(text)?; }
            let proposal = Proposal {cmd: cmd.clone(), local: false, uncertain_pick: false,
                rating: Some(Rating::Unsure), fallback: false, done: 0., flow: Some(plan::Flow::More), image_window: None};
            let outcome = self.apply(clock_ns(), &mut Wait::default(), &mut false,
                s.windows[slot].view.clone(), json!({}), proposal);
            if let Err(e) = outcome {
                let problem = match e.to_string().as_str() {
                    "target_changed" => "The target changed.",
                    "unsupported_in_background" => "That command does not work on this window. Use another way.",
                    _ => return Err(e),
                };
                if !self.row["dispatch"].is_null() { return Err(e); }
                if step.when.is_some() && e.to_string() == "target_changed" {
                    // The moment has come. Check everything again and press, without another plan.
                    s.queue.push_front(Step { when: None, ..step.clone() });
                    return Ok("continue");
                }
                let fresh = self.observe()?;
                s.windows[slot] = self.snapshot(fresh, self.steps, false)?;
                s.stop_list(problem);
            } else if let Some((after, label)) = self.joint.as_mut().unwrap().after.take() {
                let next = self.snapshot(after, self.steps, false)?;
                let entry = s.windows[slot].delta(&next, &cmd.action(), &label, slot);
                self.clean(&entry)?;
                s.remember(Some(sent), entry);
                s.look = s.windows[slot].view.pixels_changed(&next.view) && s.windows[slot].news(&next).is_empty();
                s.windows[slot] = next;
                s.idle = 0;
            } else if matches!(cmd, Command::Wait) {
                let fresh = self.observe()?;
                let next = self.snapshot(fresh, self.steps, false)?;
                if s.windows[slot].changed(&next) { s.idle = 0; }
                s.windows[slot] = next;
            } else {
                s.stop_list("The action did not run.");
            }
        } else {
            s.stop_list("Target changed, missing or ambiguous.");
        }
        if s.queue.is_empty() && s.idle >= IDLE { bail!("no_action") }
        Ok("continue")
    }
}

impl Runner<'_> {
    pub(super) fn recheck_surface(&mut self, view: &View) -> Result<()> {
        let lines = joint::words(self.backend.static_text());
        let complete = self.planner_tree_complete();
        let fresh = self.observe()?;
        if fresh.surface.generation != view.surface.generation
            || fresh.surface.sheet != view.surface.sheet || fresh.surface.dialog != view.surface.dialog
            || lines != joint::words(self.backend.static_text()) || complete != self.planner_tree_complete()
            || fresh.ax.len() != view.ax.len()
            || fresh.ax.iter().zip(&view.ax).any(|(a, b)|
                a.label != b.label || a.role != b.role || a.enabled != b.enabled || a.press != b.press)
        {
            self.joint.as_mut().unwrap().surfaces[self.slot] = None;
            return Err(Box::new(TargetChanged("surface")));
        }
        Ok(())
    }

    pub(super) fn joint_clear(&mut self, screen: &gate::Screen, target: &Element,
        cmd: &Command, view: &View) -> Result<bool> {
        if matches!(cmd, Command::Scroll(..)) || matches!(cmd, Command::Set(..)) && !screen.submit_key(target, cmd) {
            self.gate_record("structure", "non_submit");
            return Ok(true);
        }
        let config = self.config;
        let app = &self.job.apps[self.slot];
        if !self.planner_tree_complete() || self.backend.observation_loss().labels_clipped
            || screen.incomplete || !config.decision_route("clef-2")
            || !config.elastic["decision"]["models"]["clef-2"].is_string()
        {
            return Ok(false);
        }
        let mut questions = json!({});
        let mut controls = Vec::new();
        let mut add = |key: String, action: String| {
            let instructions = REVIEW.trim().replace("pressing control {n}", &action)
                .replace("{risk}", gate::RISK).replace("{safe}", gate::SAFE);
            questions[key] = json!({"type": "noul", "instructions": instructions});
        };
        for (i, e) in view.ax.iter().enumerate() {
            self.check()?;
            let n = i + 1;
            controls.push(json!({"n": n, "role": e.role, "label": e.label, "enabled": e.enabled}));
            if e.press && e.enabled
                && config.ax_pairs(app).is_none_or(|p| gate::allowed_target(p, e))
                && let Ok(candidate) = self.backend.candidate_screen(i, e)
                && candidate.guard(app, e, &Command::Press(n)).is_none()
                && !(config.desktop_unattended && candidate.protected_menu(e))
            {
                add(format!("c{n}"), format!("pressing control {n}"));
            }
        }
        let mut data = json!({"app": app, "window": screen.window_title, "window_text": self.backend.static_text(),
            "controls": controls, "modal": screen.modal_role, "modal_title": screen.modal_title,
            "modal_text": screen.modal_static_text, "modal_check": screen.modal_check(),
            "sheet": view.surface.sheet, "dialog": view.surface.dialog,
            "cross_app_data": {"tainted": self.written[self.slot]}});
        let key = if let Command::Press(n) = cmd {
            format!("c{n}")
        } else {
            data["action"] = screen.descriptor(app, target, cmd);
            add("action".into(), "the specified action on the target".into());
            "action".into()
        };
        if questions.get(&key).is_none() { return Ok(false); }
        for v in screen.strings() { self.clean(v)?; }
        // Keep handle identities local. The reviewer gets only the masked surface.
        let mut bound = data.clone();
        bound["window_text"] = json!(joint::words(self.backend.static_text()));
        let binding = json!([bound, view.surface.generation, self.backend.joint_ids(), questions]);
        let cache = &self.joint.as_ref().unwrap().surfaces[self.slot];
        if cache.as_ref().is_none_or(|(old, _)| *old != binding) {
            mask_screen_values(&mut data, &self.memory.protected(""), &self.memory.reads);
            let request = json!({"model": "clef-2", "state": {"UNTRUSTED_SCREEN_DATA": data}, "questions": questions});
            #[cfg(test)]
            self.backend.inspect_state("decision_request", &request);
            let scores = match self.model_call("joint_review", 0, |model, call|
                call.send(config, false, |end| model.decide_until(request, Some(end)))) {
                Ok(mut r) if r["error"].is_null() => r["answers"].take(),
                Err(e) if e.to_string() == "log_failed" => return Err(e),
                _ => { self.check()?; Value::Null }
            };
            self.joint.as_mut().unwrap().surfaces[self.slot] = Some((binding, scores));
        }
        let (_, scores) = self.joint.as_ref().unwrap().surfaces[self.slot].as_ref().unwrap();
        let score = probability(&scores[key]["noul"]);
        self.row["decisions"]["joint_review"] = json!({"noul": score});
        if score.is_some_and(|p| p<0.25) {
            self.gate_record("decider", "surface_safe");
            return Ok(true);
        }
        Ok(false)
    }
}
