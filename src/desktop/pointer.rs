//! One time curve for both the overlay and tagged Quartz motion.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, Default, PartialEq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub(crate) enum PointerSpeed {
    Slow,
    #[default]
    Normal,
    Fast,
    Instant,
}

pub(crate) const DEFAULT_FEEDBACK_MS: u64 = 250;

#[cfg(any(target_os = "macos", test))]
impl PointerSpeed {
    pub(super) fn adjust(self, faster: bool) -> Self {
        use PointerSpeed::*;
        match (self, faster) {
            (Slow, false) | (Normal, false) => Slow,
            (Slow, true) | (Fast, false) => Normal,
            (Normal, true) | (Instant, false) => Fast,
            (Fast, true) | (Instant, true) => Instant,
        }
    }

    pub(super) fn duration(self, from: [f64; 2], to: [f64; 2]) -> std::time::Duration {
        let distance = (to[0] - from[0]).hypot(to[1] - from[1]);
        if distance == 0. {
            return std::time::Duration::ZERO;
        }
        let ms = match self {
            Self::Slow => 600.,
            Self::Normal => 350.,
            Self::Fast => 150.,
            Self::Instant => 0.,
        };
        let scale = (distance / 500.).sqrt().clamp(0.5, 1.5);
        std::time::Duration::from_millis((ms * scale).round() as u64)
    }
}

#[cfg(any(target_os = "macos", test))]
pub(super) fn interpolate(from: [f64; 2], to: [f64; 2], t: f64) -> [f64; 2] {
    let u = t * t * (3. - 2. * t);
    std::array::from_fn(|i| from[i] + (to[i] - from[i]) * u)
}

#[test]
fn distance_scaled_capped_glide() {
    use PointerSpeed::*;
    for (speed, ms) in [(Slow, 600), (Normal, 350), (Fast, 150), (Instant, 0)] {
        let duration = |p| speed.duration([0., 0.], p).as_millis();
        assert_eq!(duration([0., 0.]), 0);
        assert_eq!(duration([1., 1.]), ms / 2);
        assert_eq!(duration([300., 400.]), ms);
        assert_eq!(duration([8000., 8000.]), ms * 3 / 2);
    }
    let p = |t| interpolate([0., 0.], [100., -100.], t);
    assert_eq!(p(0.), [0., 0.]);
    assert!(p(0.25)[0] < 25.);
    assert_eq!(p(0.5), [50., -50.]);
    assert!(p(0.75)[0] > 75.);
    assert_eq!(p(1.), [100., -100.]);
}
