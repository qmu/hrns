use super::*;

pub(super) fn unfinished(text: &str) -> bool {
    let text = text.trim_end();
    text.ends_with("...") || text.ends_with('…')
}

pub(super) fn addition(text: &str) -> bool {
    let s = spoken::normalized(text);
    if [
        "instead ",
        "actually",
        "no,",
        "correction",
        "訂正",
        "違う",
        "やっぱり",
        "ではなく",
    ]
    .iter()
    .any(|p| s.starts_with(p))
    {
        return false;
    }
    unfinished(&s) || spoken::followup_question(&s) || explicit_addition(&s)
}

pub(super) fn explicit_addition(text: &str) -> bool {
    let s = spoken::normalized(text);
    ["then ", "and ", "next ", "次に", "それから", "続いて"]
        .iter()
        .any(|p| s.starts_with(p))
}

impl Runner<'_> {
    pub(super) fn series(&self) -> bool {
        self.ui.session.is_some()
            && !self.job.multi()
            && self.job.mode == Mode::Background
            && (unfinished(&self.goal) || !self.pending.is_empty())
    }

    pub(super) fn pending_clause_fits(&self) -> bool {
        self.pending.front().is_none_or(|next| self.goal.len() + 1 + next.len() <= 4096)
    }

    pub(super) fn merge_pending_clause(&mut self) -> Result<()> {
        let Some(next) = self.pending.front() else {
            return Ok(());
        };
        if !self.pending_clause_fits() {
            return Ok(());
        }
        let merged = format!("{} {next}", self.goal);
        self.clean(&merged)?;
        self.pending.pop_front();
        self.goal = merged;
        self.merged_goal = true;
        self.ui.direct = false;
        self.answer = None;
        // The first clause is still part of the goal. Keep its owed check.
        if !self.pending_observed_change() {
            self.before_action = None;
        }
        self.verification = None;
        self.landed = false;
        self.done_recheck = false;
        self.misses = 0;
        self.replan = true;
        self.row["pending_clauses"] = json!(self.pending.len());
        self.row["clause_merged"] = json!(true);
        Ok(())
    }

    // Every exit (including planner and local proof) goes through this barrier.
    pub(super) fn finish_clause(&mut self, code: &'static str) -> Result<&'static str> {
        if !self.series() || self.wait_view.is_some() {
            return Ok(code);
        }
        if code != "answered" && !(code == "continue" && self.landed) {
            return Ok(code);
        }
        self.answer = None;
        if !self.landed && self.row["lane"] != "answer" && self.row["dispatch"].is_null() {
            return self.unconfirmed("clause_no_input");
        }
        // A trailing ellipsis reserves the next clause. Don't spend model
        // requests or repeat an already landed action while the speaker pauses.
        for tick in 0..=120 {
            if self.steer()? {
                return Ok("continue");
            }
            if let Some(next) = self.pending.pop_front() {
                self.goal = next;
                self.merged_goal = false;
                self.completion = completion::Log::default();
                self.ui.direct = false;
                self.before_action = None;
                self.unjudged_dispatch = None;
                self.fresh_done_used = false;
                self.verification = None;
                self.landed = false;
                self.replan = false;
                self.done_recheck = false;
                self.misses = 0;
                self.row["pending_clauses"] = json!(self.pending.len());
                return Ok("continue");
            }
            if tick < 120 {
                self.wait(1)?;
            }
        }
        bail!("continuation_missing")
    }
}

// A date elsewhere on an invoice is not evidence for the due date. AX can
// expose the label and value as separate adjacent static text nodes.
pub(super) fn grounded(goal: &str, lines: &[String], answer: &str) -> bool {
    let goal = spoken::normalized(goal);
    if !(goal.contains("due date") || goal.contains("支払期日")) {
        return lines.iter().any(|line| line.trim() == answer.trim());
    }
    let mut fields = lines.iter().enumerate().filter_map(|(i, line)| {
        let label = spoken::normalized(line);
        let prefix = ["due date", "支払期日", "期日"]
            .into_iter()
            .find(|p| label.starts_with(p))?;
        let rest = label.strip_prefix(prefix)?;
        if !rest.is_empty() && !rest.starts_with([' ', ':']) {
            return None;
        }
        let value = rest.trim_start_matches([' ', ':']);
        Some(if value.is_empty() {
            lines
                .get(i + 1)
                .map(|s| spoken::normalized(s))
                .unwrap_or_default()
        } else {
            value.to_owned()
        })
    });
    fields
        .next()
        .is_some_and(|value| !value.is_empty() && value == spoken::normalized(answer))
        && fields.next().is_none()
}
