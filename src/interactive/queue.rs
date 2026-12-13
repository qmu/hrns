//! Shared queue command parsing and submission.
use crate::{
    config::{Args, Config},
    daemon::WebQueue,
    error::{Context, Result},
};
use serde_json::{Value, json};
use std::time::{SystemTime, UNIX_EPOCH};

pub(crate) fn queue_submission_ready(
    args: &Args,
    config: &Config,
    queue: &crate::daemon::WebQueue,
) -> Result<()> {
    if args.read_only || !args.allow_exec {
        crate::bail!("queued execution requires workspace writes and command execution");
    }
    let expected = crate::daemon::policy_identity(args, config)?;
    let status = queue.status()?;
    if status["owner_active"] == true && !crate::terminal::queue_parent_ready(&status, &expected)? {
        bail!("queue parent is not ready; inspect /jobs");
    }
    Ok(())
}

fn queue_duration(value: &str) -> Result<u64> {
    if !value.is_ascii() || value.len() < 2 {
        bail!("待機時間は 1s、10m、2h、7d 形式で指定してください");
    }
    let (number, unit) = value.split_at(value.len() - 1);
    let amount = number
        .parse::<u64>()
        .ok()
        .filter(|value| *value > 0)
        .context("待機時間は 1s、10m、2h、7d 形式で指定してください")?;
    let factor = match unit {
        "s" => 1,
        "m" => 60,
        "h" => 3600,
        "d" => 86400,
        _ => bail!("待機時間は 1s、10m、2h、7d 形式で指定してください"),
    };
    let seconds = amount
        .checked_mul(factor)
        .context("待機時間が大きすぎます")?;
    if seconds > 30 * 86400 {
        bail!("待機時間は 30 日以内にしてください");
    }
    Ok(seconds)
}

pub(crate) fn queue_command_parts(
    command: &str,
) -> Result<(Option<String>, Option<u64>, &str, Option<Value>)> {
    let mut rest = command
        .strip_prefix("/queue ")
        .context("invalid queue command")?;
    let mut id = None;
    let mut delay = None;
    let mut goal = false;
    let mut limits = serde_json::Map::new();
    loop {
        if let Some(tail) = rest.strip_prefix("--goal ") {
            if goal {
                bail!("--goal は一度だけ指定できます");
            }
            goal = true;
            rest = tail.trim_start();
        } else if let Some((flag, tail)) = [
            ("--requests ", "max_requests"),
            ("--tokens ", "token_threshold"),
            ("--iterations ", "max_iterations"),
            ("--for ", "deadline"),
            ("--slice ", "iteration_seconds"),
        ]
        .into_iter()
        .find_map(|(prefix, key)| rest.strip_prefix(prefix).map(|tail| (key, tail)))
        {
            if limits.contains_key(flag) {
                bail!("goal 上限はそれぞれ一度だけ指定できます");
            }
            let (value, next) = tail
                .split_once(' ')
                .context("goal 上限の後に作業内容を指定してください")?;
            let amount = if matches!(flag, "deadline" | "iteration_seconds") {
                queue_duration(value)?
            } else {
                value
                    .parse::<u64>()
                    .context("goal 上限は正の整数で指定してください")?
            };
            limits.insert(flag.to_owned(), json!(amount));
            rest = next.trim_start();
        } else if let Some(tail) = rest.strip_prefix("--id ") {
            if id.is_some() {
                bail!("--id は一度だけ指定できます");
            }
            let (value, next) = tail
                .split_once(' ')
                .context("使用法: /queue [--id NAME] [--in 10m] 作業内容")?;
            if value.is_empty() {
                bail!("ジョブ名が空です");
            }
            id = Some(value.to_owned());
            rest = next.trim_start();
        } else if let Some(tail) = rest.strip_prefix("--in ") {
            if delay.is_some() {
                bail!("--in は一度だけ指定できます");
            }
            let (value, next) = tail
                .split_once(' ')
                .context("使用法: /queue [--id NAME] [--in 10m] 作業内容")?;
            let seconds = queue_duration(value)?;
            delay = Some(seconds);
            rest = next.trim_start();
        } else if let Some(tail) = rest.strip_prefix("-- ") {
            rest = tail;
            break;
        } else {
            break;
        }
    }
    if rest.trim().is_empty() {
        bail!("使用法: /queue [--id NAME] [--in 10m] 作業内容");
    }
    let goal = if goal {
        if limits.len() != 5 {
            bail!(
                "--goal には --requests N --tokens N --iterations N --for 14d --slice 5m が必要です"
            );
        }
        let horizon = limits["deadline"].as_u64().unwrap();
        if horizon <= 30
            || delay.is_some_and(|delay| delay.saturating_add(30) >= horizon)
            || !(31..=3600).contains(&limits["iteration_seconds"].as_u64().unwrap())
            || !(1..=4096).contains(&limits["max_iterations"].as_u64().unwrap())
            || !(1..=1_000_000).contains(&limits["max_requests"].as_u64().unwrap())
            || !(1..=1_000_000_000).contains(&limits["token_threshold"].as_u64().unwrap())
        {
            bail!("goal 上限が範囲外です。期限は開始予定より30秒超先、slice は31〜3600秒です");
        }
        let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs();
        limits.insert(
            "deadline".into(),
            json!(
                now.checked_add(horizon)
                    .context("goal 期限の計算が上限を超えました")?
            ),
        );
        Some(Value::Object(limits))
    } else {
        if !limits.is_empty() {
            bail!("goal 上限には --goal が必要です");
        }
        None
    };
    Ok((id, delay, rest, goal))
}

pub(crate) fn enqueue(
    command: &str,
    args: &Args,
    config: &Config,
    queue: Option<&WebQueue>,
) -> Result<(String, String)> {
    let (explicit_id, delay, prompt, goal) = queue_command_parts(command)?;
    let Some(queue) = queue else {
        bail!("ジョブキューは未接続です。--queue DIR で起動してください。");
    };
    if let Err(error) = queue_submission_ready(args, config, queue) {
        let action = if args.queue_autostart {
            "起動"
        } else {
            "確認"
        };
        bail!("ジョブキューを{action}できませんでした: {error}");
    }
    let id = explicit_id.unwrap_or_else(|| {
        format!(
            "tui-{}-{}",
            std::process::id(),
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map_or(0, |time| time.as_micros())
        )
    });
    let due = match delay {
        Some(seconds) => match SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .ok()
            .and_then(|time| time.as_secs().checked_add(seconds))
        {
            Some(due) => Some(due),
            None => bail!("実行予定時刻を計算できませんでした"),
        },
        None => None,
    };
    let mut job = json!({"id":id,"prompt":prompt});
    if let Some(goal) = goal {
        job["goal"] = goal;
    }
    if let Some(due) = due {
        job["not_before"] = json!(due);
    }
    let result = crate::daemon::policy_identity(args, config)
        .and_then(|expected| queue.enqueue_for_policy(&job, &expected));
    result.map_err(|error| crate::err!("ジョブを投入できませんでした: {error}"))?;
    let message = format!(
        "ジョブ {id} を{}。/jobs で状態を確認できます。",
        if delay.is_some() {
            "予約しました"
        } else {
            "投入しました"
        }
    );
    Ok((id, message))
}

pub(crate) fn note(command: &str, queue: Option<&WebQueue>) -> Result<String> {
    let rest = command
        .strip_prefix("/queue-note ")
        .context("使用法: /queue-note JOB 追加情報")?;
    let (key, text) = rest
        .split_once(' ')
        .context("使用法: /queue-note JOB 追加情報")?;
    let queue = queue.context("ジョブキューは未接続です")?;
    let id = format!(
        "note-{}-{}",
        std::process::id(),
        SystemTime::now().duration_since(UNIX_EPOCH)?.as_micros()
    );
    queue.note(key, &json!({"id":id,"text":text}))?;
    Ok(format!(
        "goal {key} に追加情報 {id} を保存しました。/job {key} で状態を確認できます。"
    ))
}

pub(crate) fn job_path<'a>(rest: &'a str, kind: &str) -> Result<(String, &'a str)> {
    if let Some(explicit) = rest.strip_prefix("--id ") {
        return Ok(explicit
            .split_once(' ')
            .map_or((String::new(), ""), |(id, path)| {
                (id.to_owned(), path.trim())
            }));
    }
    Ok((
        format!(
            "tui-{kind}-{}-{}",
            std::process::id(),
            SystemTime::now().duration_since(UNIX_EPOCH)?.as_micros()
        ),
        rest,
    ))
}

pub(crate) fn enqueue_harness(
    args: &Args,
    config: &Config,
    queue: &WebQueue,
    id: &str,
    path: &str,
) -> Result<Value> {
    queue_submission_ready(args, config, queue)?;
    let root = crate::confined::Confined::open(&args.root)?;
    crate::harness_queue::enqueue(&root, path, id, args, config, queue)
}

pub(crate) fn enqueue_pipeline(
    args: &Args,
    config: &Config,
    queue: &WebQueue,
    id: &str,
    path: &str,
) -> Result<(u16, Value)> {
    queue_submission_ready(args, config, queue)?;
    let root = crate::confined::Confined::open(&args.root)?;
    let repair_job = path.strip_prefix("--repair ");
    let (source, sha) = if let Some(job_id) = repair_job {
        recorded_repair_plan(queue, job_id)?
    } else {
        let current = crate::web_pipeline::read(&root, path, args, config)?;
        (
            path.to_owned(),
            current["sha256"]
                .as_str()
                .context("pipeline hash missing")?
                .to_owned(),
        )
    };
    let mut request = json!({"id":id,"path":source,"sha256":sha});
    if let Some(job_id) = repair_job {
        request["repair_job"] = json!(job_id);
    }
    crate::web_pipeline::enqueue(&root, &request, args, config, queue)
}

pub(crate) fn resume_pipeline(
    args: &Args,
    config: &Config,
    queue: &crate::daemon::WebQueue,
    report: &str,
    id: &str,
    displayed_sha: Option<&str>,
) -> Result<(u16, Value)> {
    queue_submission_ready(args, config, queue)?;
    let root = crate::confined::Confined::open(&args.root)?;
    let preview = crate::web_pipeline::report_preview(&root, report)?;
    let sha = preview["sha256"]
        .as_str()
        .context("pipeline report hash missing")?;
    if displayed_sha.is_some_and(|expected| expected != sha) {
        return Ok((
            409,
            json!({"error":"表示後にレポートが変わりました。再表示してから読み戻してください"}),
        ));
    }
    crate::web_pipeline::enqueue_resume(
        &root,
        &json!({"report":report,"id":id,"sha256":sha}),
        args,
        config,
        queue,
    )
}

pub(crate) fn recorded_repair_plan(
    queue: &crate::daemon::WebQueue,
    job_id: &str,
) -> Result<(String, String)> {
    let job = queue.result(job_id)?;
    if job["repair_suffix_may_have_started"] != false {
        bail!("修復後半の未開始を確認できません。/job で保存された報告と効果を確認してください");
    }
    if job["repair_followups"]
        .as_array()
        .is_some_and(|rows| !rows.is_empty())
    {
        bail!("修復の後続ジョブは投入済みです。/job で結果と効果を確認してください");
    }
    let plan = job["repair_plans"]
        .as_array()
        .and_then(|plans| plans.last())
        .context("ジョブに記録された修復計画がありません")?;
    let path = plan["path"]
        .as_str()
        .context("修復計画のパスがありません")?;
    let sha = plan["sha256"]
        .as_str()
        .context("修復計画のハッシュがありません")?;
    Ok((path.to_owned(), sha.to_owned()))
}

pub(crate) fn load_pipeline_report(root: &std::path::Path, path: &str) -> Result<(Vec<u8>, Value)> {
    let confined = crate::confined::Confined::open(root)?;
    let bytes = confined.read_bytes(path, 1024 * 1024)?;
    let report: Value = crate::json_bounds::parse(&bytes)?;
    if report["kind"] != "native_pipeline_v1" {
        bail!("保存済みファイルはパイプラインレポートではありません");
    }
    let steps = report["steps"]
        .as_array()
        .context("パイプラインの工程がありません")?;
    if steps.len() > 64 {
        bail!("パイプラインの工程数が上限を超えました");
    }
    Ok((bytes, report))
}

pub(crate) fn pipeline_report_view(root: &std::path::Path, path: &str) -> Result<Value> {
    let (_, report) = load_pipeline_report(root, path)?;
    let rows: Vec<_> = report["steps"].as_array().into_iter().flatten().map(|step| {
        let receipt = &step["model_receipt"];
        json!({"id":step["id"],"status":step["status"],"model":step["deployment"]["requested_model"]
            .as_str().or_else(||step["requested"]["model"].as_str()),"requests":receipt["requests"],
            "tokens":receipt["tokens"],"estimated":receipt["estimated"]})
    }).collect();
    Ok(json!({"path":path,"id":report["id"],"status":report["status"],"steps":rows}))
}
