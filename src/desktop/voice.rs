//! Only final recognition results can produce a turn or steer note. Playback,
//! capture and local emergency stop are independent of model responsiveness.
use super::{decider, policy::probability};
use crate::{config::Config, error::Result, provider::Provider};
use serde_json::{Value, json};
use std::time::{Duration, Instant};

#[cfg(target_os = "macos")]
mod native;
pub(crate) mod spool;
#[cfg(target_os = "macos")]
pub(crate) use native::{Session, helper_main};

#[derive(Debug, PartialEq)]
pub(crate) enum Action {
    Start,
    Finish,
    Observe(String),
    Turn(String),
    Steer(String),
    Stop,
}

#[derive(Default, PartialEq)]
enum Phase {
    #[default]
    Waiting,
    Ready,
    Listening,
    Finishing,
}

#[derive(Default)]
struct State {
    open: bool,
    phase: Phase,
    stable: Option<(String, Instant)>,
    observed: bool,
    stop: bool,
}

fn stops(text: &str) -> usize {
    let words = text
        .chars()
        .filter(|c| c.is_alphanumeric())
        .collect::<String>()
        .to_lowercase();
    let mut rest = words.as_str();
    let mut count = 0;
    while let Some(tail) = rest
        .strip_prefix("stop")
        .or_else(|| rest.strip_prefix("止めて"))
        .or_else(|| rest.strip_prefix("やめて"))
        .or_else(|| rest.strip_prefix("とめて"))
    {
        rest = tail;
        count += 1;
    }
    if rest.is_empty() { count } else { 0 }
}

impl State {
    fn ready(&mut self, file: bool) -> Option<Action> {
        self.phase = Phase::Ready;
        if self.open || file {
            self.press()
        } else {
            None
        }
    }

    fn press(&mut self) -> Option<Action> {
        match self.phase {
            Phase::Ready => {
                self.phase = Phase::Listening;
                self.observed = false;
                self.stable = None;
                Some(Action::Start)
            }
            Phase::Listening => {
                self.phase = Phase::Finishing;
                Some(Action::Finish)
            }
            _ => None,
        }
    }

    fn tick(&mut self, now: Instant) -> Option<Action> {
        let (text, at) = self.stable.as_ref()?;
        if !self.observed && now.duration_since(*at) >= Duration::from_millis(600) {
            self.observed = true;
            Some(Action::Observe(text.clone()))
        } else {
            None
        }
    }

    fn transcript(
        &mut self,
        text: &str,
        done: bool,
        desktop: bool,
        now: Instant,
    ) -> Option<Action> {
        if !matches!(self.phase, Phase::Listening | Phase::Finishing) {
            return None;
        }
        let text = text.trim();
        let count = stops(text);
        if count >= 2 || count == 1 && self.stop {
            return Some(Action::Stop);
        }
        if !done {
            if !text.is_empty() && self.stable.as_ref().is_none_or(|(prior, _)| prior != text) {
                self.stable = Some((text.into(), now));
            }
            return None;
        }
        self.phase = Phase::Ready;
        self.stable = None;
        if text.is_empty() {
            return None;
        }
        self.stop = count == 1;
        Some(if desktop {
            Action::Steer(text.into())
        } else {
            Action::Turn(text.into())
        })
    }
}

fn addressed(answers: &Value) -> bool {
    probability(&answers["for_agent"]["noul"]).is_some_and(|p| p >= 0.70)
}

// Called inside the authenticated turn worker, before history or the first
// ordinary model request. Charge this same worker and its session broker.
pub(crate) fn accept(config: &Config, provider: &mut Provider, text: &str) -> Result<bool> {
    if !config.voice_open {
        return Ok(true);
    }
    let state = json!({"mode":"open","note":text,"active_run":false});
    Ok(addressed(&decider::ask(
        config,
        provider,
        &state,
        &decider::steer_questions(),
        &[],
        &mut decider::Call {
            timing: Value::Null,
            run_deadline: None,
        },
        #[cfg(test)]
        |_| {},
    )?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fake_push_to_talk_prefetch_and_turn() {
        let mut s = State::default();
        let now = Instant::now();
        assert_eq!(s.ready(false), None);
        assert_eq!(s.transcript("noise", true, false, now), None);
        assert_eq!(s.press(), Some(Action::Start));
        for (ms, text) in [(0, "Text"), (300, "TextEdit"), (500, "TextEdit")] {
            assert_eq!(
                s.transcript(text, false, false, now + Duration::from_millis(ms)),
                None
            );
        }
        assert_eq!(s.tick(now + Duration::from_millis(899)), None);
        assert_eq!(
            s.tick(now + Duration::from_millis(900)),
            Some(Action::Observe("TextEdit".into()))
        );
        assert_eq!(s.tick(now + Duration::from_secs(2)), None);
        assert_eq!(s.press(), Some(Action::Finish));
        assert_eq!(s.press(), None);
        assert_eq!(
            s.transcript("TextEditを見て", true, false, now),
            Some(Action::Turn("TextEditを見て".into()))
        );
        assert_eq!(s.transcript("late", true, false, now), None);
    }

    #[test]
    fn open_filter_uses_one_granted_chat_request_per_final() {
        let dir = crate::supervisor::scoped::Directory::new().unwrap();
        let path = dir.0.join("fixture.json");
        let reply = |score: f64| {
            let content = json!({"for_agent":{"noul":score},
                "intent":{"choice":"redirect_goal","confidence":1,
                    "probabilities":{"redirect_goal":1,"stop_now":0,"approve_pending":0,"ignore":0}}});
            json!({"role":"assistant","content":content.to_string()})
        };
        std::fs::write(
            &path,
            json!([reply(0.69),reply(0.70),{"role":"assistant","content":"oops"}]).to_string(),
        )
        .unwrap();
        let mut c = Config::default();
        let mut p = Provider::new(
            c.clone(),
            Some(&path),
            #[cfg(feature = "http")]
            &dir.0,
        )
        .unwrap();
        assert!(accept(&c, &mut p, "push to talk").unwrap());
        assert_eq!(p.request_counts(), (0, 0));
        c.voice_open = true;
        assert!(!accept(&c, &mut p, "background").unwrap());
        assert!(accept(&c, &mut p, "directed").unwrap());
        assert!(accept(&c, &mut p, "no decision").is_err());
        assert_eq!(p.request_counts(), (3, 0));
    }

    #[test]
    fn fake_open_mic_filters_and_stops() {
        for (p, keep) in [
            (json!(0.699), false),
            (json!(0.70), true),
            (json!(2), false),
            (Value::Null, false),
        ] {
            assert_eq!(addressed(&json!({"for_agent":{"noul":p}})), keep);
        }
        for stop in ["stop", "止めて"] {
            let mut s = State {
                open: true,
                ..Default::default()
            };
            let now = Instant::now();
            assert_eq!(s.ready(false), Some(Action::Start));
            assert_eq!(s.transcript(stop, false, true, now), None);
            assert_eq!(
                s.transcript(stop, true, true, now),
                Some(Action::Steer(stop.into()))
            );
            assert_eq!(s.press(), Some(Action::Start));
            assert_eq!(s.transcript(stop, false, true, now), Some(Action::Stop));
        }
        for words in ["Stop, stop!", "止めて、止めて。"] {
            let mut s = State::default();
            s.ready(true);
            assert_eq!(
                s.transcript(words, true, false, Instant::now()),
                Some(Action::Stop)
            );
        }
    }
}
