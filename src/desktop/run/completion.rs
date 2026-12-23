//! Host observations for the current goal. Never serialize this log to the journal.
use super::*;
use std::collections::BTreeSet;

const PROMPT: &str = include_str!("../../../lua/desktop_completion.txt");
const MAX_BYTES: usize = 48 * 1024;
const MAX_ITEMS: usize = 128;

#[derive(Default, serde::Serialize)]
pub(super) struct Log {
    actions: Vec<Value>,
    observations: Vec<Value>,
    labels_clipped: bool,
    #[serde(skip)]
    pub(super) incomplete: Option<&'static str>,
}

impl Log {
    pub(super) fn observe(&mut self, loss: ObservationLoss) {
        self.incomplete = self.incomplete.or(loss.cause);
        self.labels_clipped |= loss.labels_clipped;
    }

    fn snapshot(
        &self,
        app: usize,
        lines: &[String],
        ax: &[Element],
        final_view: bool,
    ) -> Option<Value> {
        let previous = self
            .observations
            .iter()
            .rev()
            .find(|v| v["app_index"] == app && v.get("static_text").is_some());
        let text = json!(lines);
        if !final_view && previous.is_some_and(|v| v["static_text"] == text) {
            return None;
        }
        let mut item = json!({"app_index":app,"final":final_view,"static_text":text});
        if final_view || previous.is_none() {
            // Keep identity and visible state. Dispatch capabilities are not needed for review.
            item["controls"] = json!(ax);
            for control in item["controls"].as_array_mut().unwrap() {
                control
                    .as_object_mut()
                    .unwrap()
                    .retain(|k, _| !matches!(k.as_str(), "press" | "focus" | "set"));
            }
        }
        Some(item)
    }

    fn push(&mut self, mut item: Value, action: bool) {
        let count = self.actions.len() + self.observations.len();
        if count >= MAX_ITEMS {
            self.incomplete.get_or_insert("log");
            return;
        }
        item["id"] = json!(count + 1);
        if action {
            self.actions.push(item);
        } else {
            self.observations.push(item);
        }
        if self.size() > MAX_BYTES {
            if action {
                self.actions.pop();
            } else {
                self.observations.pop();
            }
            self.incomplete.get_or_insert("log");
        }
    }

    fn size(&self) -> usize {
        serde_json::to_vec(self).map_or(usize::MAX, |v| v.len())
    }

    fn verdict(&self, reply: &Value) -> &'static str {
        let Some(result) = gate::review_text(reply, 8192)
            .and_then(|s| crate::controller::json::parse_bounded(s.as_bytes(), 8192).ok())
        else {
            return "invalid";
        };
        let Some(requirements) = result["requirements"].as_array() else {
            return "invalid";
        };
        let valid =
            |v: &Value| matches!(v.as_str(), Some("supported" | "unknown" | "contradicted"));
        if !result.as_object().is_some_and(|o| o.len() == 3)
            || !matches!(result["coverage"].as_str(), Some("complete" | "unknown"))
            || !valid(&result["verdict"])
            || !(1..=16).contains(&requirements.len())
        {
            return "invalid";
        }
        let mut supported = result["coverage"] == "complete" && result["verdict"] == "supported";
        let mut action = false;
        let mut final_view = false;
        for requirement in requirements {
            let Some(refs) = requirement["refs"].as_array() else {
                return "invalid";
            };
            if !requirement.as_object().is_some_and(|o| o.len() == 3)
                || !requirement["requirement"]
                    .as_str()
                    .is_some_and(|s| !s.trim().is_empty())
                || !valid(&requirement["verdict"])
                || refs.is_empty()
            {
                return "invalid";
            }
            supported &= requirement["verdict"] == "supported";
            let mut seen = BTreeSet::new();
            for id in refs {
                if !id.is_u64() || !seen.insert(id.as_u64().unwrap()) {
                    return "invalid";
                }
                if self.actions.iter().any(|item| item["id"] == *id) {
                    action = true;
                } else if let Some(item) = self.observations.iter().find(|item| item["id"] == *id) {
                    final_view |= item["final"] == true;
                } else {
                    return "unknown_ref";
                }
            }
        }
        if supported && action && final_view {
            "supported"
        } else {
            "unsupported"
        }
    }
}

// Compare multisets so a repeated line disappearing is observable. Keep source order.
fn difference<'a, T: PartialEq>(items: &'a [T], other: &[T]) -> Vec<&'a T> {
    let mut remaining: Vec<_> = other.iter().collect();
    items
        .iter()
        .filter(|item| {
            if let Some(i) = remaining.iter().position(|v| v == item) {
                remaining.swap_remove(i);
                false
            } else {
                true
            }
        })
        .collect()
}

fn reviewable(reason: &str, used: bool) -> bool {
    !used
        && matches!(
            reason,
            "reground_visual" | "effect_unconfirmed" | "goal_unconfirmed" | "verify_not_answered"
        )
}

impl Runner<'_> {
    pub(super) fn clean_strings(&self, value: &Value) -> Result<()> {
        match value {
            Value::String(s) => self.clean(s),
            Value::Array(a) => a.iter().try_for_each(|v| self.clean_strings(v)),
            Value::Object(o) => o.values().try_for_each(|v| self.clean_strings(v)),
            _ => Ok(()),
        }
    }

    pub(super) fn record_evidence(&mut self, mut item: Value, action: bool) -> Result<()> {
        item["app_index"] = json!(self.slot + 1);
        item["step"] = json!(self.steps);
        self.clean_strings(&item)?;
        self.completion.push(item, action);
        Ok(())
    }

    pub(super) fn record_action(
        &mut self,
        cmd: &Command,
        before: &BeforeAction,
        after: &View,
    ) -> Result<()> {
        let text = bounded_text(self.backend.static_text())?;
        let prior_text = bounded_text(&before.text)?;
        if text.len() != self.backend.static_text().len() || prior_text.len() != before.text.len() {
            self.completion.incomplete.get_or_insert("text");
        }
        let ax = &before.view.ax;
        let mut item = json!({
            "action":before.action, "target":{"role":before.target.role,"label":before.target.label},
            "local_effect":before.local_effect,
            "changed":before.view != *after || before.text != self.backend.static_text(),
            "appeared":{"static_text":difference(text, prior_text), "controls":difference(&after.ax, ax)},
            "disappeared":{"static_text":difference(prior_text, text), "controls":difference(ax, &after.ax)}
        });
        if let Command::Set(_, value) | Command::Rename(_, value) | Command::Type(value) = cmd {
            item["value"] = json!(value);
        }
        if self.config.desktop_decider() == "chat"
            && matches!(cmd, Command::Set(..))
            && before.local_effect == Some("value")
        {
            let mut tabs = after.ax.iter().filter(|control| {
                control.role == "AXTab" && control.selected == Some(true)
            });
            if let Some(tab) = tabs.next()
                && tabs.next().is_none()
                && !tab.label.is_empty()
            {
                item["selected_tab"] = json!(tab.label);
            }
        }
        self.record_evidence(item, true)
    }

    pub(super) fn record_observation(&mut self, view: &View, final_view: bool) -> Result<()> {
        let lines = if final_view {
            bounded_text(self.backend.static_text())?
        } else {
            &self.observations[self.slot].lines
        };
        let Some(mut item) = self
            .completion
            .snapshot(self.slot + 1, lines, &view.ax, final_view)
        else {
            return Ok(());
        };
        item["target_app"] = json!(self.job.apps[self.slot]);
        self.record_evidence(item, false)
    }

    pub(super) fn completion_history(&mut self, state: &mut Value, after: &View) -> Result<()> {
        self.record_observation(after, true)?;
        // Call B masks these observations together with the current screen.
        let mut log = json!(self.completion);
        let mut readbacks = Vec::new();
        let protected = self.memory.protected("");
        for action in log["actions"].as_array_mut().unwrap() {
            let fields = action.as_object_mut().unwrap();
            let value = fields.remove("value");
            let tab = fields.remove("selected_tab");
            if self.config.desktop_decider() == "chat"
                && action["local_effect"] == "value"
                && action["action"].as_str().is_some_and(|cmd| cmd.starts_with("set "))
                && let Some(Value::String(value)) = value
                && let Some(index) = self.memory.edits.iter().position(|edit| *edit == value)
            {
                let mut labels = json!({"control_label":action["target"]["label"]});
                if let Some(tab) = tab {
                    labels["selected_tab"] = tab;
                }
                mask(&mut labels, &protected);
                labels["app_index"] = action["app_index"].clone();
                labels["step"] = action["step"].clone();
                let numeric = numeric_prefix(&value)
                    .filter(|(end, _)| *end == value.len())
                    .map(|(_, normalized)| normalized);
                let marker = protected.iter().find(|entry| {
                    entry.literal == value || (numeric.is_some() && entry.numeric == numeric)
                });
                labels["value"] = json!(marker.map_or_else(
                    || format!("[typed{}]", index + 1),
                    |entry| entry.marker.clone(),
                ));
                readbacks.push(labels);
            }
        }
        if !readbacks.is_empty() {
            state["prior_set_readbacks"] = json!(readbacks);
        }
        // B already has the current app in after_ax and after_static_text.
        // Keep other apps' full observations out of the request.
        state["recent"] = log["actions"].take();
        state["incomplete"] = json!(self.completion.incomplete.is_some());
        Ok(())
    }

    pub(super) fn fit_completion_history(&mut self, state: &mut Value) -> Result<()> {
        if serde_json::to_vec(state)?.len() > 62 * 1024 {
            state["ax"] = json!([state["target"]]);
            state["before_ax_truncated"] = json!(true);
            self.completion.incomplete.get_or_insert("request");
            state["incomplete"] = json!(true);
            // Keep the last dispatch and fresh after-tree in an oversized B request.
            while serde_json::to_vec(state)?.len() > 62 * 1024 {
                let recent = state["recent"].as_array_mut().unwrap();
                if !recent.is_empty() {
                    recent.remove(0);
                } else if let Some(readbacks) = state["prior_set_readbacks"].as_array_mut()
                    && !readbacks.is_empty()
                {
                    readbacks.remove(0);
                } else {
                    bail!("decision_failed")
                }
            }
        }
        Ok(())
    }

    fn review_state(&self, view: &View) -> Option<i32> {
        if view.surface.sheet
            || view.surface.windows.is_none()
            || (view.surface.windows != Some(1) && !self.backend.other_standard_window())
            || self.backend.locked()
            || self.ui.session.is_some_and(|session| {
                !matches!(
                    crate::steer::desktop_pending(self.root, session, self.notes),
                    Ok(false)
                )
            })
        {
            return None;
        }
        self.backend.review_foreground(view.surface.frontmost)
    }

    pub(super) fn completion_refusal(
        &mut self,
        reason: &'static str,
        actor_final: Option<&View>,
    ) -> Result<&'static str> {
        let Some(view) = actor_final else {
            return self.unconfirmed(reason);
        };
        if self.series() && !self.progress.landed {
            return self.unconfirmed("clause_no_input");
        }
        self.row["completion_check"] = json!(reason);
        let code = self.review_completion(view, reason)?;
        self.row["completion_review"] = json!(code);
        if code != "supported" {
            bail!("completion_unconfirmed")
        }
        Ok("answered")
    }

    fn review_completion(&mut self, view: &View, reason: &str) -> Result<&'static str> {
        let config = self.config;
        if !reviewable(reason, self.completion_review_used)
            || self.series()
            || self.watch_save
            || !gate::independent_reviewer(config)
        {
            return Ok("unavailable");
        }
        if self.completion.actions.is_empty() {
            self.completion.incomplete.get_or_insert("log");
        }
        if let Some(cause) = self.completion.incomplete {
            self.row["completion_incomplete"] = json!(cause);
            return Ok("incomplete");
        }
        let budget = self.model.budget_status();
        if budget["requests_remaining"].as_u64().unwrap_or(0) == 0
            || budget["token_threshold_remaining"].as_u64().unwrap_or(0) == 0
            || budget["broker_halted"] == true
            || budget["fan_inference_halted"] == true
        {
            return Ok("budget");
        }
        let data = json!({"goal":self.goal,"apps":self.job.apps,"evidence":self.completion});
        self.clean_strings(&data)?;
        let body = gate::reviewer_body(config, PROMPT, &data, 4096);
        self.clean_strings(&body)?;
        self.clean(&body.to_string())?;
        if serde_json::to_vec(&body["messages"])?.len() > config.context_bytes {
            return Ok("budget");
        }
        let Some(foreground) = self.review_state(view) else {
            return Ok("state_changed");
        };
        let lines = self.backend.static_text().to_vec();
        self.completion_review_used = true;
        #[cfg(test)]
        self.backend.inspect_state("completion_review", &body);
        let reply = self.model_call("completion_review", 0, |model, call| {
            call.send(config, true, |end| model.desktop_chat(body, &[], end))
        });
        self.check()?;
        let reply = match reply {
            Ok(value) => value,
            Err(e)
                if matches!(
                    e.to_string().as_str(),
                    "actor_unavailable" | "actor_timeout"
                ) =>
            {
                return Ok("unavailable");
            }
            Err(e) => return Err(e),
        };
        let verdict = self.completion.verdict(&reply);
        let current = self.observe();
        self.check()?;
        if current.as_ref().ok() != Some(view)
            || self.backend.static_text() != lines
            || self.backend.observation_loss().cause.is_some()
            || self.review_state(view) != Some(foreground)
        {
            return Ok("state_changed");
        }
        self.check()?;
        Ok(verdict)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hard_refusals_and_second_done_never_qualify() {
        for reason in [
            "blocked_external",
            "no_evidence",
            "no_effect_evidence",
            "no_recent",
            "clause_no_input",
            "verification_budget_exhausted",
            "target_changed",
            "save_dialog",
            "condition_interrupted",
            "unsupported_in_background",
            "confirmation_required",
        ] {
            assert!(!reviewable(reason, false), "{reason}");
        }
        for reason in [
            "reground_visual",
            "effect_unconfirmed",
            "goal_unconfirmed",
            "verify_not_answered",
        ] {
            assert!(reviewable(reason, false));
            assert!(!reviewable(reason, true));
        }
    }

    #[test]
    fn strict_completion_replies_bind_dispatch_and_fresh_observation() {
        let mut log = Log::default();
        log.push(json!({"final":false}), false);
        log.push(json!({"action":"press #1"}), true);
        log.push(json!({"final":true}), false);
        let supported = json!({"coverage":"complete","requirements":[
            {"requirement":"check A","verdict":"supported","refs":[2,3]},
            {"requirement":"leave B alone","verdict":"supported","refs":[1,3]}
        ],"verdict":"supported"});
        let reply = |text: String| json!({"finish_reason":"stop","message":{"content":text}});
        assert_eq!(log.verdict(&reply(supported.to_string())), "supported");
        for (path, value, code) in [
            ("/coverage", json!("unknown"), "unsupported"),
            ("/verdict", json!("contradicted"), "unsupported"),
            ("/requirements/1/verdict", json!("unknown"), "unsupported"),
            ("/requirements/0/verdict", json!("yes"), "invalid"),
            ("/requirements/0/refs", json!([1, 3]), "unsupported"),
            ("/requirements/0/refs", json!([2, 9]), "unknown_ref"),
            ("/requirements/0/refs", json!([2, 2, 3]), "invalid"),
            ("/requirements/0/refs", json!([2.0, 3]), "invalid"),
            ("/requirements/0/refs", json!([]), "invalid"),
            ("/requirements/0/requirement", json!(" "), "invalid"),
            ("/requirements", json!([]), "invalid"),
            (
                "/requirements",
                json!(vec![supported["requirements"][0].clone(); 17]),
                "invalid",
            ),
        ] {
            let mut v = supported.clone();
            *v.pointer_mut(path).unwrap() = value;
            assert_eq!(log.verdict(&reply(v.to_string())), code, "{path}");
        }
        let mut v = supported.clone();
        v["requirements"][0]["refs"] = json!([2]);
        v["requirements"][1]["refs"] = json!([1]);
        assert_eq!(log.verdict(&reply(v.to_string())), "unsupported");
        let text = supported.to_string();
        for invalid in [
            "{".into(),
            format!("{text} {text}"),
            format!("{text}{}", " ".repeat(8192)),
            text.replacen('{', r#"{"extra":true,"#, 1),
            text.replacen('{', r#"{"coverage":"unknown","#, 1),
            text.replacen(r#""refs":"#, r#""refs":[],"refs":"#, 1),
            text.replacen(r#""refs":"#, r#""extra":1,"refs":"#, 1),
        ] {
            assert_eq!(log.verdict(&reply(invalid)), "invalid");
        }
        for (path, value) in [
            ("finish_reason", json!("length")),
            ("message", json!({"content":text,"tool_calls":[{}]})),
            ("message", json!({"content":text,"refusal":"no"})),
        ] {
            let mut r = reply(text.clone());
            r[path] = value;
            assert_eq!(log.verdict(&r), "invalid");
        }
    }

    #[test]
    fn four_apps_keep_first_changed_and_final_views_within_budget() {
        let mut log = Log::default();
        let controls: Vec<_> = (1..=60).map(crate::desktop::tests::element).collect();
        for step in 1..=14 {
            let app = (step - 1) % 4 + 1;
            let lines = [format!("Table {app} / revision {}", step / 9)];
            if let Some(item) = log.snapshot(app, &lines, &controls, false) {
                log.push(item, false);
            }
            log.push(
                json!({"step":step,"app_index":app,"action":"press #1",
                "appeared":{"controls":[controls[0]]},"disappeared":{"controls":[controls[1]]}}),
                true,
            );
        }
        let final_view = log
            .snapshot(2, &["Table 2 / revision 1".into()], &controls, true)
            .unwrap();
        log.push(final_view, false);
        assert_eq!(log.incomplete, None);
        assert!(log.size() < MAX_BYTES);
        assert_eq!(log.observations.len(), 9);
        for (i, item) in log.observations.iter().enumerate() {
            if (4..8).contains(&i) {
                assert!(item.get("controls").is_none());
            } else {
                assert_eq!(item["controls"].as_array().unwrap().len(), 60);
            }
        }
    }

    #[test]
    fn completion_bounds_latch_and_differences_preserve_repetitions() {
        assert_eq!(difference(&["a", "b", "a"], &["a"]), [&"b", &"a"]);
        let mut log = Log::default();
        for _ in 0..MAX_ITEMS {
            log.push(json!({}), true);
        }
        assert_eq!(log.incomplete, None);
        log.push(json!({}), false);
        log.observe(ObservationLoss {
            cause: Some("tree"),
            labels_clipped: true,
        });
        assert_eq!(log.incomplete, Some("log"));
        assert!(log.observations.is_empty());
        let mut log = Log::default();
        log.push(json!({"text":"界".repeat(MAX_BYTES / 3)}), false);
        assert_eq!(log.incomplete, Some("log"));
        assert!(log.size() <= MAX_BYTES && log.observations.is_empty());
    }
}
