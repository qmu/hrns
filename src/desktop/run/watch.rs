use super::*;

// The condition comes from the parent goal, never a screen string or actor
// proposal. Support only positive enable requests and exact percentage units.
#[derive(Clone, serde::Serialize)]
pub(super) struct Condition {
    metric: String,
    comparator: &'static str,
    unit: &'static str,
    threshold: f64,
    target: String,
}

fn percent(s: &str) -> Option<f64> {
    let (whole, fraction) = s.split_once('.').unwrap_or((s, "0"));
    if !(1..=3).contains(&whole.len())
        || !(1..=4).contains(&fraction.len())
        || !whole
            .bytes()
            .chain(fraction.bytes())
            .all(|c| c.is_ascii_digit())
    {
        return None;
    }
    s.parse::<f64>().ok().filter(|v| *v <= 100.)
}

impl Condition {
    pub(super) fn parse(goal: &str) -> Result<Option<Self>> {
        let normalized = spoken::normalized(goal)
            .replace("パーセント", "%")
            .replace(" percent", "%");
        let s = normalized.trim_end_matches(['.', '。']);
        let watch = s.starts_with("watch ")
            || s.contains("監視")
            || s.contains("as soon as")
            || s.contains("を超え")
            || s.contains("を下回")
            || s.contains(" above ")
            || s.contains(" below ")
            || s.contains(" when ")
            || s.contains(" if ")
            || s.starts_with("when ")
            || s.starts_with("if ")
            || s.contains(['>', '<']);
        if !watch
            || !(s.contains('%')
                || s.contains("監視")
                || s.starts_with("watch ")
                || s.contains("enable ")
                || s.contains("有効に"))
        {
            return Ok(None);
        }
        if s.matches('%').count() != 1 {
            bail!("unsupported_condition")
        }
        let (target, metric, comparator, number) =
            Self::parts(s).context("unsupported_condition")?;
        for name in [metric, target] {
            if name.is_empty()
                || name.len() > 96
                || name.trim() != name
                || !name
                    .chars()
                    .all(|c| c.is_alphabetic() || matches!(c, ' ' | '-'))
            {
                bail!("unsupported_condition")
            }
        }
        Ok(Some(Self {
            metric: metric.into(),
            comparator,
            unit: "%",
            threshold: percent(number).context("unsupported_condition")?,
            target: target.into(),
        }))
    }

    fn parts(s: &str) -> Option<(&str, &str, &'static str, &str)> {
        if let Some(body) = s.strip_suffix("を有効にして") {
            let body = body.split_once("監視して、").map_or(body, |(_, rest)| rest);
            let (metric, rest) = body.split_once('が')?;
            for (word, op) in [
                ("%を超えた瞬間に", ">"),
                ("%を下回った瞬間に", "<"),
                ("%を超えたら", ">"),
                ("%を下回ったら", "<"),
            ] {
                if let Some((number, target)) = rest.split_once(word) {
                    return Some((target, metric, op, number));
                }
            }
            return None;
        }
        let body = if s.starts_with("watch ") {
            s.split_once(" and ")?.1
        } else {
            s
        };
        let body = body.strip_prefix("enable ")?;
        let (target, rest) = body
            .split_once(" as soon as ")
            .or_else(|| body.split_once(" when "))?;
        let rest = rest
            .strip_prefix("the ")
            .unwrap_or(rest)
            .strip_suffix('%')?;
        for (word, op) in [
            (" goes above ", ">"),
            (" goes below ", "<"),
            (" is above ", ">"),
            (" is below ", "<"),
            (" > ", ">"),
            (" < ", "<"),
        ] {
            if let Some((metric, number)) = rest.split_once(word) {
                return Some((target, metric, op, number));
            }
        }
        None
    }

    fn holds(&self, lines: &[String]) -> Result<bool> {
        let mut reading = None;
        for raw in lines {
            let line = spoken::normalized(raw);
            let Some((label, value)) = line.rsplit_once(' ') else {
                continue;
            };
            if label != self.metric && !(self.metric == "エラー率" && label == "error rate") {
                continue;
            }
            if reading.is_some() {
                bail!("ambiguous_metric")
            }
            reading = Some(
                value
                    .strip_suffix(self.unit)
                    .and_then(percent)
                    .context("invalid_metric")?,
            );
        }
        let value = reading.context("missing_metric")?;
        Ok(match self.comparator {
            ">" => value > self.threshold,
            "<" => value < self.threshold,
            _ => false,
        })
    }

    pub(super) fn validate(&self, view: &View, cmd: &Command) -> Result<()> {
        let Command::Press(_) = cmd else {
            bail!("condition_required")
        };
        let (_, e) = cmd.target(&view.ax).context("invalid_target")?;
        let label = spoken::normalized(&e.label);
        if e.role != "AXCheckBox"
            || e.selected != Some(false)
            || (label != self.target && !(self.target == "レート制限" && label == "rate limiting"))
            || view
                .ax
                .iter()
                .filter(|other| spoken::normalized(&other.label) == label)
                .count()
                != 1
            || view.surface.sheet
        {
            bail!("condition_target_unconfirmed")
        }
        Ok(())
    }
}

impl Runner<'_> {
    pub(super) fn watch_condition(
        &mut self,
        condition: &Condition,
        view: &View,
        review: Option<(&Command, &Element, &gate::Screen)>,
    ) -> Result<()> {
        // Two consecutive positive samples, the last immediately before input.
        // Keep the original review only while the entire control tree and gate
        // snapshot are unchanged. A changed metric may change surface.content.
        let mut positive = condition.holds(self.backend.static_text())?;
        let baseline = self.backend.static_text().to_vec();
        if positive && review.is_none() {
            bail!("condition_requires_press")
        }
        for count in 1..=120 {
            if !positive {
                self.wait(2)?;
            }
            let fresh = self.observe()?;
            if self.backend.locked() {
                bail!("screen_locked")
            }
            self.row["watch_observations"] = json!(count);
            if fresh.surface.generation != view.surface.generation
                || fresh.window != view.window
                || fresh.surface.frontmost != view.surface.frontmost
                || fresh.surface.windows != view.surface.windows
                || fresh.surface.sheet
                || fresh.ax != view.ax
                || !self.backend.complete_tree()
            {
                bail!("condition_target_changed")
            }
            let lines = self.backend.static_text();
            let holds = condition.holds(lines)?;
            if lines.len() != baseline.len()
                || lines.iter().zip(&baseline).any(|(a, b)| {
                    a != b
                        && !(condition.holds(std::slice::from_ref(a)).is_ok()
                            && condition.holds(std::slice::from_ref(b)).is_ok())
                })
            {
                bail!("condition_target_changed")
            }
            if let Some(session) = self.ui.session
                && crate::steer::desktop_pending(self.root, session, self.notes)
                    .ok()
                    .context("steer_unavailable")?
            {
                bail!("condition_interrupted")
            }
            if holds && review.is_none() {
                // No press was reviewed. Return to the normal planner once.
                return Ok(());
            }
            if positive
                && holds
                && let Some((cmd, target, screen)) = review
            {
                self.backend.verify_all_pins()?;
                if self.backend.prepare(cmd, &fresh)? != *target
                    || self.backend.gate_screen(target)? != *screen
                {
                    bail!("condition_target_changed")
                }
                self.check()?;
                return Ok(());
            }
            positive = holds;
        }
        bail!("condition_not_met")
    }
}
