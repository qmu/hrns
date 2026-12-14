//! Bounded conversation views shared by the Full interfaces.
use crate::{
    config::Args,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::{
    io::{self, Read, Seek, SeekFrom},
    os::fd::AsRawFd,
    path::Path,
    process::{Command, Stdio},
    time::{Duration, Instant},
};

pub(crate) fn journal_tail(root: &Path, session: &str) -> Result<Option<Vec<Value>>> {
    let state = crate::confined::Confined::private_state(root)?;
    let mut file = match state.private_file(&format!("{}.jsonl", session), libc::O_RDONLY) {
        Ok(file) => file,
        Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(error.into()),
    };
    let length = file.metadata()?.len();
    let start = length.saturating_sub(2 * 1024 * 1024);
    file.seek(SeekFrom::Start(start))?;
    let mut bytes = Vec::new();
    file.take(2 * 1024 * 1024).read_to_end(&mut bytes)?;
    let start_line = if start == 0 {
        0
    } else {
        bytes
            .iter()
            .position(|byte| *byte == b'\n')
            .map_or(bytes.len(), |index| index + 1)
    };
    let complete_end = bytes
        .iter()
        .rposition(|byte| *byte == b'\n')
        .map_or(0, |index| index + 1);
    if start_line > complete_end {
        return Ok(Some(Vec::new()));
    }
    Ok(Some(
        bytes[start_line..complete_end]
            .split(|byte| *byte == b'\n')
            .filter_map(|line| crate::json_bounds::parse(line).ok())
            .fold(Vec::new(), |mut events: Vec<Value>, event| {
                // A rewind takes the last request and everything after it off the conversation.
                if event["type"] == "rewound" {
                    let proven = event["original_input"].is_string();
                    if let Some(last) = events.iter().rposition(|e| e["type"] == "user"
                        && (!proven || e["original_input"] == event["original_input"]))
                    {
                        events.truncate(last);
                    }
                } else { events.push(event); }
                events
            }),
    ))
}

pub(crate) fn session_usage(args: &Args) -> Result<Option<(u64, u64, bool)>> {
    Ok(usage(
        &journal_tail(&args.root, &args.session)?.unwrap_or_default(),
    ))
}

pub(crate) fn usage(events: &[Value]) -> Option<(u64, u64, bool)> {
    events.iter().rev().find_map(|event| {
        if event["type"] != "assistant" {
            return None;
        }
        Some((
            event["requests"].as_u64()?,
            event["tokens"].as_u64()?,
            event["estimated_total_tokens"] == true,
        ))
    })
}

pub(crate) fn context_remaining(events: &[Value]) -> Option<u64> {
    events.iter().rev().find_map(|event| {
        let meter = &event["context"];
        let bytes = meter["bytes"].as_u64()?;
        let limit = meter["limit"].as_u64().filter(|limit| *limit > 0)?;
        Some(100_u64.saturating_sub(
            ((bytes as u128 * 100 + limit as u128 / 2) / limit as u128).min(100) as u64,
        ))
    })
}

pub(crate) fn plan(root: &Path, session: &str) -> Result<Vec<Value>> {
    let state = crate::storage::Storage::load_snapshot(root, session)?;
    let Some(state) = state else {
        return Ok(Vec::new());
    };
    let Some(plan) = state.get("plan") else {
        return Ok(Vec::new());
    };
    let items = plan.as_array().context("保存済みの作業計画が不正です")?;
    if items.len() > 32 {
        bail!("保存済みの作業計画が上限を超えています");
    }
    items
        .iter()
        .map(|item| {
            let id = item["id"].as_str().context("作業計画の ID が不正です")?;
            let description = item["description"]
                .as_str()
                .context("作業計画の説明が不正です")?;
            let status = item["status"]
                .as_str()
                .context("作業計画の状態が不正です")?;
            if id.len() > 40
                || description.len() > 512
                || !matches!(status, "pending" | "in_progress" | "done" | "blocked")
            {
                bail!("保存済みの作業計画に不正な項目があります");
            }
            let evidence = item["evidence"].as_str().unwrap_or("");
            if evidence.len() > 1024 {
                bail!("作業計画の根拠が上限を超えています");
            }
            Ok(json!({"id":id,"description":description,"status":status,"evidence":evidence}))
        })
        .collect()
}

const OUTPUT_LIMIT: usize = 256 * 1024;

fn git(root: &Path, arguments: &[&str]) -> Result<(Vec<u8>, bool)> {
    git_with_config(root, arguments, &[])
}

fn git_with_config(
    root: &Path,
    arguments: &[&str],
    overrides: &[String],
) -> Result<(Vec<u8>, bool)> {
    let mut child = Command::new("git")
        .args(["--no-pager", "-c", "core.fsmonitor=false"])
        .arg("-C")
        .arg(root)
        .args(overrides)
        .args(arguments)
        .env_remove("GIT_DIR")
        .env_remove("GIT_WORK_TREE")
        .env_remove("GIT_INDEX_FILE")
        .env_remove("GIT_COMMON_DIR")
        .env("GIT_OPTIONAL_LOCKS", "0")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()?;
    let output = child.stdout.take();
    let collected = (|| -> Result<(Vec<u8>, bool)> {
        let mut output = output.context("git output unavailable")?;
        let fd = output.as_raw_fd();
        if unsafe { libc::fcntl(fd, libc::F_SETFL, libc::O_NONBLOCK) } < 0 {
            return Err(io::Error::last_os_error().into());
        }
        let deadline = Instant::now() + Duration::from_secs(2);
        let mut buffer = [0; 8192];
        let mut bytes = Vec::new();
        let mut eof = false;
        loop {
            if Instant::now() >= deadline {
                bail!("git workspace read timed out");
            }
            if !eof {
                match output.read(&mut buffer) {
                    Ok(0) => eof = true,
                    Ok(count) => {
                        let remaining = OUTPUT_LIMIT - bytes.len();
                        bytes.extend_from_slice(&buffer[..count.min(remaining)]);
                        if count > remaining {
                            return Ok((bytes, true));
                        }
                        continue;
                    }
                    Err(error)
                        if matches!(
                            error.kind(),
                            io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted
                        ) => {}
                    Err(error) => return Err(error.into()),
                }
            }
            if eof && let Some(status) = child.try_wait()? {
                if !status.success() {
                    bail!("git workspace unavailable");
                }
                return Ok((bytes, false));
            }
            std::thread::sleep(Duration::from_millis(4));
        }
    })();
    if !matches!(&collected, Ok((_, false))) {
        let _ = child.kill();
        let _ = child.wait();
    }
    collected
}

fn listed_files(root: &Path, cached: bool) -> Result<(Vec<String>, bool)> {
    let mut args = vec![
        "ls-files",
        "-z",
        "--others",
        "--exclude-standard",
        "--",
        ".",
        ":(exclude).hrns",
    ];
    if cached {
        args.insert(2, "--cached");
    }
    let (bytes, truncated) = git(root, &args)?;
    let paths = bytes
        .split_inclusive(|byte| *byte == 0)
        .filter_map(|path| std::str::from_utf8(path.strip_suffix(&[0])?).ok())
        .map(str::to_owned)
        .collect();
    Ok((paths, truncated))
}

pub(crate) fn matching_files(root: &Path, query: &str) -> Vec<String> {
    let query = query.to_lowercase();
    let Ok((mut paths, _)) = listed_files(root, true) else {
        return Vec::new();
    };
    paths.retain(|path| path.to_lowercase().contains(&query));
    paths.sort_by_key(|path| {
        (
            !path
                .rsplit('/')
                .next()
                .unwrap_or(path)
                .to_lowercase()
                .starts_with(&query),
            path.len(),
        )
    });
    paths.dedup();
    paths
}

pub(crate) fn web_files(root: &Path, query: &str) -> Result<Vec<String>> {
    if query.len() > 512
        || query.starts_with('/')
        || query.split('/').any(|part| part == "..")
        || query.contains(char::is_control)
    {
        bail!("invalid file query");
    }
    let root = root.canonicalize()?;
    Ok(matching_files(&root, query)
        .into_iter()
        .filter(|path| {
            root.join(path)
                .canonicalize()
                .is_ok_and(|path| path.starts_with(&root))
        })
        .take(50)
        .collect())
}

fn disabled_clean_filters(root: &Path) -> Result<Vec<String>> {
    // Worktree comparison can invoke filter drivers even with textconv and external diff off.
    let (keys, truncated) = git(root, &["config", "--null", "--name-only", "--list"])?;
    if truncated {
        bail!("git configuration exceeds the read limit");
    }
    let mut drivers = std::collections::BTreeSet::new();
    for key in keys
        .split(|byte| *byte == 0)
        .filter_map(|key| std::str::from_utf8(key).ok())
    {
        let Some((driver, setting)) = key
            .strip_prefix("filter.")
            .and_then(|key| key.rsplit_once('.'))
        else {
            continue;
        };
        if matches!(setting, "clean" | "smudge" | "process" | "required") {
            if driver.len() > 256 || driver.contains(['=', '\n', '\r']) {
                bail!("unsupported git filter name");
            }
            drivers.insert(driver);
            if drivers.len() > 128 {
                bail!("too many git filters");
            }
        }
    }
    let mut overrides = Vec::new();
    for driver in drivers {
        for setting in ["clean=", "smudge=", "process=", "required=false"] {
            overrides.push("-c".to_owned());
            overrides.push(format!("filter.{driver}.{setting}"));
        }
    }
    Ok(overrides)
}

pub(crate) fn diff(root: &Path) -> Result<Value> {
    let overrides = disabled_clean_filters(root)?;
    let (bytes, truncated) = git_with_config(
        root,
        &[
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--relative",
            "--ignore-submodules=all",
            "HEAD",
            "--",
            ".",
            ":(exclude).hrns",
        ],
        &overrides,
    )?;
    let (files, files_truncated) = listed_files(root, false)?;
    let remaining = OUTPUT_LIMIT.saturating_sub(bytes.len());
    let mut used = 0;
    let untracked: Vec<_> = files
        .iter()
        .take_while(|path| {
            used += path.len() + 1;
            used <= remaining
        })
        .collect();
    Ok(
        json!({"diff":String::from_utf8_lossy(&bytes),"untracked":untracked,
        "truncated":truncated || files_truncated || untracked.len() != files.len()}),
    )
}

pub(crate) fn recall(root: &Path, session: &str, previous: Option<&str>) -> Result<Vec<String>> {
    let mut prompts = std::collections::VecDeque::new();
    for name in previous
        .into_iter()
        .filter(|name| *name != session)
        .chain([session])
    {
        let entries = match journal_tail(root, name)? {
            Some(events) => events
                .into_iter()
                .filter_map(|event| {
                    (event["type"] == "user")
                        .then(|| crate::turn_input::original_event(&event).to_owned())
                })
                .collect::<Vec<_>>(),
            None => crate::storage::Storage::load_snapshot(root, name)?
                .iter()
                .flat_map(|state| state["messages"].as_array().into_iter().flatten())
                .filter(|message| message["role"] == "user")
                .map(|message| crate::turn_input::original_message(message).to_owned())
                .collect(),
        };
        for text in entries {
            if text.trim().is_empty() || text.len() > 16384 || prompts.back() == Some(&text) {
                continue;
            }
            if prompts.len() == 200 {
                prompts.pop_front();
            }
            prompts.push_back(text);
        }
    }
    Ok(prompts.into())
}

pub(crate) fn tools(root: &Path, session: &str) -> Result<Vec<Value>> {
    let mut tools: Vec<_> = journal_tail(root, session)?
        .into_iter()
        .flatten()
        .rev()
        .filter(|event| event["type"] == "tool_end")
        .take(100)
        .collect();
    tools.reverse();
    Ok(tools)
}

fn export_name(session: &str, path: &str) -> String {
    if path.is_empty() {
        format!("hrns-{session}.txt")
    } else {
        path.to_owned()
    }
}

pub(crate) fn export(root: &Path, session: &str, path: &str, body: &str) -> Result<String> {
    let path = export_name(session, path);
    crate::confined::Confined::open(root)?.write(&path, body.as_bytes())?;
    Ok(path)
}

pub(crate) fn export_terminal(
    root: &Path,
    session: &str,
    path: &str,
    body: &str,
) -> Result<std::path::PathBuf> {
    let path = root.join(export_name(session, path));
    std::fs::write(&path, body)?;
    Ok(path)
}

pub(crate) fn report_text(event: &Value) -> Option<&str> {
    event["message"]["content"]
        .as_str()
        .or_else(|| event["text"].as_str())
}

pub(crate) fn report(root: &Path, session: &str) -> Result<Option<String>> {
    Ok(journal_tail(root, session)?
        .into_iter()
        .flatten()
        .rev()
        .find_map(|event| {
            (event["type"] == "assistant")
                .then(|| report_text(&event).map(str::to_owned))
                .flatten()
        }))
}

#[derive(serde::Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub(crate) enum MemoryPage {
    Text {
        mode: String,
        id: String,
        offset: u64,
        query: Option<String>,
        page: Value,
    },
    Map {
        node: Option<String>,
        offset: usize,
        page: Value,
        projection: Option<Value>,
    },
}

pub(crate) fn memory(root: &Path, session: &str, command: &str) -> Result<MemoryPage> {
    let args: Vec<_> = command.split_whitespace().collect();
    if matches!(
        args.get(1),
        Some(&"source") | Some(&"summary") | Some(&"search")
    ) {
        let searching = args[1] == "search";
        if searching && args.len() < 5 {
            bail!("/memory search SOURCE_ID OFFSET QUERY");
        }
        if !searching && !(3..=4).contains(&args.len()) {
            bail!("/memory source|summary ID [OFFSET]");
        }
        let query = if searching {
            let mut rest = command;
            for _ in 0..4 {
                rest = rest
                    .trim_start()
                    .split_once(char::is_whitespace)
                    .map(|(_, tail)| tail)
                    .unwrap_or("");
            }
            Some(rest.trim())
        } else {
            None
        };
        let offset = args
            .get(3)
            .map(|s| s.parse::<u64>())
            .transpose()
            .context("原文offsetが不正です")?
            .unwrap_or(0);
        let is_summary = args[1] == "summary";
        let page = if is_summary {
            crate::storage::Storage::history_summary_snapshot(root, session, args[2], offset)?
        } else {
            crate::storage::Storage::history_source_snapshot(root, session, args[2], offset, query)?
        };
        return Ok(MemoryPage::Text {
            mode: args[1].to_owned(),
            id: args[2].to_owned(),
            offset,
            query: query.map(str::to_owned),
            page,
        });
    }
    if args.len() > 4 {
        bail!("/memory [NODE_ID|-] [OFFSET] [GENERATION]");
    }
    let node = args.get(1).filter(|id| **id != "-").copied();
    let offset = args
        .get(2)
        .map(|s| s.parse::<usize>())
        .transpose()
        .context("地図offsetが不正です")?
        .unwrap_or(0);
    if offset > 0 && args.get(3).is_none() {
        bail!("地図の続きには表示された世代IDが必要です");
    }
    let page = crate::storage::Storage::history_map_snapshot(root, session, node, offset)?;
    if args
        .get(3)
        .is_some_and(|expected| page["generation"].as_str() != Some(*expected))
    {
        bail!("記憶の地図が更新されました。offset 0から開き直してください");
    }

    let projection = crate::storage::Storage::load_snapshot(root, session)?
        .and_then(|state| state.get("history_projection").cloned());
    Ok(MemoryPage::Map {
        node: node.map(str::to_owned),
        offset,
        page,
        projection,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bounded_views_keep_exact_usage_and_refuse_outside_exports() {
        let root = crate::supervisor::scoped::Directory::new().unwrap();
        let storage = crate::storage::Storage::open(&root.0).unwrap();
        storage
            .append("main", &json!({"type":"user","text":"first","original_input":"first"}))
            .unwrap();
        storage
            .append("main", &json!({"type":"user","text":"second","original_input":"second"}))
            .unwrap();
        storage.append("main", &json!({"type":"assistant","requests":3,"tokens":42,
            "estimated_total_tokens":true,"message":{"content":"reply"},"context":{"bytes":10,"limit":40}})).unwrap();
        let events = journal_tail(&root.0, "main").unwrap().unwrap();
        assert_eq!(usage(&events), Some((3, 42, true)));
        assert_eq!(context_remaining(&events), Some(75));
        assert_eq!(recall(&root.0, "main", None).unwrap(), ["first", "second"]);
        assert_eq!(report(&root.0, "main").unwrap().as_deref(), Some("reply"));
        assert!(export(&root.0, "main", "../outside.txt", "no").is_err());
        assert!(web_files(&root.0, "../outside").is_err());
        assert_eq!(
            export(&root.0, "main", "", "reply").unwrap(),
            "hrns-main.txt"
        );
        assert_eq!(
            std::fs::read_to_string(root.0.join("hrns-main.txt")).unwrap(),
            "reply"
        );
    }
}

pub(super) const SKILLS_DISABLED: &str = "この実行ではスキルが無効です。";
pub(crate) const SKILLS_PER_PAGE: usize = 40;

pub(super) fn skill_snapshot(args: &Args) -> Result<Option<Value>> {
    match crate::storage::Storage::load_snapshot(&args.root, &args.session) {
        Err(error) if error.downcast_ref::<std::io::Error>()
            .is_some_and(|error| error.kind() == std::io::ErrorKind::NotFound) => Ok(None),
        result => result,
    }
}

pub(super) fn skills(
    discovery: Option<&crate::skills::Discovery>, args: &Args, page: usize,
) -> Result<Value> {
    let Some(discovery) = discovery else {
        return Ok(json!({"enabled":false,"reason":SKILLS_DISABLED,"session":args.session,
            "page":1,"pages":1,"roots":[],"skills":[],"diagnostics":[]}));
    };
    let state = skill_snapshot(args)?;
    let mut view = discovery.view(state.as_ref());
    let pages = discovery.skills.len().div_ceil(SKILLS_PER_PAGE).max(1);
    let page = page.clamp(1, pages);
    if let Some(rows) = view["skills"].as_array_mut() {
        let start = (page - 1) * SKILLS_PER_PAGE;
        rows.drain(..start);
        rows.truncate(SKILLS_PER_PAGE);
    }
    view["session"] = json!(args.session);
    view["page"] = json!(page);
    view["pages"] = json!(pages);
    Ok(view)
}
