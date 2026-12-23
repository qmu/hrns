use super::*;

struct Prepared {
    target: Element,
    destination: Option<Element>,
    multi_screen: Option<gate::Screen>,
    decision: u64,
    #[cfg(target_os = "macos")]
    refresh: Option<RefreshPress>,
}

struct Sent {
    target: Element,
    receipt: Dispatch,
    canvas_before: Option<Vec<u8>>,
    save_before: Option<SystemTime>,
    inactive_save: bool,
    pressed_save: bool,
    commit_press: bool,
}

impl Runner<'_> {
    pub(super) fn apply(
        &mut self, step_ns: u64, wait: &mut Wait, barrier: &mut bool,
        mut view: View, mut state: Value, proposal: Proposal,
    ) -> Result<&'static str> {
        let Proposal { ref cmd, local, .. } = proposal;
        let step = self.steps;
        if !matches!(cmd, Command::Done(_)) {
            self.progress.last_landed_goal = None;
        }
        let condition = watch::Condition::visible(&self.goal, &view, self.backend.static_text());
        if let Some(condition) = &condition
            && !matches!(cmd, Command::Fail(_))
        {
            if matches!(cmd, Command::Wait | Command::Done(_)) {
                self.last_action_step = step;
                self.row["action"] = json!("wait");
                self.watch_condition(condition, &view, None)?;
                return Ok("continue");
            }
            condition.validate(&view, cmd)?;
        }
        if self.job.mode == Mode::Background
            && match cmd {
                Command::Drag(..) => true,
                Command::Click(p) => view
                    .ax
                    .iter()
                    .any(|e| self.canvas_candidate(e) && contains(e.rect, *p)),
                Command::Key(k) if matches!(k.as_str(), "left" | "right" | "up" | "down") => view
                    .ax
                    .iter()
                    .any(|e| e.focused && self.canvas_candidate(e)),
                _ => false,
            }
        {
            bail!("mode_escalation_required")
        }
        if !cmd.permitted(self.job.mode, view.window)
            || (!local
                && self.job.mode == Mode::Drive
                && matches!(cmd,Command::Key(k) if actor_key(k).is_none()))
        {
            self.row["actor_failure"] = json!("not_permitted_in_mode");
            bail!("invalid_actor_command")
        }
        self.last_action_step = step;
        self.row["action"] = json!(cmd.action());
        if self.job.multi() && self.press_identity.is_some() && !matches!(cmd, Command::Press(_)) {
            self.press_identity = None;
            return Err(Box::new(TargetChanged(if matches!(cmd, Command::App(_)) {
                "app_switched"
            } else {
                "identity"
            })));
        }
        match cmd {
            Command::Wait => {
                // Wake for new instructions, but route them only on the next
                // step, after dropping this plan and observing the same job.
                for _ in 0..10 {
                    self.wait(1)?;
                    if let Some(session) = self.ui.session
                        && crate::steer::desktop_pending(self.root, session, self.notes)
                            .ok()
                            .context("steer_unavailable")?
                    {
                        break;
                    }
                }
                // Compare with the next step's fresh observation after routing
                // any notes that arrived while the actor waited.
                if self.series() && self.pending_clause_fits() {
                    wait.view = Some(view);
                }
                wait.waited = true;
                self.replan = true;
                return Ok("continue");
            }
            Command::App(_) | Command::Read(_) => return self.memory_action(cmd, &view),
            Command::Done(answer) => return self.done(answer, &proposal),
            Command::Fail(reason) => {
                self.answer = Some(reason.clone());
                bail!("actor_stopped")
            }
            _ => {}
        }
        if self.job.mode == Mode::Guide {
            return self.guide(step_ns, &view, &proposal);
        }

        let Some(mut prepared) = self.prepare_scoped(&mut view, &proposal, barrier)? else {
            return Ok("continue");
        };
        let target = &prepared.target;
        let item_drag = prepared.destination.is_some();
        let rename = matches!(cmd, Command::Rename(..));
        if self.job.mode != Mode::DryRun {
            self.backend.preview(cmd, Some(target))?;
            if self.backend.overlay_available() {
                let now = clock_ns();
                self.row["target_feedback_us"] = json!((now - prepared.decision) / 1000);
                self.row["feedback_ms"] = json!((now - step_ns) / 1_000_000);
                self.feedback_ns.get_or_insert(now);
            }
        }
        let shown = Instant::now();
        state["proposed_action"] = json!(cmd.action());
        state["target"] = json!(target);
        let gate = Instant::now();
        let screen = match prepared.multi_screen.take() {
            Some(screen) => screen,
            None => self.backend.gate_screen(target)?,
        };
        self.record_screen(&screen, target, cmd);
        let needs_confirmation =
            self.gate(&screen, target, &proposal, &state, &view, prepared.destination.as_ref());
        self.row["gate_ms"] = json!(gate.elapsed().as_millis());
        let needs_confirmation = needs_confirmation?;
        let can_prompt = !self.ui.web && !self.job.multi()
            && self.ui.session.is_some()
            && self.job.mode != Mode::DryRun
            && !self.config.desktop_unattended;
        if needs_confirmation && (item_drag || rename || !can_prompt || proposal.rating.is_none()) {
            bail!("confirmation_required")
        }
        if self.job.mode == Mode::DryRun {
            let line = if self.job.multi() {
                cmd.action()
            } else {
                cmd.line()
            };
            self.answer = Some(format!("Would {line} ({} {})", target.role, target.label));
            return Ok("dry-run");
        }
        // A redirect before or after confirmation discards this command.
        self.dwell(shown)?;
        if self.steer(proposal.notes())? {
            return Ok("continue");
        }
        let approval = if needs_confirmation {
            let binding = self.confirm(cmd, target, &view)?;
            if self.steer(proposal.notes())? {
                return Ok("continue");
            }
            Some(binding)
        } else {
            None
        };
        let Some(sent) = self.dispatch(
            step_ns, &view, &proposal, prepared, &screen, approval, condition.as_ref(), barrier,
        )? else {
            return Ok("continue");
        };
        self.check_effect(view, state, &proposal, sent, &screen, condition.is_some(), item_drag, *barrier)
    }

    fn done(&mut self, answer: &str, proposal: &Proposal) -> Result<&'static str> {
        let done = proposal.done;
        // A change that is owed a check keeps its own rule below.
        // In a series this finishes the current clause only.
        if proposal.flow.is_some()
            && !self.progress.pending_change()
            && let Some(before) = self.progress.unjudged_dispatch.take()
        {
            // A done that denies the goal contradicts itself. Ask once
            // more, as below, and keep the owed check.
            if done < 0.5 && !self.progress.done_recheck && !self.progress.fresh_done_used {
                self.progress.unjudged_dispatch = Some(before);
                self.progress.done_recheck = true;
                self.replan = true;
                return Ok("continue");
            }
            if done < 0.85 || self.progress.fresh_done_used {
                return self.unconfirmed("done_unconfirmed");
            }
            self.progress.fresh_done_used = true;
            let input = PendingAction { before, observed_change: false };
            let outcome = self.confirm_dispatch(input, false, true)?;
            if outcome != "answered" {
                return self.unconfirmed("done_unconfirmed");
            }
            self.answer = Some(answer.to_owned());
            return Ok("answered");
        }
        if (proposal.fallback || self.job.multi() || self.progress.pending_change())
            && let Some(before) = self.progress.before_action.take()
        {
            let outcome = match self.confirm_previous(before, proposal.fallback)? {
                // The planner claims the goal and the checker, who
                // cannot see the answer, does not contradict it.
                "owed_landed" if done >= 0.85 => "answered",
                "owed_landed" => return self.unconfirmed("done_unconfirmed"),
                outcome => outcome,
            };
            if outcome != "answered" {
                return Ok(outcome);
            }
            if self.row["completion_review"].is_null() {
                self.answer = Some(answer.to_owned());
            }
            return Ok("answered");
        }
        if self.job.multi() {
            if let Some(goal) = self.progress.last_landed_goal.take() {
                if done >= 0.85 && goal >= 0.5 {
                    self.answer = Some(answer.to_owned());
                    return Ok("answered");
                }
                return self.unconfirmed("done_unconfirmed");
            }
            return self.unconfirmed("actor_no_before");
        }
        if done >= 0.85 && (self.progress.landed || self.steps == 1) {
            self.answer = Some(answer.to_owned());
            return Ok("answered");
        }
        if done < 0.5 && !self.progress.done_recheck {
            self.progress.done_recheck = true;
            self.replan = true;
            return Ok("continue");
        }
        self.unconfirmed("done_unconfirmed")
    }

    fn guide(&mut self, step_ns: u64, view: &View, proposal: &Proposal) -> Result<&'static str> {
        let Proposal { ref cmd, image_window, .. } = *proposal;
        if let Some(window) = image_window {
            self.backend.verify_image_window(window)?;
        }
        if matches!(cmd, Command::Circle(..)) && cmd.target(&view.ax).is_none() {
            bail!("invalid_target")
        }
        self.backend.guide(cmd, view)?;
        let now = clock_ns();
        self.feedback_ns.get_or_insert(now);
        self.row["feedback_ms"] = json!((now - step_ns) / 1_000_000);
        let dwell = Instant::now();
        for _ in 0..35 {
            let waited = self.wait(1);
            self.row["dwell_ms"] = json!(dwell.elapsed().as_millis());
            waited?;
            if self.steer(proposal.notes())? {
                return Ok("continue");
            }
        }
        self.answer = Some(cmd.line());
        Ok("guide")
    }

    fn prepare_scoped(
        &mut self, view: &mut View, proposal: &Proposal, barrier: &mut bool,
    ) -> Result<Option<Prepared>> {
        let Proposal { ref cmd, local, image_window, .. } = *proposal;
        self.check()?;
        if self.backend.locked()
            && self.job.mode == Mode::Background
            && !cmd.locked_menu()
            && cmd.locked_scroll().is_none()
        {
            bail!("screen_locked")
        }
        if self.job.multi() {
            if self
                .config
                .ax_pairs(&self.job.apps[self.slot])
                .is_some_and(<[_]>::is_empty)
            {
                // No preparation or hit testing on a read-only app.
                let target = cmd.target(&view.ax).map(|(_, e)| e);
                self.row["denied_target"] = Self::denied_target_class(target, &[]);
                self.gate_record("structure", "target_denied");
                bail!("target_denied")
            }
            self.backend.verify_all_pins()?;
        }
        if let Some(window) = image_window.filter(|_| !self.backend.locked()) {
            self.backend.verify_image_window(window)?;
        }
        let decision = clock_ns();
        let prior = self.press_identity.take();
        if !local && self.job.mode == Mode::Background && matches!(cmd, Command::Press(_)) {
            let (_, picked) = cmd.target(&view.ax).context("invalid_target")?;
            let identity = (self.slot, picked.role.clone(), picked.label.clone());
            let unique = !picked.label.trim().is_empty()
                && view
                    .ax
                    .iter()
                    .filter(|e| e.role == picked.role && e.label == picked.label)
                    .count()
                    == 1;
            if prior.is_some_and(|old| !unique || old != identity) {
                return Err(Box::new(TargetChanged("identity")));
            }
            self.press_identity = unique.then_some(identity);
        }
        #[cfg(target_os = "macos")]
        let refresh = self
            .table_presses
            .take()
            .filter(|_| !local && !proposal.uncertain_pick);
        #[cfg(target_os = "macos")]
        if let Some(refresh) = &refresh
            && matches!(cmd, Command::Press(_))
        {
            let (index, _) = cmd.target(&view.ax).context("invalid_target")?;
            refresh(self.backend, cmd, &mut view.ax[index], false)?;
        }
        let rename = matches!(cmd, Command::Rename(..));
        *barrier |= rename;
        let target = self.backend.prepare(cmd, view).inspect_err(|e| {
            if e.to_string() == "confirmation_required" {
                self.gate_record("structure", "protected_target");
                if let Some(block) = e.downcast_ref::<SaveBlocked>() {
                    self.row["save_blocked"] = json!(block.0);
                }
            }
        })?;
        let destination = self.backend.item_drag_destination(cmd, view);
        if let Command::Drag(start, end) = cmd {
            if let Some(dest) = &destination {
                if proposal.flow.is_some() && self.row["plan_step"] != json!(self.steps) {
                    *barrier = true;
                    self.replan = true;
                    return Ok(None);
                }
                *barrier = true;
                if self.job.mode != Mode::Drive
                    || !view.ax.contains(&target)
                    || !view.ax.contains(dest)
                    || !item_role(&target.role)
                    || !item_role(&dest.role)
                    || target.id == dest.id
                    || !contains(target.rect, *start)
                    || !contains(dest.rect, *end)
                    || target.label.trim().is_empty()
                    || dest.label.trim().is_empty()
                    || spoken::normalized(&target.label) == spoken::normalized(&dest.label)
                    || gate::protected_drop_name(&dest.label)
                {
                    self.gate_record("structure", "protected_drop_destination");
                    bail!("confirmation_required")
                }
                self.clean(&dest.label)?;
            } else {
                let surface = target.canvas()
                    || (target.focused_image()
                        && self.backend.browser()
                        && self.backend.gate_screen(&target)?.in_web_area);
                if !surface || !contains(target.rect, *start) || !contains(target.rect, *end) {
                    bail!("invalid_target")
                }
            }
        }
        let multi_screen = if self.job.multi() {
            let mut screen = self.backend.gate_screen(&target)?;
            screen.direct_multiline = screen.writable_value
                && matches!(cmd, Command::Set(..))
                && target.role == "AXTextArea"
                && gate::submit(cmd);
            if let Some(reason) =
                screen.multi_guard(self.backend.browser(), cmd, self.written[self.slot])
            {
                self.row["submit_key"] = json!(gate::submit(cmd));
                self.gate_record("structure", reason);
                bail!("confirmation_required")
            }
            Some(screen)
        } else {
            None
        };
        self.check_scope(cmd, &target, view)?;
        self.clean(&target.label)?;
        let press = matches!(cmd, Command::Press(_) | Command::Click(_));
        if press
            && self.observations[self.slot]
                .changed_commit
                .as_ref()
                .is_some_and(|(role, label)| role == &target.role && label == &target.label)
        {
            // Keep the original before_action for the normal completion check.
            self.gate_record("structure", "repeat_commit");
            self.observations[self.slot].repeat_commit = true;
            self.replan = true;
            return Ok(None);
        }
        if let Command::Set(_, value) | Command::Rename(_, value) | Command::Type(value) = cmd {
            self.memory.edits.push(value.clone());
        }
        Ok(Some(Prepared {
            target, destination, multi_screen, decision,
            #[cfg(target_os = "macos")]
            refresh,
        }))
    }

    fn check_scope(&mut self, cmd: &Command, target: &Element, view: &View) -> Result<()> {
        // Enforce scope before preview or any confirmation opportunity. A Set
        // remains bound to this field even when AXValue needs a typing fallback.
        if let Some(allowed) = self.config.ax_pairs(&self.job.apps[self.slot]) {
            let direct = matches!(
                cmd,
                Command::Press(_) | Command::Set(..) | Command::Click(_) | Command::Focus(_)
            );
            if !(self.job.mode == Mode::Background
                || (self.job.multi() && self.job.mode == Mode::DryRun))
                || !(direct || cmd.locked_menu())
                || !(gate::allowed_target(allowed, target)
                    || gate::allowed_document_set(
                        allowed,
                        cmd,
                        target,
                        &view.ax,
                        self.backend.complete_tree(),
                    ))
            {
                self.gate_record("structure", "target_denied");
                if self.job.multi() {
                    self.row["denied_target"] = Self::denied_target_class(Some(target), allowed);
                    bail!("target_denied")
                }
                // Journal only the identities used for this comparison. Never
                // serialize the command payload, AX values or the full config.
                let name = |s: &str| self.clean(s).ok().map(|_| s.to_owned());
                let pairs: Vec<_> = allowed
                    .iter()
                    .map(|[role, label]| [name(role), name(label)])
                    .collect();
                // Rows and popups can derive a fallback label from AXValue.
                // Require independent name metadata before logging those.
                let named = !matches!(target.role.as_str(), "AXPopUpButton" | "AXRow")
                    || self.backend.gate_screen(target).is_ok_and(|s| {
                        [s.title, s.description, s.placeholder].contains(&target.label)
                    });
                let label = named.then(|| name(&target.label)).flatten();
                let denied = json!({"role":name(&target.role),"label":label});
                self.row["denied_target"] = denied;
                self.row["desktop_ax_targets"] = json!(pairs);
                bail!("target_denied")
            }
        }
        Ok(())
    }

    fn record_screen(&mut self, screen: &gate::Screen, target: &Element, cmd: &Command) {
        if let Some(code) = screen.window_subrole_status {
            self.row["window_subrole_status"] = json!(code);
        }
        if let Some(reason) = screen.native_unavailable {
            self.row["native_unavailable"] = json!(reason.chars().take(64).collect::<String>());
        }
        if matches!(cmd, Command::Press(_)) {
            let check = screen.modal_check();
            self.row["modal_check"] = json!(check);
            if check == "unknown"
                && let Some(failure) = screen.modal_unknown
            {
                self.row["modal_unknown"] = json!(failure);
            }
        }
        self.row["submit_key"] = json!(screen.submit_key(target, cmd));
    }

    fn dwell(&mut self, shown: Instant) -> Result<()> {
        // Count safety review toward the dwell, but never cover the ring
        // with the human approval panel before that interval has elapsed.
        if !(self.config.desktop_unattended && self.job.mode == Mode::Background) {
            let dwell = Duration::from_millis(self.config.desktop_feedback_ms);
            let waiting = Instant::now();
            while let Some(left) = dwell.checked_sub(shown.elapsed()) {
                self.check()?;
                std::thread::sleep(left.min(Duration::from_millis(10)));
                self.row["dwell_ms"] = json!(waiting.elapsed().as_millis());
            }
        }
        Ok(())
    }

    fn confirm(&mut self, cmd: &Command, target: &Element, view: &View) -> Result<[u8; 32]> {
        view.frame.require()?;
        if self.backend.locked() {
            bail!("screen_locked")
        }
        let binding = cmd.approval(target, &view.jpeg);
        self.check()?;
        // A human wait has no bound but the run deadline: say so in the journal first.
        self.row["outcome"] = json!("awaiting_approval");
        self.publish(false)?;
        let confirm = Instant::now();
        let approved = self.backend.confirm(cmd, target, &|| {
            (self.active)() && Instant::now() < self.deadline
        });
        self.row["confirm_ms"] = json!(confirm.elapsed().as_millis());
        approved?;
        Ok(binding)
    }

    fn dispatch(
        &mut self, step_ns: u64, view: &View, proposal: &Proposal, prepared: Prepared,
        screen: &gate::Screen, approval: Option<[u8; 32]>, condition: Option<&watch::Condition>,
        barrier: &mut bool,
    ) -> Result<Option<Sent>> {
        let target = prepared.target;
        let item_drag = prepared.destination.is_some();
        let Proposal { ref cmd, local, image_window, .. } = *proposal;
        let press = matches!(cmd, Command::Press(_) | Command::Click(_));
        // Do not dispatch when the known allowance cannot cover verification.
        if !local && !self.verification_available() {
            bail!("verification_budget_exhausted")
        }
        self.check()?;
        self.row["pointer_speed"] = json!(self.speed);
        #[cfg(target_os = "macos")]
        let mut target = target;
        let (active, deadline) = (self.active, self.deadline);
        let live = || active() && Instant::now() < deadline;
        let result = self
            .backend
            .glide(cmd, &target, approval, self.speed, &live);
        let saving =
            cmd.save() && self.job.mode == Mode::Background && self.config.desktop_unattended;
        let inactive_save = saving && screen.pid_save(cmd, &target);
        // modal_commit also covers the native save destinations in review_structure.
        let commit_press = press && screen.modal_commit(&target);
        if proposal.flow.is_some() {
            *barrier |= commit_press
                || (press && screen.explicit_commit(&target))
                || cmd.save()
                || screen.submit_key(&target, cmd);
        }
        let mut canvas_before = None;
        let mut save_before = None;
        let mut pressed_save = false;
        let image_window = image_window.filter(|_| !self.backend.locked());
        let mut receipt = Dispatch {
            image_window,
            ..Default::default()
        };
        let result = if result.is_ok() {
            if self.backend.overlay_available() {
                let now = clock_ns();
                self.pointer_ns.get_or_insert(now);
                self.row["pointer_ms"] = json!((now - step_ns) / 1_000_000);
            }
            self.check()?;
            self.backend.ripple(&live)?;
            self.check()?;
            if matches!(cmd, Command::Drag(..)) && !item_drag {
                // Take the baseline after hover and before final dispatch validation.
                view.frame.require()?;
                canvas_before = Some(
                    self.backend
                        .canvas_frame(target.rect)
                        .context("frames_unavailable")?,
                );
                self.check()?;
            }
            if self.watch_save {
                self.check_save(false)?;
            }
            if saving {
                save_before = self.save_time(screen);
            }
            let slot = &self.observations[self.slot];
            let prior = !slot.web_edits.is_empty();
            let web_set = screen.in_web_area && matches!(cmd, Command::Set(..));
            let check_prior = if self.job.multi() {
                self.backend.browser() || prior && (cmd.save() || press || web_set)
            } else {
                prior && (web_set || cmd.save() || gate::submit(cmd) || commit_press)
            };
            if check_prior {
                if let Err(err) = slot.check_web_edits(view, self.backend) {
                    if self.backend.background_safari() {
                        self.row["web_set"] = json!(WebSet {
                            prior_edits: Some("mismatch"),
                            failed_phase: Some("prior_edits"),
                            ..Default::default()
                        });
                    }
                    return Err(err);
                }
                self.check()?;
            }
            if let Some(condition) = condition {
                let watching = Instant::now();
                self.watch_condition(condition, view, Some((cmd, &target, screen)))?;
                self.row["watch_ms"] = json!(watching.elapsed().as_millis());
            }
            #[cfg(target_os = "macos")]
            if let Some(refresh) = prepared.refresh
                && gate::can_refresh_press(cmd, approval.is_some(), receipt.first_input.is_some())
            {
                refresh(self.backend, cmd, &mut target, true)?;
            }
            if let Some(window) = image_window {
                self.backend.verify_image_window(window)?;
            }
            if self.joint.is_some() && matches!(self.row["gate_layer"].as_str(),Some("actor_gate"|"decider")) {
                self.recheck_surface(view)?;
            }
            if self.joint.is_some() && self.steer(Notes::Defer)? {
                return Ok(None);
            }
            let start = Instant::now();
            let result = if inactive_save {
                self.start_inactive_save(&target, save_before, &live)
                    .map(|input| receipt.first_input = Some(input))
            } else {
                self.backend
                    .dispatch(cmd, &target, approval, &live, &mut receipt)
            };
            if let Some(web) = &mut receipt.web_set {
                web.prior_edits = (prior && check_prior).then_some("match");
                self.row["web_set"] = json!(web);
            }
            self.row["act_ms"] = json!(start.elapsed().as_millis());
            if let Err(err) = &result
                && let Some(info) = err.downcast_ref::<FocusMismatch>()
            {
                if !self.job.multi() && receipt.web_set.is_none() {
                    self.row["focus_mismatch"] = self.focus_record(info);
                }
            }
            if let Some(input) = &receipt.first_input {
                pressed_save = inactive_save && matches!(input, Input::Ax(_));
                let (kind, now) = match *input {
                    Input::Ax(t) => ("ax", t),
                    Input::Events(t) => ("events", t),
                    Input::PidKey(t) => ("pid_key", t),
                };
                self.row["dispatch_ns"] = json!(now);
                self.row["dispatch"] = json!(kind);
                self.action_ns.get_or_insert(now);
                self.row["action_ms"] = json!((now - step_ns) / 1_000_000);
            }
            result
        } else {
            result
        };
        // Preserve the dispatch receipt even when a stop arrived during AX.
        if result.is_ok() {
            self.row["ax_reverified"] = json!(true);
        }
        self.check()?;
        let changed = result.as_ref().is_err_and(|e| e.to_string() == "target_changed");
        if changed && self.row["model_calls"]["actor_press"].is_object() {
            self.gate_record("structure", "actor_press_invalidated");
        }
        if changed && approval.is_some() {
            self.row["approval_invalidated"] = json!(true);
            if local || !self.row["action_ms"].is_null() {
                bail!("target_changed")
            }
            self.observations[self.slot].last_image = None;
            self.replan = true;
            return Ok(None);
        }
        self.watch_save = saving;
        if self.watch_save {
            self.check_save(false)?;
        }
        result?;
        if receipt.first_input.is_some() {
            self.progress.unjudged_dispatch = None;
        }
        if self.job.multi()
            && matches!(cmd, Command::Set(..) | Command::Type(_))
            && self.cross_app_data()
        {
            self.written[self.slot] = true;
        }
        Ok(Some(Sent {
            target, receipt, canvas_before, save_before, inactive_save, pressed_save, commit_press,
        }))
    }

    fn save_time(&self, screen: &gate::Screen) -> Option<SystemTime> {
        screen.save_document.as_deref().and_then(|url| self.backend.save_mtime(url))
    }

    fn check_effect(
        &mut self, view: View, mut state: Value, proposal: &Proposal, sent: Sent,
        screen: &gate::Screen, watching: bool, item_drag: bool, barrier: bool,
    ) -> Result<&'static str> {
        let Proposal { ref cmd, local, flow, .. } = *proposal;
        let Sent { target, receipt, canvas_before, save_before, inactive_save, pressed_save, commit_press } = sent;
        let saving = self.watch_save;
        let rename = matches!(cmd, Command::Rename(..));
        let press = matches!(cmd, Command::Press(_) | Command::Click(_));
        let start = Instant::now();
        let complete = proposal.flow.is_some() && self.planner_tree_complete();
        let visual = self.visual(&view);
        // settle replaces the backend's text, including AXWebArea descendants.
        let before_text = self.backend.static_text().to_vec();
        let batch = flow == Some(plan::Flow::More);
        let fast = batch && !barrier && self.row["gate_layer"] != "actor_gate";
        let proof = |after: &View, backend: &dyn Backend| {
            if item_drag {
                return None;
            }
            plan::effect(cmd, &target, &view, after, &before_text, backend)
                .or_else(|| {
                    if batch {
                        plan::selection_effect(cmd, &target, &view, after)
                    } else {
                        None
                    }
                })
        };
        let after = self.settle(&view, batch, rename, |after, backend| fast && proof(after, backend).is_some());
        self.row["settle_ms"] = json!(start.elapsed().as_millis());
        let safari_set = receipt.web_set.is_some();
        let mut after = after.inspect_err(|_| {
            if safari_set {
                self.row["web_set"]["failed_phase"] = json!("value_readback");
            }
        })?;
        if safari_set && after.surface.frontmost {
            self.row["web_set"]["background_after_value"] = json!(false);
            self.row["web_set"]["failed_phase"] = json!("background_after_value");
            bail!("unsupported_in_background")
        }
        if watching {
            let mut expected = target.clone();
            expected.selected = Some(true);
            if after.surface.generation != view.surface.generation
                || after.surface.sheet
                || after.window != view.window
                || !self.backend.complete_tree()
                || !after.ax.contains(&expected)
            {
                bail!("effect_not_observed")
            }
            self.row["effect"] = json!("checked");
            self.progress.landed = true;
            if self.joint.is_none() { return Ok("answered"); }
        }
        let save_after = if saving {
            self.check_saved(&target, screen, save_before, pressed_save, &mut after, start)?
        } else {
            None
        };
        let pixels = view.pixels_changed(&after);
        self.row["after_frame"] = json!(after.frame);
        self.row["pixels_changed"] = json!(pixels);
        let ax_changed = view.ax != after.ax || view.surface != after.surface;
        self.row["ax_changed"] = json!(ax_changed);
        let observation = &mut self.observations[self.slot];
        observation.repeat_commit = false;
        observation.changed_commit = (commit_press && (ax_changed || pixels))
            .then(|| (target.role.clone(), target.label.clone()));
        // A search can replace the form. Focus changes and pixel differences
        // alone are not evidence that we left it.
        if !self.job.multi()
            && press
            && !commit_press
            && receipt.first_input.is_some()
            && (view.surface.generation != after.surface.generation
                || view.surface.content != after.surface.content)
        {
            observation.web_edits.clear();
        }
        if let Some(before) = canvas_before {
            // Window chrome may change even when the canvas receives no input.
            // A changed crop permits review, never establishes success by itself.
            let changed = pixels
                && view.window == after.window
                && !after.surface.sheet
                && after
                    .ax
                    .iter()
                    .any(|e| e.id == target.id && e.role == target.role && e.rect == target.rect)
                && self
                    .backend
                    .canvas_frame(target.rect)
                    .is_some_and(|frame| frame != before);
            self.row["canvas_changed"] = json!(changed);
            self.check()?;
            if !changed {
                bail!("effect_not_observed")
            }
        }
        // A keypad highlight, disabled button or changing image is not
        // evidence of input. Stop before a batch, replan or final review
        // can transfer an unchanged display to a different application.
        if self.job.multi()
            && self.backend.calculator()
            && matches!(cmd, Command::Press(_) | Command::Click(_))
            && target.role == "AXButton"
            && !calculator_changed(&before_text, self.backend.static_text())
        {
            bail!("effect_not_observed")
        }
        self.recent.push(self.steps, cmd, &target, &self.row,
            self.job.multi().then_some(self.job.apps[self.slot].as_str()));
        if saving {
            let (Some(a), Some(b)) = (save_before, save_after) else {
                bail!("effect_not_observed")
            };
            if a == b {
                if inactive_save {
                    self.row["save_blocked"] = json!("mtime_unchanged_after_pid_key");
                    bail!("unsupported_in_background")
                }
                bail!("effect_not_observed")
            }
            self.row["effect"] = json!("mtime");
            state["save_evidence"] = json!("mtime");
            if local {
                return Ok("answered");
            }
        }
        if local && !safari_set && !item_drag && !rename {
            if self.job.mode == Mode::Background && matches!(cmd, Command::Set(..)) {
                if view.surface.generation != after.surface.generation
                    || !self.backend.value_matches(cmd, &target)
                {
                    bail!("effect_not_observed")
                }
                self.row["effect"] = json!("value");
                return Ok("answered");
            }
            // No inference, including on a miss. Never repeat a possibly landed edit.
            let ax_effect =
                self.job.mode == Mode::Background && view.surface.content != after.surface.content;
            if !pixels && view.ax == after.ax && !ax_effect {
                bail!("effect_not_observed")
            }
            return Ok("answered");
        }
        let proof = proof(&after, self.backend);
        if self.check_web_set(cmd, &target, &view, &after, proof, safari_set, local)? {
            return Ok("answered");
        }
        if let Some(proof) = proof {
            self.row["effect"] = json!(proof);
            self.recent.effect(proof);
            // The final multi-app action still needs B's judgment.
            if !(self.job.multi() && flow == Some(plan::Flow::Last)) {
                self.misses = 0;
            }
            self.progress.landed = true;
            self.observations[self.slot].last_image = frame_digest(&after.jpeg);
        }
        if let Some(joint) = &mut self.joint {
            if matches!(cmd, Command::Set(..)) && proof != Some("value")
                || self.job.multi() && self.backend.calculator() && press && proof != Some("calculator")
            {
                bail!("effect_not_observed")
            }
            if receipt.first_input.is_none() { bail!("action_failed") }
            joint.after = Some((after, target.label));
            return Ok("continue");
        }
        let before = Rc::new(BeforeAction {
            action: cmd.action(), step: self.steps, slot: self.slot, view, text: before_text,
            target, visual, local_effect: proof.or(saving.then_some("mtime")),
        });
        self.route_check(state, proposal, before, &after, proof, complete, item_drag, receipt.first_input.is_some())
    }

    fn check_saved(
        &mut self, target: &Element, screen: &gate::Screen, save_before: Option<SystemTime>,
        pressed_save: bool, after: &mut View, start: Instant,
    ) -> Result<Option<SystemTime>> {
        let mut save_after = self.save_time(screen);
        // Only fall back after a full panel watch and a positive reading
        // of the unchanged, originally pinned file.
        if pressed_save
            && let Some(baseline) = save_before
            && save_after == Some(baseline)
        {
            self.check()?;
            self.check_save(after.surface.sheet)?;
            let retry = Instant::now();
            let (active, deadline) = (self.active, self.deadline);
            let live = || active() && Instant::now() < deadline;
            let sent = self
                .backend
                .send_save(target, SaveRoute::PidKey, baseline, &live);
            let elapsed = retry.elapsed().as_millis();
            self.row["act_ms"] = json!(self.row["act_ms"].as_u64().unwrap_or(0) as u128 + elapsed);
            if matches!(sent, Ok(Input::PidKey(_))) {
                self.row["save_first_dispatch"] = json!("ax");
                self.row["dispatch"] = json!("pid_key");
            }
            self.check_save(false)?;
            if !matches!(sent?, Input::PidKey(_)) {
                bail!("action_failed")
            }
            *after = self.settle(after, false, false, |_, _| false)?;
            self.row["settle_ms"] = json!(start.elapsed().as_millis() - elapsed);
            save_after = self.save_time(screen);
        }
        Ok(save_after)
    }

    fn check_web_set(
        &mut self, cmd: &Command, target: &Element, view: &View, after: &View,
        proof: Option<&str>, safari_set: bool, local: bool,
    ) -> Result<bool> {
        if (self.job.multi() || safari_set)
            && matches!(cmd, Command::Set(..))
            && (proof != Some("value")
                || (safari_set
                    && !self.job.multi()
                    && view.surface.generation != after.surface.generation))
        {
            if safari_set {
                self.row["web_set"]["failed_phase"] = json!("value_readback");
            }
            bail!("effect_not_observed")
        }
        if (self.job.multi() || safari_set)
            && self.backend.browser()
            && let Command::Set(_, value) = cmd
        {
            let slot = &mut self.observations[self.slot];
            slot.web_edits.retain(|edit| !edit.matches(target));
            slot.check_web_edits(after, self.backend)
                .inspect_err(|_| {
                    if safari_set {
                        self.row["web_set"]["prior_edits"] = json!("mismatch");
                        self.row["web_set"]["failed_phase"] = json!("prior_edits");
                    }
                })?;
            let edit = WebEdit {
                field: target.clone(),
                value: value.clone(),
                generation: (!self.job.multi()).then_some(after.surface.generation),
            };
            edit.check(after, self.backend).inspect_err(|_| {
                if safari_set {
                    self.row["web_set"]["failed_phase"] = json!("value_readback");
                }
            })?;
            slot.web_edits.push(edit);
            if local {
                self.row["effect"] = json!("value");
                return Ok(true);
            }
        }
        Ok(false)
    }

    fn route_check(
        &mut self, mut state: Value, proposal: &Proposal, before: Rc<BeforeAction>, after: &View,
        proof: Option<&'static str>, complete: bool, item_drag: bool, dispatched: bool,
    ) -> Result<&'static str> {
        let Proposal { ref cmd, flow, .. } = *proposal;
        let rename = matches!(cmd, Command::Rename(..));
        let saving = self.watch_save;
        // An unjudged change stays owed to the final check, whatever follows it.
        let owed = proposal.flow.is_some() && self.progress.pending_change();
        if self.job.multi() {
            let evidence = &mut self.observations[self.slot].evidence;
            if let Some(effect) = proof.or(saving.then_some("mtime")) {
                evidence.verified(effect);
            }
            self.progress.before_action = None;
        }
        let unexpected_window = proposal.flow.is_some()
            && (after.surface.sheet
                || after.surface.dialog
                || before.view.surface.windows != after.surface.windows);
        self.record_action(cmd, &before, after)?;
        // A reviewed barrier may end the batch before B or the owed-action
        // path. Keep the actual input for an explicit planner Done.
        if proposal.flow.is_some()
            && !self.job.multi()
            && dispatched
            && before.local_effect.is_none()
            && !unexpected_window
            && !before.view.surface.sheet
            && !before.view.surface.dialog
        {
            self.progress.unjudged_dispatch = Some(Rc::clone(&before));
        }
        if item_drag || rename {
            let (action, modal) = if rename {
                ("rename", "rename_modal")
            } else {
                ("item_drag", "item_drag_modal")
            };
            state[action] = json!(true);
            state[modal] = json!(
                after.surface.sheet || after.surface.dialog
                    || before.view.surface.windows != after.surface.windows
            );
            if flow == Some(plan::Flow::Last) {
                state["completion_check"] = json!(true);
            }
            self.prepare_verification(state, &before, after)?;
            return if proposal.flow.is_some() {
                Ok("verify")
            } else {
                self.verify(None, false)
            };
        }
        if flow == Some(plan::Flow::More)
            && (!complete
                || !self.planner_tree_complete()
                || !plan::stable(&before.view, after, cmd, &before.target))
        {
            self.row["plan_invalidated"] = json!(true);
            self.replan = true;
            if !unexpected_window && !saving {
                if owed {
                    self.progress.remember(before, owed);
                }
                return Ok("continue");
            }
        }
        let changed = before.has_evidence(after, self.backend.static_text());
        if unexpected_window {
            if flow == Some(plan::Flow::Last) {
                state["completion_check"] = json!(true);
            }
            self.prepare_verification(state, &before, after)?;
            if self.job.multi() && flow != Some(plan::Flow::Last) {
                self.progress.remember(before, owed);
            }
            return Ok("verify");
        }
        // A goal spoken in clauses is judged clause by clause: only a judged
        // action ends the current one and lets the next begin.
        if flow == Some(plan::Flow::Replan)
            && proof.is_none()
            && !saving
            && !self.series()
            && before.view.window == after.window
            && before.view.surface.frontmost == after.surface.frontmost
            && !before.view.surface.sheet
            && !before.view.surface.dialog
            && after.surface.windows.is_some()
            && (before.view.pixels_changed(after)
                || before.view.ax != after.ax
                || before.view.popup_values != after.popup_values
                || before.view.surface.content != after.surface.content
                || before.text != self.backend.static_text())
        {
            self.row["effect"] = json!("observed_change");
            self.recent.effect("observed_change");
            self.progress.remember(before, true);
            self.misses = 0;
            self.replan = true;
            return Ok("continue");
        }
        if proposal.flow.is_some() && saving
            || ((self.job.multi() || owed || proof == Some("calculator"))
                && flow == Some(plan::Flow::Last))
        {
            if flow == Some(plan::Flow::Last) {
                state["completion_check"] = json!(true);
            }
            self.prepare_verification(state, &before, after)?;
            if let Some(check) = &mut self.verification {
                check.owed = owed && !saving && proof != Some("calculator");
                check.planner_last_action = flow == Some(plan::Flow::Last)
                    && !saving
                    && !before.view.surface.sheet
                    && !before.view.surface.dialog;
            }
            if self.job.multi() && flow != Some(plan::Flow::Last) {
                self.progress.remember(before, owed);
            }
            return Ok("verify");
        }
        if proof.is_none() && changed {
            self.prepare_verification(state, &before, after)?;
        }
        if proposal.flow.is_none() || self.job.multi() || owed {
            self.progress.remember(before, owed);
        }
        if proof.is_some() {
            return Ok(match flow {
                Some(plan::Flow::Last) => "answered",
                Some(plan::Flow::More) => "next_line",
                _ => "continue",
            });
        }
        if !changed {
            return self.miss();
        }
        if proposal.flow.is_some() {
            return Ok("verify");
        }
        self.verify(None, false)
    }
}
