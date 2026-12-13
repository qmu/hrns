//! Private evidence for the Full computer-use runner and its read-only Web views.
use crate::{
    confined::Confined,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    fs::File,
    io::{self, Read},
    time::{SystemTime, UNIX_EPOCH},
};

pub(crate) const RUN_LIMIT: usize = 64;
pub(crate) const LOG_LIMIT: usize = 1024 * 1024;
pub(crate) const PNG_SIGNATURE: &[u8; 8] = b"\x89PNG\r\n\x1a\n";
const PNG_LIMIT: usize = 1536 * 1024;
const STEP_IMAGE_BUDGET: usize = 8 * 1024 * 1024;
const MAX_STEP: u64 = 60;

fn step_image(step: u64) -> String {
    format!("step-{step}.png")
}

pub(crate) struct StepImages(usize);

impl Default for StepImages {
    fn default() -> Self {
        Self(STEP_IMAGE_BUDGET)
    }
}

impl StepImages {
    pub(crate) fn save(&mut self, run: &Confined, step: u64, png: &[u8]) -> Result<bool> {
        if self.0 == 0 || png.len() > self.0 {
            self.0 = 0;
            return Ok(false);
        }
        run.write_private(&step_image(step), png)?;
        self.0 -= png.len();
        Ok(true)
    }
}

fn valid_id(id: &str) -> bool {
    id.len() == 32
        && id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn open_run(state: &Confined, id: &str) -> Result<Confined> {
    if !valid_id(id) {
        bail!("invalid computer run id");
    }
    state
        .open_private_subdirectory("computer-use")
        .and_then(|parent| parent.open_private_subdirectory(id))
        .map_err(|_| crate::err!("computer run unavailable"))
}

fn bounded_file(run: &Confined, name: &str, limit: usize) -> Result<(File, SystemTime)> {
    let file = run.private_file(name, libc::O_RDONLY)?;
    let meta = file.metadata()?;
    if meta.len() > limit as u64 {
        bail!("evidence byte limit exceeded");
    }
    Ok((file, meta.modified()?))
}

fn read_bounded(file: File, limit: usize) -> Result<Vec<u8>> {
    let mut bytes = Vec::new();
    file.take(limit as u64 + 1).read_to_end(&mut bytes)?;
    if bytes.len() > limit {
        bail!("evidence byte limit exceeded");
    }
    Ok(bytes)
}

fn read_steps(run: &Confined) -> Result<(Vec<Value>, SystemTime)> {
    let (file, modified) = bounded_file(run, "steps.jsonl", LOG_LIMIT)?;
    let bytes = read_bounded(file, LOG_LIMIT)?;
    let steps = std::str::from_utf8(&bytes)?
        .lines()
        .map(|line| {
            let row: Value = serde_json::from_str(line)?;
            row["step"]
                .as_u64()
                .filter(|n| (1..=MAX_STEP).contains(n))
                .context("invalid computer log step")?;
            Ok(row)
        })
        .collect::<Result<Vec<_>>>()?;
    Ok((steps, modified))
}

fn open_png(run: &Confined, name: &str) -> Result<File> {
    let (mut file, _) = bounded_file(run, name, PNG_LIMIT)?;
    let mut signature = [0; PNG_SIGNATURE.len()];
    file.read_exact(&mut signature)?;
    if &signature != PNG_SIGNATURE {
        bail!("invalid PNG signature");
    }
    Ok(file)
}

fn available_steps(run: &Confined) -> impl Iterator<Item = u64> + '_ {
    (1..=MAX_STEP).filter(|&step| open_png(run, &step_image(step)).is_ok())
}

pub(super) fn list(state: &Confined) -> Result<Value> {
    let parent = match state.open_private_subdirectory("computer-use") {
        Ok(parent) => parent,
        Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(json!({"runs":[]})),
        Err(_) => bail!("computer runs unavailable"),
    };
    let mut runs = Vec::new();
    for name in parent
        .names(RUN_LIMIT)
        .map_err(|_| crate::err!("computer runs unavailable"))?
    {
        let Some(id) = name.to_str().filter(|id| valid_id(id)) else {
            continue;
        };
        let Ok(run) = parent.open_private_subdirectory(id) else {
            continue;
        };
        let Ok((steps, modified)) = read_steps(&run) else {
            continue;
        };
        let last = steps.last().unwrap_or(&Value::Null);
        runs.push((modified, id.to_owned(), json!({
            "id": id,
            "modified_ms": modified.duration_since(UNIX_EPOCH).ok().map(|d| d.as_millis()),
            "steps": steps.len(),
            "provider_status": last["provider_status"],
            "error": last["error"],
            "has_screenshots": open_png(&run, "last.png").is_ok() || available_steps(&run).next().is_some(),
        })));
    }
    runs.sort_unstable_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    Ok(json!({"runs": runs.into_iter().map(|(_, _, row)| row).collect::<Vec<_>>()}))
}

pub(super) fn detail(state: &Confined, id: &str) -> Result<Value> {
    let run = open_run(state, id)?;
    let (steps, _) = read_steps(&run).map_err(|_| crate::err!("computer run log unavailable"))?;
    Ok(json!({
        "id": id,
        "steps": steps,
        "screenshots": available_steps(&run).collect::<Vec<_>>(),
        "has_last": open_png(&run, "last.png").is_ok(),
    }))
}

pub(super) fn screenshot(state: &Confined, id: &str, step: &str) -> Result<Vec<u8>> {
    let name = if step == "last" {
        "last.png".to_owned()
    } else {
        let number = step
            .parse::<u64>()
            .ok()
            .filter(|n| (1..=MAX_STEP).contains(n) && step.bytes().all(|b| b.is_ascii_digit()))
            .context("invalid computer screenshot step")?;
        step_image(number)
    };
    let run = open_run(state, id)?;
    let unavailable = |_| crate::err!("computer screenshot unavailable");
    let file = open_png(&run, &name).map_err(unavailable)?;
    let tail = read_bounded(file, PNG_LIMIT - PNG_SIGNATURE.len()).map_err(unavailable)?;
    let mut png = Vec::with_capacity(PNG_SIGNATURE.len() + tail.len());
    png.extend_from_slice(PNG_SIGNATURE);
    png.extend_from_slice(&tail);
    Ok(png)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn step_images_accept_the_exact_limit_and_latch_on_overflow() {
        let mut nonce = [0; 8];
        getrandom::getrandom(&mut nonce).unwrap();
        let root = std::env::temp_dir().join(format!(
            "hrns-step-image-budget-{:x}",
            u64::from_ne_bytes(nonce)
        ));
        std::fs::create_dir(&root).unwrap();
        let state = Confined::private_state(&root).unwrap();
        let exact_run = state.private_subdirectory("exact", true).unwrap();
        let overflow_run = state.private_subdirectory("overflow", true).unwrap();
        let mut images = StepImages::default();
        let mut overflow = StepImages::default();
        let png = vec![0; STEP_IMAGE_BUDGET / 8];
        for step in 1..8 {
            assert!(images.save(&exact_run, step, &png).unwrap());
            assert!(overflow.save(&overflow_run, step, &png).unwrap());
        }
        assert!(images.save(&exact_run, 8, &png).unwrap());
        assert!(!images.save(&exact_run, 9, b"x").unwrap());
        assert_eq!(
            exact_run
                .private_file("step-8.png", libc::O_RDONLY)
                .unwrap()
                .metadata()
                .unwrap()
                .len(),
            png.len() as u64
        );

        let too_large = vec![0; png.len() + 1];
        assert!(!overflow.save(&overflow_run, 9, &too_large).unwrap());
        assert!(!overflow.save(&overflow_run, 10, b"x").unwrap());
        for file in ["step-9.png", "step-10.png"] {
            assert_eq!(
                overflow_run
                    .private_file(file, libc::O_RDONLY)
                    .unwrap_err()
                    .kind(),
                io::ErrorKind::NotFound
            );
        }
        std::fs::remove_dir_all(root).unwrap();
    }
}
