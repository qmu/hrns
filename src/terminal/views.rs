//! Overlay views: sessions, jobs, job details, file pager and tool history.
use super::*;

pub(super) struct SessionView {
    pub(super) names: Vec<String>,
    pub(super) selected: usize,
}

pub(super) struct JobsView {
    pub(super) rows: Vec<(String, String, bool)>,
    pub(super) selected: usize,
    pub(super) owner_active: bool,
    pub(super) owner_lease_active: bool,
    pub(super) owner_node_id: Option<String>,
    pub(super) owner_generation: Option<u64>,
    pub(super) archived_jobs: u64,
    pub(super) request_budget: Value,
    pub(super) token_budget: Value,
    pub(super) usage_totals: Value,
    pub(super) owner_absent_running_jobs: u64,
}

pub(super) fn job_status(job: &Value) -> String {
    let status = job["status"].as_str().unwrap_or("unknown");
    let repair_plan=job["repair_plans"].as_array().is_some_and(|plans|!plans.is_empty());
    let outcome = if let Some(value) = job["repair_chain_outcome"].as_str() {
        Some(("repair", value))
    } else if let Some(value) = job["harness_outcome"].as_str() {
        Some(("harness", value))
    } else {
        job["pipeline_outcome"].as_str().map(|value| ("pipeline", value))
            .or_else(||job["agent_outcome"].as_str().map(|value|("agent",value)))
    };
    let base=if status == "unknown" {
        "unknown · 効果不明".to_owned()
    } else { match outcome {
        Some(("harness", value)) => {
            let acceptance=match job["harness_accepted"].as_bool() {
                Some(true)=>" · accepted",
                Some(false)=>" · not accepted",
                None=>"",
            };
            let deployment=job["harness_deployment_outcome"].as_str()
                .map(|value|format!(" · deployment {value}"))
                .unwrap_or_default();
            format!("{status} · harness {value}{acceptance}{deployment}")
        }
        Some((kind, value)) => format!("{status} · {kind} {value}"),
        None => status.to_owned(),
    }};
    let base=if let Some(state)=job["goal_progress"]["status"].as_str() {
        let label=match state {"claimed_completed"=>"完了申告・未検証","active"=>"継続中","waiting"=>"待機中",
            "blocked"=>"阻害あり","stopped"=>"上限・取消で停止","unknown"=>"効果・消費不明",_=>"状態不明"};
        format!("{base} · goal {label} · {}回",job["goal_progress"]["iterations"].as_u64().unwrap_or(0))
    } else {base};
    let base = if status == "queued" && let Some(due)=job["not_before"].as_u64() {
        let now=SystemTime::now().duration_since(UNIX_EPOCH).map_or(0,|time|time.as_secs());
        let remaining=due.saturating_sub(now);
        if remaining>0 {
            let (amount,unit)=if remaining>=86400 {(remaining.div_ceil(86400),"日")}
                else if remaining>=3600 {(remaining.div_ceil(3600),"時間")}
                else if remaining>=60 {(remaining.div_ceil(60),"分")}
                else {(remaining,"秒")};
            format!("{base} · 予約（約{amount}{unit}後）")
        } else {base}
    } else {base};
    let base = if job["waiting_for_parent_policy"] == true {
        format!("{base} · 実行親の設定待ち")
    } else { base };
    let repair_may_have_started=job["repair_suffix_may_have_started"].as_bool()
        .unwrap_or_else(||crate::daemon::repair_suffix_may_have_started(job));
    if repair_plan && repair_may_have_started
        && job["repair_suffix_report"].is_null() {
        format!("{base} · 修復後半の効果不明")
    } else if job["repair_followups"].as_array().is_some_and(|rows|!rows.is_empty()) {
        format!("{base} · 修復後続ジョブあり")
    } else if repair_plan && !repair_may_have_started {
        format!("{base} · 修復計画あり")
    } else {base}
}

pub(super) fn job_usage_badge(job: &Value) -> String {
    let Some(tokens) = job["usage"]["tokens"].as_u64() else { return String::new(); };
    let qualifier = match (job["usage"]["estimated"] == true,
        job["usage"]["usage_complete"] == true) {
        (false, true) => "",
        (true, true) => "（推定）",
        (false, false) => "（一部未計上）",
        (true, false) => "（推定・一部未計上）",
    };
    format!(" · {tokens} tokens{qualifier}")
}
pub(super) fn repair_effects_notice(reason: &str) -> &'static str {
    match reason {
        "stopped_image" | "stopped_deployment" | "target" => "失敗段階の隔離実行環境を確認できません",
        "stopped_receipts" | "stopped_command" => "失敗段階の実行記録または後始末を確認できません",
        "stopped_publication" => "失敗段階の公開済み成果を除外できません",
        "training_image" | "training_deployment" | "training_receipts"
        | "training_publication" | "training_command" | "training_state" | "training_result" =>
            "修復訓練の隔離実行または結果を確認できません",
        _ => "修復後半の自動実行に必要な効果の証拠がありません",
    }
}

pub(super) fn job_notice(id: &str, result: &Value) -> String {
    let status = job_status(result);
    let detail = result["error"].as_str().or_else(|| result["reason"].as_str())
        .map(|message| format!(" · {}", clip(&safe(message).replace('\n', " "), 160)))
        .unwrap_or_default();
    format!("ジョブ {id}: {status}{detail}。/jobs で結果を確認できます。")
}

pub(super) fn running_job_notice(id: &str, row: &Value, owner_active: bool,
    seen: &mut BTreeSet<String>) -> Option<String> {
    if row["status"] != "running" || !owner_active || !seen.insert(id.to_owned()) {
        return None;
    }
    Some(format!("ジョブ {id}: 常駐親が実行を開始しました。/jobs で状態を確認できます。"))
}

pub(super) struct DetailView {
    pub(super) title: String,
    pub(super) status: String,
    pub(super) lines: Vec<String>,
    pub(super) scroll: usize,
    pub(super) file: Option<FilePager>,
    pub(super) file_query: Option<(String, bool)>,
    pub(super) job_id: Option<String>,
    pub(super) pipeline_report: Option<String>,
    pub(super) resume_report: Option<(String, String)>,
    pub(super) return_detail: Option<Box<DetailView>>,
}

#[derive(Clone)]
pub(super) struct FilePager {
    pub(super) root: PathBuf,
    pub(super) path: String,
    pub(super) pages: Vec<(u64, usize)>,
    pub(super) current: usize,
    pub(super) next: Option<(u64, usize)>,
    pub(super) last_find: Option<(String, u64)>,
}

impl DetailView {
    pub(super) fn open_pipeline_summary(&mut self, root: &Path) {
        let Some(path) = self.pipeline_report.as_deref() else {
            self.status = "保存済みパイプラインレポートはありません".into();
            return;
        };
        match pipeline_summary(root, path) {
            Ok(mut summary) => {
                std::mem::swap(self, &mut summary);
                self.return_detail = Some(Box::new(summary));
            }
            Err(error) => self.status = format!("工程を読めません: {}", clip(&safe(&error.to_string()), 180)),
        }
    }

    pub(super) fn open_report(&mut self, root: &Path) {
        let Some(path) = self.pipeline_report.as_deref() else {
            self.status = "保存済みパイプラインレポートはありません".into();
            return;
        };
        match open_local_file(root, path) {
            Ok(mut file) => {
                std::mem::swap(self, &mut file);
                self.return_detail = Some(Box::new(file));
            }
            Err(error) => self.status = format!("レポートを開けません: {}", clip(&safe(&error.to_string()), 180)),
        }
    }

    pub(super) fn new(title: String, status: String, response: &str) -> Self {
        let mut chars = response.chars().take(8193).collect::<String>();
        if chars.chars().count() > 8192 {
            chars.pop();
            chars.push_str("\n[表示は 8192 文字で打ち切りました]");
        }
        let preview = safe(&chars);
        let lines = preview.lines().map(|line| line.chars().take(4096).collect()).take(512).collect();
        Self { title, status, lines, scroll: 0, file: None, file_query: None, job_id: None, pipeline_report: None, resume_report: None, return_detail: None }
    }

    pub(super) fn approvals(data: &Value) -> Self {
        let mut view = Self::new("承認".into(), "Esc で閉じる · /approvals revoke RECORD_ID で取り消し".into(), "");
        for row in data["records"].as_array().into_iter().flatten() {
            view.lines.push(safe(row["summary"]["title"].as_str().unwrap_or_default()));
            view.lines.push(format!("  {} · {} · {}", row["record_id"].as_str().unwrap_or_default(),
                row["scope"]["kind"].as_str().unwrap_or_default(), row["binding_sha256"].as_str().unwrap_or_default()));
        }
        if view.lines.is_empty() { view.lines.push("有効な承認はありません".into()); }
        view
    }

    pub(super) fn mcp(data: &Value) -> Self {
        let string = |value: &Value| value.as_str().unwrap_or("未取得").to_owned();
        let number = |value: &Value| value.as_u64().map_or("不明".into(), |n| n.to_string());
        let bytes = &data["bytes"];
        let mut lines = vec![format!("モード {} · 設定 {} · 自動のしきい値 {} 件 / {} B",
            string(&data["mode"]), string(&data["policy"]), data["threshold"]["tools"], data["threshold"]["bytes"]),
            format!("初回の節約 {} B（{} %） · 全件即時 {} B · 送信 {} B（定義 {} B、案内 {} B）",
                number(&bytes["saved_bytes"]), number(&bytes["saved_percent"]), number(&bytes["raw_eager_tool_bytes"]),
                number(&bytes["sent_total_bytes"]), number(&bytes["sent_tool_bytes"]), number(&bytes["sent_prompt_bytes"]))];
        if data["enabled"] != true {
            lines.push("有効化するには --access full --extensions +mcp_servers".into());
        }
        for error in data["errors"].as_array().into_iter().flatten() {
            let message = match error.as_str() {
                Some("origin_state_unavailable") => "認可記録を読めません".into(),
                _ => string(error),
            };
            lines.push(format!("MCP · {message}"));
        }
        let server_lines = data["servers"].as_array().into_iter().flatten().flat_map(|row| {
            let header = format!(
            "{} · {} · {} · {}{} · モデル {} / App 専用 {} · 読込 {} · リソース {} / プロンプト {}{}{}",
            string(&row["name"]), string(&row["source"]), string(&row["transport"]),
            match row["state"].as_str() { Some("ready_cached") => "取得済", Some("error") => "エラー",
                Some("disabled") => "無効", _ => "未取得" },
            row["login"].as_str().map(|state| format!(" · OAuth {state}")).unwrap_or_default(),
            number(&row["model_tools"]), number(&row["app_only_tools"]), number(&row["loaded_in_session"]),
            row["resources"].as_bool().map_or("不明", |yes| if yes {"あり"} else {"なし"}),
            row["prompts"].as_bool().map_or("不明", |yes| if yes {"あり"} else {"なし"}),
            match row["active_origin"].as_bool() {
                Some(true) => " · 公開済", Some(false) => "", None => " · 公開状態不明",
            },
            row["error"].as_str().map(|error| format!(" · {error}"))
                .unwrap_or_else(|| if row["limited"] == true { " · 上限到達".into() } else { String::new() })
            );
            std::iter::once(header).chain(row["approval"].as_str().map(|value| format!("  {value}")))
        });
        let mut loaded = vec!["このセッションで読み込んだ道具".into()];
        loaded.extend(data["tools"].as_array().into_iter().flatten().map(|row| {
            let label = match row["called"].as_bool() {
                Some(true) => "呼出済", Some(false) if data["mode"] == "deferred" => "検索読込",
                Some(false) => "公開済", None => "呼出不明",
            };
            format!("[{label}] {} · {} B", row["name"].as_str().map_or_else(|| string(&row["id"]),
                |name| format!("{}/{}", string(&row["server"]), name)), number(&row["schema_bytes"]))
        }));
        if data["focused"] == true {
            lines.extend(loaded);
            lines.push("キャッシュされた道具".into());
            lines.extend(data["cached_tools"].as_array().into_iter().flatten().map(|row| format!("{}/{} · {} B",
                string(&row["server"]), string(&row["name"]), number(&row["schema_bytes"]))));
            lines.extend(server_lines);
        } else {
            lines.extend(server_lines);
            lines.extend(loaded);
        }
        let mut view = Self::new("MCP".into(), "↑↓ スクロール · Esc 閉じる".into(), "");
        view.lines = lines.into_iter().map(|line| safe(&line)).collect();
        view
    }

    pub(super) fn skills(data: &Value, total: usize) -> Self {
        use crate::interactive::views::SKILLS_PER_PAGE;

        if data["enabled"] == false {
            let reason = data["reason"].as_str().unwrap_or("スキルが無効です。");
            return Self::new("スキル".into(), "無効".into(), reason);
        }
        let page = data["page"].as_u64().unwrap_or(1) as usize;
        let pages = data["pages"].as_u64().unwrap_or(1) as usize;
        if let Some(facts) = data["inspection"]["summary"]["fields"].as_array() {
            let mut lines = vec![format!("SHA-256 {}", data["inspection"]["binding_sha256"].as_str().unwrap_or("?"))];
            for field in facts {
                lines.push(format!("{}  {}", field[0].as_str().unwrap_or(""), field[1].as_str().unwrap_or("")));
            }
            let mut view = Self::new("MCP スキル".into(), "↑↓ スクロール · Esc 閉じる".into(), "");
            view.lines = lines;
            return view;
        }
        if let Some(entries) = data["directory"]["entries"].as_array() {
            let lines: Vec<_> = entries.iter().map(|row| format!("{} {}",
                if row[1] == true { "dir" } else { "file" }, safe(row[0].as_str().unwrap_or("")))).collect();
            return Self::new(format!("MCP: {} · {}",
                safe(data["directory"]["server"].as_str().unwrap_or("")),
                safe(data["directory"]["uri"].as_str().unwrap_or(""))),
                "↑↓ スクロール · Esc 閉じる".into(), &lines.join("\n"));
        }
        let total = data["total"].as_u64().map_or(total, |count| count as usize);
        let skills = data["skills"].as_array().map_or(&[][..], Vec::as_slice);
        let diagnostics = data["diagnostics"].as_array().map_or(&[][..], Vec::as_slice);
        let mut lines: Vec<String> = Vec::new();
        if skills.is_empty() {
            lines.push("利用できるスキルが見つかりません。".into());
        }
        for skill in skills {
            let mut row = safe(skill["name"].as_str().unwrap_or("?"));
            if skill["model_invocable"] == false { row.push_str(" [手動のみ]"); }
            if skill["active"] == true { row.push_str(" [有効]"); }
            if skill["in_session"] == false { row.push_str(" [新しいセッションで利用可]"); }
            row.push_str(match skill["scope"].as_str() {
                Some("project") => " · プロジェクト",
                Some("mcp") => "",
                _ => " · ユーザー",
            });
            if skill["scope"] == "mcp" {
                let server = skill["server"].as_str().unwrap_or("?");
                let status = match skill["approval_status"].as_str() {
                    Some("approved_session") => "承認済み・セッション",
                    Some("approved_persistent") => "承認済み・保存",
                    _ => "承認が必要",
                };
                row.push_str(&format!(" · MCP:{} [{status}]", safe(server)));
            }
            if let Some(description) = skill["description"].as_str() {
                row.push_str(" · ");
                row.push_str(&safe(description).replace('\n', " "));
            }
            lines.push(row.chars().take(180).collect());
        }
        if !diagnostics.is_empty() {
            lines.push("診断".into());
            let mut room = 8090usize.saturating_sub(lines.iter().map(|line| line.chars().count() + 1).sum());
            let mut shown = 0;
            for diagnostic in diagnostics {
                let row = format!("{} · {} · {}",
                    diagnostic["code"].as_str().unwrap_or("?"),
                    diagnostic["path"].as_str().unwrap_or("?"),
                    diagnostic["message"].as_str().unwrap_or(""));
                let row: String = safe(&row).replace(['\n', '\r'], " ").chars().take(190).collect();
                let len = row.chars().count() + 1;
                if len > room { break; }
                lines.push(row);
                room -= len;
                shown += 1;
            }
            if shown < diagnostics.len() {
                lines.push(format!("ほかに診断 {} 件", diagnostics.len() - shown));
            }
        }
        if page < pages {
            let remaining = total.saturating_sub(page * SKILLS_PER_PAGE);
            lines.push(format!("残り {remaining} 件 · /skills {}", page + 1));
        }
        Self::new("スキル".into(), format!("{total} 件 · {page}/{pages} ページ"), &lines.join("\n"))
    }

    pub(super) fn refresh_job(&mut self, queue: Option<&crate::daemon::WebQueue>, width: u16, height: u16) -> bool {
        let Some(id) = self.job_id.clone() else { return false; };
        let result = queue.context("ジョブキューは未接続です").and_then(|queue| queue.result(&id));
        match result {
            Ok(result) => {
                let updated = Self::job(id, &result);
                if self.status == updated.status && self.lines == updated.lines { return false; }
                let scroll = self.scroll;
                *self = updated;
                self.scroll = scroll.min(self.geometry(width, height).1);
                true
            }
            Err(error) => {
                let status = format!("更新失敗（保存済み表示）: {}", clip(&safe(&error.to_string()), 180));
                if self.status == status { return false; }
                self.status = status;
                true
            }
        }
    }

    pub(super) fn job(id: String, result: &Value) -> Self {
        let body=result["response"].as_str().or_else(|| result["error"].as_str())
            .or_else(|| result["reason"].as_str()).unwrap_or("結果はまだありません。");
        let usage=&result["usage"];
        let mut header=Vec::new();
        if result["waiting_for_parent_policy"] == true {
            header.push("このジョブは投入時の親設定に結び付いています。現在の親は設定が異なるため実行できません。投入時と同じ設定の親が必要です。".to_owned());
        }
        if let Some(generation)=result["owner_generation"].as_u64() {
            let node=result["owner_node_id"].as_str().map(|id|format!(" · ノード {}",clip(&safe(id),64))).unwrap_or_default();
            header.push(format!("実行親: 世代 {generation}{node}"));
        } else if let Some(node)=result["owner_node_id"].as_str() {
            header.push(format!("実行親: ノード {}（世代記録なし）",clip(&safe(node),64)));
        }
        if let (Some(requests),Some(tokens))=(usage["requests"].as_u64(),usage["tokens"].as_u64()) {
            header.push(format!("使用量: {requests} requests / {tokens} tokens{}",
                if usage["estimated"]==true {"（推定を含む）"} else {""}));
        }
        for (key,label) in [("pipeline_reports","パイプライン"),("harness_reports","ハーネス")] {
            if let Some(paths)=result[key].as_array() {
                let valid=paths.iter().filter_map(Value::as_str).collect::<Vec<_>>();
                if !valid.is_empty() {
                    header.push(format!("{label}レポート: {}件",valid.len()));
                    for path in valid.iter().rev().take(4).rev() {
                        header.push(format!("  {}",clip(&safe(path),512)));
                    }
                    if valid.len()>4 {header.push(format!("  ほか {}件",valid.len()-4));}
                }
            }
        }
        if let Some(path)=result["harness_deployment_report"].as_str() {
            header.push(format!("配備レポート: {}",clip(&safe(path),512)));
        }
        if let Some(path)=result["repair_suffix_report"].as_str() {
            header.push(format!("隔離作用を確認した自動修復: {} · {}",
                result["repair_suffix_outcome"].as_str().unwrap_or("unknown"),clip(&safe(path),512)));
        }
        if let Some(plans)=result["repair_plans"].as_array().filter(|plans|!plans.is_empty()) {
            header.push(format!("修復計画: {}件",plans.len()));
            if let Some(reason)=result["repair_effects_reason"].as_str() {
                header.push(format!("自動再開を保留: {} ({reason})",repair_effects_notice(reason)));
            }
            for plan in plans.iter().rev().take(4).rev() {
                if let Some(path)=plan["path"].as_str() {
                    header.push(format!("  {}",clip(&safe(path),512)));
                }
            }
            if result["repair_suffix_report"].is_null()
                && result["repair_suffix_may_have_started"]!=false {
                header.push("修復後半の未開始を確認できません。保存された報告と効果を確認してください".to_owned());
            } else if result["repair_suffix_report"].is_null()
                && result["repair_followups"].as_array().is_none_or(|rows|rows.is_empty()) {
                header.push(format!("  失敗段階の効果を確認後: /pipeline --repair {id}"));
            }
        }
        if let Some(origin)=result["repair_origin"]["job"].as_str() {
            header.push(format!("修復元ジョブ: /job {}",clip(&safe(origin),80)));
        }
        if let Some(followups)=result["repair_followups"].as_array().filter(|rows|!rows.is_empty()) {
            header.push(format!("後続パイプライン: {}件",followups.len()));
            for row in followups.iter().rev().take(4).rev() {
                if let (Some(id),Some(status))=(row["id"].as_str(),row["status"].as_str()) {
                    header.push(format!("  /job {} · {} · {}",clip(&safe(id),80),
                        clip(&safe(status),32),row["pipeline_outcome"].as_str().unwrap_or("結果待ち")));
                }
            }
        }
        if result["goal"].is_object() {
            let progress=&result["goal_progress"];
            if let Some(notes)=result["goal_notes"].as_array().filter(|rows|!rows.is_empty()) {
                let delivered=result["goal_notes_delivered"].as_u64().unwrap_or(0).min(notes.len() as u64);
                let inflight=result["goal_note_input"]["index"].as_u64();
                header.push(format!("追加情報: {}件 · 受領済み {}件 · 未確定 {}件",notes.len(),delivered,notes.len() as u64-delivered));
                header.push("  本文は各256列までのプレビュー".to_owned());
                if notes.len()>4 {header.push(format!("  直近4件を表示（以前の{}件は保存済み）",notes.len()-4));}
                for (index,note) in notes.iter().enumerate().skip(notes.len().saturating_sub(4)) {
                    let sequence=index as u64+1;
                    let status=if sequence<=delivered {"受領済み"}
                        else if inflight==Some(sequence) {"処理中・受領未確定"} else {"未受領"};
                    let id=note["id"].as_str().unwrap_or("識別子なし");
                    let text=note["text"].as_str().map(|v|clip(&safe(v).replace('\n'," "),256)).unwrap_or_else(||"本文なし".to_owned());
                    header.push(format!("  {status} · {}: {text}",clip(&safe(id),80)));
                }
                header.push("受領済みは既知の実行記録への配送確認で、内容の理解や課題の達成を保証しません".to_owned());
            }
            header.push(format!("goal: {}回 / {}回 · revision {}",progress["iterations"],result["goal"]["max_iterations"],progress["revision"]));
            header.push(format!("累積要求: {} + 判断 {} / {} · tokens {} / {}（要求前の閾値）",
                progress["usage"]["requests"],progress["usage"]["decision_calls"],result["goal"]["max_requests"],
                progress["usage"]["tokens"],result["goal"]["token_threshold"]));
            header.push(format!("期限: Unix {} · 1回最大 {}秒",result["goal"]["deadline"],result["goal"]["iteration_seconds"]));
            if let Some(reason)=progress["reason"].as_str() {header.push(format!("goal 理由: {}",clip(&safe(reason),512)));}
            header.push("完了申告は外部の受入検証による合格ではありません".to_owned());
        }
        let body=if header.is_empty() {body.to_owned()} else {format!("{}\n\n{body}",header.join("\n"))};
        let mut view = Self::new(format!("ジョブ {id}"), job_status(result),&body);
        view.job_id = Some(id);
        view.pipeline_report = result["pipeline_reports"].as_array()
            .and_then(|paths| paths.iter().rev().find_map(Value::as_str)).map(str::to_owned);
        view
    }

    pub(super) fn geometry(&self, width: u16, height: u16) -> (usize, usize) {
        let rows = usize::from(height.saturating_sub(5)).max(1);
        let count: usize = self.lines.iter().map(|line| wrap(line, usize::from(width).saturating_sub(4).max(1)).len()).sum();
        (rows, count.saturating_sub(rows))
    }
}

pub(super) use crate::interactive::queue::resume_pipeline as submit_tui_pipeline_resume;

pub(super) fn pipeline_summary(root: &Path, path: &str) -> Result<DetailView> {
    let (bytes, report) = crate::interactive::queue::load_pipeline_report(root, path)?;
    let steps = report["steps"].as_array().context("パイプラインの工程がありません")?;
    let mut lines = Vec::with_capacity(steps.len() * 3 + 2);
    lines.push("親が要求したモデルと各子の計測値です。提供元が実際に返したモデルの証明ではありません。".into());
    for (index, step) in steps.iter().enumerate() {
        let name = clip(&safe(step["id"].as_str().unwrap_or("?")), 60);
        let status = clip(&safe(step["status"].as_str().unwrap_or("unknown")), 32);
        let receipt = &step["model_receipt"];
        let models = receipt["requested_models"].as_array().filter(|_|receipt["requested_models_complete"]==true)
            .map(|models| (models.iter().filter_map(Value::as_str).take(8)
                .map(|model|clip(&safe(model),64)).collect::<Vec<_>>(), models.len()))
            .filter(|(models, _)|!models.is_empty());
        let route = if let Some((models, total)) = models {
            let more = if total > models.len() {format!("（ほか{}件。JSONで確認）",total-models.len())} else {String::new()};
            format!("親の要求: {}{more}", models.join(" → "))
        } else {
            let selected = step["deployment"]["requested_model"].as_str()
                .or_else(|| step["requested"]["model"].as_str()).unwrap_or("不明");
            format!("指定モデル: {}（要求履歴なし）", clip(&safe(selected),64))
        };
        let requests = receipt["requests"].as_u64().map_or("?".into(),|n|n.to_string());
        let tokens = receipt["tokens"].as_u64().map_or("?".into(),|n|n.to_string());
        let estimate = if receipt["estimated"]==true {" · 推定を含む"} else {""};
        let unaccounted = receipt["unaccounted_requests"].as_u64().filter(|n|*n>0)
            .map_or(String::new(),|n|format!(" · 利用量未計上 {n}件"));
        lines.push(format!("{}. {name} · {status}", index+1));
        lines.push(format!("   {route}"));
        lines.push(format!("   {requests} requests / {tokens} tokens{estimate}{unaccounted}"));
    }
    let mut resume_report = None;
    if pipeline_readback_hint(&report).is_some() {
        lines.push(format!("外部作用は未検証です。再送せず、保存済みレポートを読み戻して一致した場合だけ完了を確定し、後続があれば進めます: /pipeline --resume {path}"));
        if path.ends_with("/report.json") && report["run"].as_str()
            .is_some_and(|run| format!("{run}/report.json") == path) {
            resume_report = Some((path.to_owned(), format!("{:x}", Sha256::digest(&bytes))));
            lines.push("この表示から r で読み戻しジョブを投入できます。".into());
        }
    }
    let status = report["status"].as_str().unwrap_or("unknown");
    let mut view=DetailView::new(format!("パイプライン {}",clip(&safe(report["id"].as_str().unwrap_or("?")),60)),
        status.into(),&lines.join("\n"));
    view.resume_report=resume_report;
    Ok(view)
}

impl FilePager {
    // Literal, case-sensitive byte KMP: bounded pages and query, including matches
    // across page boundaries and inside logical lines longer than a page.
    pub(super) fn find(&mut self, view: &mut DetailView, query: &str) -> Result<bool> {
        self.find_direction(view,query,false)
    }

    pub(super) fn show_find_match(&mut self, view:&mut DetailView, query:&str,
        (match_start,line_start,line):(u64,u64,usize)) -> Result<()> {
        let mut candidate=self.clone();
        let display_start=if match_start.saturating_sub(line_start)>1024 {
            match_start.saturating_sub(256)
        } else { line_start };
        candidate.pages=vec![(display_start,line)];
        candidate.current=0;
        candidate.next=None;
        candidate.last_find=Some((query.to_owned(),match_start));
        candidate.load(view)?;
        *self=candidate;
        Ok(())
    }

    pub(super) fn find_direction(&mut self, view: &mut DetailView, query: &str, reverse:bool) -> Result<bool> {
        if query.is_empty() || query.len() > 1024 || query.chars().any(char::is_control) {
            return Err("検索語は1–1024バイトの1行の文字列です".into());
        }
        let needle = query.as_bytes();
        let mut prefix = vec![0; needle.len()];
        let mut matched = 0;
        for i in 1..needle.len() {
            while matched > 0 && needle[i] != needle[matched] { matched = prefix[matched - 1]; }
            if needle[i] == needle[matched] { matched += 1; }
            prefix[i] = matched;
        }
        let confined = crate::confined::Confined::open(&self.root)?;
        let (mut offset, mut line_start, mut line, mut matched) = (0, 0, 1, 0);
        let after = self.last_find.as_ref()
            .and_then(|(previous, byte)| (previous == query).then_some(*byte));
        let mut wrap_match = None;
        let (mut reverse_before,mut reverse_last)=(None,None);
        loop {
            let page = confined.text_page(&self.path, offset, 65536, 16 * 1024 * 1024, &AtomicBool::new(false))?;
            for (index, byte) in page.content.bytes().enumerate() {
                while matched > 0 && byte != needle[matched] { matched = prefix[matched - 1]; }
                if byte == needle[matched] { matched += 1; }
                if matched == needle.len() {
                    let match_start = page.byte_offset + index as u64 + 1 - needle.len() as u64;
                    let found=(match_start,line_start,line);
                    if reverse {
                        reverse_last=Some(found);
                        if after.is_some_and(|previous|match_start<previous) {
                            reverse_before=Some(found);
                        }
                        matched=prefix[matched-1];
                        continue;
                    }
                    if after.is_some_and(|previous| match_start <= previous) {
                        if wrap_match.is_none() { wrap_match = Some(found); }
                        matched = prefix[matched - 1];
                        continue;
                    }
                    self.show_find_match(view,query,found)?;
                    return Ok(true);
                }
                if byte == b'\n' {
                    line += 1;
                    line_start = page.byte_offset + index as u64 + 1;
                }
            }
            offset = page.byte_offset + page.content.len() as u64;
            if offset >= page.file_bytes || page.content.is_empty() {
                if let Some(found)=if reverse {reverse_before.or(reverse_last)} else {wrap_match} {
                    self.show_find_match(view,query,found)?;
                    return Ok(true);
                }
                return Ok(false);
            }
        }
    }

    pub(super) fn load(&mut self, view: &mut DetailView) -> Result<()> {
        let (offset, first_line) = self.pages[self.current];
        let confined = crate::confined::Confined::open(&self.root)?;
        let page = confined.text_page(&self.path, offset, 2048, 16 * 1024 * 1024, &AtomicBool::new(false))?;
        let mut body = String::new();
        for (line_number, line) in (first_line..).zip(page.content.split_terminator('\n')) {
            body.push_str(&format!("{line_number:>5}  {line}\n"));
        }
        if page.content.is_empty() { body.push_str("[空のファイル]\n"); }
        let end = page.byte_offset + page.content.len() as u64;
        self.next = (end < page.file_bytes).then_some((end, first_line + page.content.bytes().filter(|byte| *byte == b'\n').count()));
        view.title = format!("ファイル {} · {} B", self.path, page.file_bytes);
        view.status = format!("{}–{} / {} B · {} ページ目", page.byte_offset, end, page.file_bytes, self.current + 1);
        view.lines = safe(&body).lines().map(str::to_owned).collect();
        view.scroll = 0;
        Ok(())
    }

    pub(super) fn advance(&mut self, view: &mut DetailView, forward: bool) -> Result<()> {
        let previous = self.current;
        let previous_next = self.next;
        let previous_len = self.pages.len();
        if forward {
            let Some(next) = self.next else { return Ok(()); };
            if self.current + 1 == self.pages.len() { self.pages.push(next); }
            self.current += 1;
        } else if self.current > 0 { self.current -= 1; }
        if let Err(error) = self.load(view) {
            self.current = previous;
            self.next = previous_next;
            self.pages.truncate(previous_len);
            return Err(error);
        }
        Ok(())
    }
}

pub(super) fn begin_job(command: &str, queue: Option<&crate::daemon::WebQueue>, detail: &mut Option<DetailView>, log: &mut VecDeque<LogLine>) -> bool {
    let mut words = command.split_whitespace();
    if words.next() != Some("/job") { return false; }
    let id = match (words.next(), words.next()) {
        (Some(id), None) => id,
        _ => { push(log, "使い方: /job ID"); return true; }
    };
    let Some(queue) = queue else {
        push(log, "ジョブキューは未接続です。--queue DIR で起動してください。");
        return true;
    };
    match queue.result(id) {
        Ok(result) => *detail = Some(DetailView::job(id.to_owned(), &result)),
        Err(error) => push(log, format!("ジョブ {id} の結果を取得できませんでした: {error}")),
    }
    true
}

pub(super) fn open_local_file(root: &Path, path: &str) -> Result<DetailView> {
    let mut pager = FilePager {root: root.to_path_buf(), path: path.to_owned(), pages: vec![(0, 1)], current: 0, next: None, last_find: None};
    let mut view = DetailView::new(String::new(), String::new(), "");
    pager.load(&mut view)?;
    view.file = Some(pager);
    Ok(view)
}

pub(super) struct ToolHistoryView {
    pub(super) entries: Vec<(String, String, String)>,
    pub(super) selected: usize,
}

pub(super) struct Overlays<'a> {
    pub(super) ask: Option<&'a AskView>,
    pub(super) connections: Option<&'a SessionView>,
    /// Title and key hint of the open connection window.
    pub(super) connection_text: (&'a str, &'a str),
    pub(super) usage: Option<&'a SessionView>,
    pub(super) sessions: Option<&'a SessionView>,
    pub(super) models: Option<&'a SessionView>,
    /// The connection step of `/model`, and the connection its model list belongs to.
    pub(super) model_connections: Option<&'a SessionView>,
    pub(super) model_route: Option<&'a str>,
    pub(super) effort: Option<&'a (String,SessionView,bool)>,
    pub(super) jobs: Option<&'a JobsView>,
    pub(super) detail: Option<&'a DetailView>,
    pub(super) tools: Option<&'a ToolHistoryView>,
}

impl ToolHistoryView {
    pub(super) fn open(root: &std::path::Path, session: &str) -> Result<Self> {
        let mut entries = Vec::new();
        for event in crate::interactive::views::tools(root, session)? {
            let summary = tool_line(&event);
            let result = event["result"].as_str().map(str::to_owned).unwrap_or_else(|| event["result"].to_string());
            let status = if summary.starts_with("  !") { "未完了" }
                else if event["is_error"] == true || summary.starts_with("  ✗") { "失敗" }
                else { "完了" };
            entries.push((summary, result, status.to_owned()));
        }
        let selected = entries.len().saturating_sub(1);
        Ok(Self { entries, selected })
    }
}

impl JobsView {
    pub(super) fn open(queue: &crate::daemon::WebQueue) -> Result<Self> {
        let state = queue.status()?;
        let rows = jobs_rows(&state)?;
        Ok(Self { rows, selected: 0, owner_active: state["owner_active"] == true,
            owner_lease_active: state["owner_lease_active"] == true,
            owner_node_id:state["recovery"]["owner_node_id"].as_str().map(str::to_owned),
            owner_generation:state["owner_generation"].as_u64(),
            archived_jobs: state["archived_jobs"].as_u64().unwrap_or(0),
            request_budget: state["request_budget"].clone(),
            token_budget: state["token_budget"].clone(),
            usage_totals: state["usage_totals"].clone(),
            owner_absent_running_jobs:state["usage_visibility"]["owner_absent_running_jobs"].as_u64().unwrap_or(0) })
    }

    pub(super) fn refresh(&mut self, queue: &crate::daemon::WebQueue) -> Result<bool> {
        let selected_id = self.rows.get(self.selected).map(|row| row.0.as_str());
        let mut updated = Self::open(queue)?;
        updated.selected = selected_id.and_then(|id| updated.rows.iter().position(|row| row.0 == id))
            .unwrap_or_else(|| self.selected.min(updated.rows.len().saturating_sub(1)));
        let changed = self.rows != updated.rows || self.owner_active != updated.owner_active
            || self.owner_lease_active != updated.owner_lease_active
            || self.owner_node_id != updated.owner_node_id || self.owner_generation != updated.owner_generation
            || self.archived_jobs != updated.archived_jobs
            || self.request_budget != updated.request_budget
            || self.token_budget != updated.token_budget
            || self.usage_totals != updated.usage_totals
            || self.owner_absent_running_jobs != updated.owner_absent_running_jobs
            || self.selected != updated.selected;
        *self = updated;
        Ok(changed)
    }
}

pub(super) fn jobs_rows(state:&Value) -> Result<Vec<(String,String,bool)>> {
    let mut rows = state["jobs"].as_array().context("queue jobs missing")?.iter().rev().map(|job| -> Result<_> {
        let status = job["status"].as_str().context("queue job status missing")?;
        Ok((job["id"].as_str().context("queue job id missing")?.to_owned(),
            if status == "running" && !job["cancel_requested_at"].is_null() {
                "stopping".to_owned()
            } else { format!("{}{}", job_status(job), job_usage_badge(job)) }, false))
    }).collect::<Result<Vec<_>>>()?;
    for job in state["recent_archives"].as_array().context("recent archives missing")? {
        rows.push((job["id"].as_str().context("recent archive id missing")?.to_owned(),
            format!("{}{}", job_status(job), job_usage_badge(job)), true));
    }
    Ok(rows)
}

pub(super) fn jobs_budget_line(budget:&Value) -> String {
    let (Some(reserved),Some(limit))=(budget["reserved"].as_u64(),budget["limit"].as_u64()) else {
        return "モデル呼び出し予算: 記録なし（親起動後に表示）".into();
    };
    let ceiling=if limit==0 {"無制限".into()} else {limit.to_string()};
    let refunded=budget["refunded"].as_u64().unwrap_or(0);
    let exhausted=match budget["status"].as_str() {
        Some("accounting_blocked")=>" · 計数上限超過のため新規実行停止",
        Some("exhausted")=>" · 上限到達",_=>"",
    };
    format!("モデル呼び出し 使用・予約 {reserved}/{ceiling} · 未使用返還 {refunded}{exhausted}（トークン・請求額とは別）")
}

pub(super) fn jobs_token_budget_line(budget:&Value) -> String {
    let (Some(reserved),Some(limit))=(budget["reserved"].as_u64(),budget["limit"].as_u64()) else {
        return "累積トークン枠: 記録なし（親起動後に表示）".into();
    };
    let ceiling=if limit==0 {"無制限".into()} else {limit.to_string()};
    let refunded=budget["refunded"].as_u64().unwrap_or(0);
    let overshoot=budget["overshoot"].as_u64().unwrap_or(0);
    let exhausted=match budget["status"].as_str() {
        Some("accounting_blocked")=>" · 計数上限超過のため新規実行停止",
        Some("exhausted")=>" · 上限到達",_=>"",
    };
    format!("トークン閾値 使用・予約 {reserved}/{ceiling} · 未使用返還 {refunded} · 超過 {overshoot}{exhausted}（請求額ではない）")
}

pub(super) fn jobs_usage_line(totals:&Value) -> String {
    let (Some(jobs),Some(requests),Some(tokens))=(totals["recorded_jobs"].as_u64(),
        totals["requests"].as_u64(),totals["tokens"].as_u64()) else {
        return "実行済み利用量: 記録なし".into();
    };
    let qualifier=if totals["estimated"]==true {"推定を含む"} else {"記録値"};
    let incomplete=if totals["incomplete_jobs"].as_u64().unwrap_or(0)>0
        || totals["unreported_jobs"].as_u64().unwrap_or(0)>0
        || totals["unaccounted_requests"].as_u64().unwrap_or(0)>0
        || totals["historical_unknown"]==true {" · 未計上あり"} else {""};
    format!("実行済み {jobs} 件 · {requests} requests / {tokens} tokens（{qualifier}{incomplete}・請求額ではない）")
}

/// What the session list shows for each session: its first request and how long ago it changed,
/// as Claude Code's resume list does. Filled when the list opens.
pub(super) static SESSION_LABELS: std::sync::Mutex<Option<std::collections::HashMap<String, String>>> = std::sync::Mutex::new(None);

pub(super) fn session_label(name: &str) -> Option<String> {
    SESSION_LABELS.lock().ok()?.as_ref()?.get(name).cloned()
}

fn ago(modified: std::time::SystemTime) -> String {
    let seconds = modified.elapsed().map_or(0, |d| d.as_secs());
    match seconds { 0..60 => "たった今".into(), 60..3600 => format!("{}分前", seconds / 60),
        3600..86400 => format!("{}時間前", seconds / 3600), _ => format!("{}日前", seconds / 86400) }
}

impl SessionView {
    pub(super) fn open(root: &std::path::Path, current: &str) -> Result<Self> {
        let state = crate::confined::Confined::private_state(root)?;
        let mut names = std::collections::BTreeSet::new();
        let mut labels = std::collections::HashMap::new();
        let mut times = std::collections::HashMap::new();
        for entry in state.names(1024)? {
            let Some(entry) = entry.to_str() else { continue };
            let Some(name) = entry.strip_suffix(".jsonl").or_else(|| entry.strip_suffix(".json")) else { continue };
            if name == "memory" || name.len() > 48 || !crate::storage::valid_name(name) { continue; }
            if let Ok(file)=state.private_file(entry, libc::O_RDONLY)
                && crate::storage::session_has_conversation(&file) {
                names.insert(name.to_owned());
                let modified = file.metadata().and_then(|m| m.modified()).unwrap_or(std::time::UNIX_EPOCH);
                times.insert(name.to_owned(), modified);
                if let Ok(file) = state.private_file(entry, libc::O_RDONLY)
                    && let Some(title) = crate::storage::session_first_prompt(&file) {
                    let title: String = title.lines().next().unwrap_or("").chars().take(60).collect();
                    labels.insert(name.to_owned(), format!("{title} · {}", ago(modified)));
                }
            }
            if names.len() >= 256 { break; }
        }
        if names.is_empty(){bail!("保存済みのセッションはありません");}
        let mut names: Vec<_> = names.into_iter().collect();
        // Newest first.
        names.sort_by_key(|name| std::cmp::Reverse(times.get(name).copied()));
        if let Ok(mut slot) = SESSION_LABELS.lock() { *slot = Some(labels); }
        let selected = names.iter().position(|name| name == current).unwrap_or(0);
        Ok(Self { names, selected })
    }
}
