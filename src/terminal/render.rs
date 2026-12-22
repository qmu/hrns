//! Frame drawing and chat row layout.
use super::*;

pub(super) fn draw(
    (provider, account_label): (&str, &str),
    (turn_stats, activity): (&str, Option<(&str, Instant)>),
    (log, input): (&VecDeque<LogLine>, &Input),
    (status, preview): (&str, &str),
    policy: (&Args, &Config),
    (scroll, frame): (usize, usize),
    conversation: &crate::interactive::Conversation,
    overlays: Overlays<'_>,
) -> Result<()> {
    let (args,config)=policy;
    let (w, h) = terminal::size()?;
    let width = usize::from(w);
    // Painted into an off-screen frame; only changed rows reach the terminal.
    let mut out = crate::terminal_frame::Frame::new(w, h);
    queue!(out, BeginSynchronizedUpdate, cursor::Hide, cursor::MoveTo(0, 0), Clear(ClearType::All))?;
    if let Some(view)=overlays.ask {
        paint(&mut out,2,0,&format!("◆ hrns Full · 承認の確認 #{}",view.number),width.saturating_sub(4),Color::Yellow)?;
        if h>1 {paint(&mut out,0,1,&"─".repeat(width),width,Color::DarkGrey)?;}
        let lines=view.text.lines().flat_map(|line|wrap(line,width.saturating_sub(4).max(1))).collect::<Vec<_>>();
        let rows=usize::from(h.saturating_sub(4));
        let start=view.scroll.min(lines.len().saturating_sub(rows));
        for (index,line) in lines.iter().skip(start).take(rows).enumerate() {
            paint(&mut out,2,index as u16+2,line,width.saturating_sub(4),Color::White)?;
        }
        if h>1 {
            paint(&mut out,0,h-2,&"─".repeat(width),width,Color::DarkGrey)?;
            let choices=if view.approval.is_some() { "1 このセッションで許可  ·  2 保存して許可  ·  3 拒否" }
                else if view.allow_session {"1 今回だけ  ·  2 このセッションの間  ·  3 拒否  ·  Esc 拒否"}
                else {"1 今回だけ  ·  3 拒否  ·  Esc 拒否"};
            paint(&mut out,2,h-1,&format!("{choices}  ·  ↑/↓ スクロール {start}/{}",lines.len().saturating_sub(rows)),
                width.saturating_sub(4),Color::Yellow)?;
        }
        queue!(out,EndSynchronizedUpdate)?;
        out.flush()?;
        return Ok(());
    }
    if let Some(view) = overlays.detail {
        paint(&mut out, 2, 0, &format!("◆ hrns Full · {}", view.title), width.saturating_sub(4), Color::Cyan)?;
        paint(&mut out, 2, 1, &format!("状態: {}", view.status), width.saturating_sub(4),
            if view.status == "returned" || view.status == "完了" { Color::Green }
            else if view.status == "失敗" || view.status == "failed" { Color::Red }
            else { Color::Yellow })?;
        if h > 2 { paint(&mut out, 0, 2, &"─".repeat(width), width, Color::DarkGrey)?; }
        let (rows, limit) = view.geometry(w, h);
        let wrapped: Vec<_> = view.lines.iter().flat_map(|line| wrap(line, width.saturating_sub(4).max(1))).collect();
        let start = view.scroll.min(limit);
        for (index, line) in wrapped.iter().skip(start).take(rows).enumerate() {
            paint(&mut out, 2, index as u16 + 3, line, width.saturating_sub(4), Color::White)?;
        }
        if h > 1 {
            paint(&mut out, 0, h-2, &"─".repeat(width), width, Color::DarkGrey)?;
            let back=if view.return_detail.is_some() {"job details"} else {"list"};
            let page_help = if view.file.is_some() { "  ·  n/p page · f/F find" }
                else if view.job_id.is_some() { "  ·  v stages · o JSON · r refresh" }
                else if view.resume_report.is_some() { "  ·  r reconcile and resume" } else { "" };
            if let Some(query) = &view.file_query {
                paint(&mut out, 2, h-1, &format!("{}: {} · Enter next match · Esc cancel",
                    if query.1 {"Find backward"} else {"Find"},safe(&query.0)), width.saturating_sub(4), Color::Yellow)?;
            } else {
            paint(&mut out, 2, h-1, &format!("Esc {back}  ·  ↑/↓ PgUp/PgDn scroll{page_help}  ·  {start}/{limit}"), width.saturating_sub(4), Color::DarkGrey)?;
            }
        }
        queue!(out, EndSynchronizedUpdate)?;
        out.flush()?;
        return Ok(());
    }
    if let Some(view) = overlays.tools {
        paint(&mut out, 2, 0, "◆ hrns Full · ツール履歴", width.saturating_sub(4), Color::Cyan)?;
        paint(&mut out, 2, 1, &format!("{} 件 · {}", view.entries.len(), args.session), width.saturating_sub(4), Color::DarkGrey)?;
        if h > 2 { paint(&mut out, 0, 2, &"─".repeat(width), width, Color::DarkGrey)?; }
        let rows = usize::from(h.saturating_sub(if overlays.connections.is_some(){6}else{5})).max(1);
        let start = view.selected.saturating_sub(rows / 2).min(view.entries.len().saturating_sub(rows));
        for (index, (summary, _, status)) in view.entries.iter().skip(start).take(rows).enumerate() {
            let marker = if start + index == view.selected { "❯" } else { " " };
            paint(&mut out, 2, index as u16 + 3, &format!("{marker} {summary}"), width.saturating_sub(4),
                if status == "失敗" { Color::Red } else if start + index == view.selected { Color::Cyan } else { Color::White })?;
        }
        if view.entries.is_empty() && h > 3 { paint(&mut out, 2, 3, "ツール履歴はありません。", width.saturating_sub(4), Color::DarkGrey)?; }
        if h > 1 {
            paint(&mut out, 0, h-2, &"─".repeat(width), width, Color::DarkGrey)?;
            paint(&mut out, 2, h-1, "↑/↓ select  ·  Enter details  ·  Esc back", width.saturating_sub(4), Color::DarkGrey)?;
        }
        queue!(out, EndSynchronizedUpdate)?;
        out.flush()?;
        return Ok(());
    }
    if let Some(view) = overlays.jobs {
        paint(&mut out, 2, 0, "◆ hrns Full · 常時稼働ジョブ", width.saturating_sub(4), Color::Cyan)?;
        let recent = view.rows.iter().filter(|row| row.2).count();
        let identity=if view.owner_active {
            format!("{}{}",view.owner_node_id.as_ref().map(|id|format!(" · ノード {}",clip(&safe(id),64))).unwrap_or_default(),
                view.owner_generation.map(|generation|format!(" · 世代 {generation}")).unwrap_or_default())
        } else {String::new()};
        let parent_status=if view.owner_active { "稼働中" }
            else if view.owner_lease_active { "旧リースの期限待ち" } else { "停止中" };
        let summary = format!("親: {parent_status}{identity} · 保存済み: 最近 {recent}/{} 件", view.archived_jobs);
        paint(&mut out, 2, 1, &summary, width.saturating_sub(4),
            if view.owner_active { Color::Green } else { Color::Yellow })?;
        if h > 2 { paint(&mut out, 2, 2, &jobs_budget_line(&view.request_budget), width.saturating_sub(4),
            if matches!(view.request_budget["status"].as_str(),Some("exhausted"|"accounting_blocked")) {Color::Yellow} else {Color::DarkGrey})?; }
        if h > 3 {
            paint(&mut out, 2, 3, &jobs_token_budget_line(&view.token_budget), width.saturating_sub(4),
                if matches!(view.token_budget["status"].as_str(),Some("exhausted"|"accounting_blocked")) {Color::Yellow} else {Color::DarkGrey})?;
        }
        if h > 4 {
            let usage=if view.owner_absent_running_jobs>0 {
                format!("親不在の実行記録 {} 件（使用量不明） · {}",view.owner_absent_running_jobs,jobs_usage_line(&view.usage_totals))
            } else {jobs_usage_line(&view.usage_totals)};
            paint(&mut out, 2, 4, &usage, width.saturating_sub(4),
                if view.owner_absent_running_jobs>0 {Color::Yellow} else {Color::DarkGrey})?;
        }
        if h > 5 { paint(&mut out, 0, 5, &"─".repeat(width), width, Color::DarkGrey)?; }
        let rows = usize::from(h.saturating_sub(8)).max(1);
        let start = view.selected.saturating_sub(rows / 2).min(view.rows.len().saturating_sub(rows));
        for (index, (id, status, archived)) in view.rows.iter().skip(start).take(rows).enumerate() {
            let marker = if start + index == view.selected { "❯" } else { " " };
            let label = if *archived { "保存済み · " } else { "" };
            paint(&mut out, 2, index as u16 + 6, &format!("{marker} {id}  ·  {label}{status}"), width.saturating_sub(4),
                if start + index == view.selected { Color::Cyan } else { Color::White })?;
        }
        if view.rows.is_empty() && h > 6 { paint(&mut out, 2, 6, "ジョブはありません。", width.saturating_sub(4), Color::DarkGrey)?; }
        if h > 1 {
            paint(&mut out, 0, h-2, &"─".repeat(width), width, Color::DarkGrey)?;
            paint(&mut out, 2, h-1, "Auto refresh  ·  ↑/↓ select  ·  Enter result  ·  c cancel job  ·  r refresh  ·  Esc back", width.saturating_sub(4), Color::DarkGrey)?;
        }
        queue!(out, EndSynchronizedUpdate)?;
        out.flush()?;
        return Ok(());
    }
    if let Some(view) = overlays.effort.map(|(_,view,_)|view).or(overlays.models).or(overlays.routes.map(|picker|&picker.view)).or(overlays.connections).or(overlays.sessions) {
        let picking_model = overlays.effort.is_none() && overlays.models.is_some();
        let picking_route = overlays.effort.is_none() && overlays.models.is_none() && overlays.routes.is_some();
        let current = if overlays.effort.is_some() {Some(config.model_options["reasoning_effort"].as_str().unwrap_or(crate::effort::DEFAULT))}
            else if picking_model { overlays.routes.is_none_or(|picker|picker.chosen().current).then_some(config.model.as_str()) }
            else if picking_route { None } else { Some(args.session.as_str()) };
        let model_title=overlays.routes.map_or_else(||"◆ hrns Full · 設定済みモデル（利用可否未確認）".to_owned(),
            |picker|format!("◆ hrns Full · モデルを選ぶ（利用可否未確認） · {}",safe(&picker.chosen().label())));
        let effort_title=overlays.effort.map(|(model,_,known)|format!("推論エフォート · {model}{}",if *known {""} else {"（対応未確認）"}));
        paint(&mut out, 2, 0, if let Some(title)=&effort_title {title} else if picking_model { &model_title } else if picking_route { "◆ hrns Full · 接続を選ぶ" } else if overlays.connections.is_some() {overlays.connection_text.0} else { "◆ hrns Full · セッション" }, width.saturating_sub(4), Color::Cyan)?;
        if h > 2 { paint(&mut out, 0, 2, &"─".repeat(width), width, Color::DarkGrey)?; }
        let rows = usize::from(h.saturating_sub(5)).max(1);
        let start = view.selected.saturating_sub(rows / 2).min(view.names.len().saturating_sub(rows));
        for (index, name) in view.names.iter().skip(start).take(rows).enumerate() {
            let active = current == Some(name.as_str());
            let marker = if start + index == view.selected { "❯" } else { " " };
            let label = format!("{marker} {}{}", if picking_model && name.is_empty() {"モデル名を入力…".into()} else if picking_model {provider_model_label(name)} else if picking_route {safe(name)} else if overlays.sessions.is_some() && overlays.connections.is_none() && overlays.effort.is_none() {session_label(name).unwrap_or_else(|| name.clone())} else {name.clone()}, if active { "  (現在)" } else { "" });
            paint(&mut out, 2, index as u16 + 3, &label, width.saturating_sub(4),
                if start + index == view.selected { Color::Cyan } else { Color::White })?;
        }
        if overlays.connections.is_some() && h>3 {
            paint(&mut out,2,h-3,&format!("> {}",safe(&input.text)),width.saturating_sub(4),Color::White)?;
        }
        if h > 1 {
            paint(&mut out, 0, h-2, &"─".repeat(width), width, Color::DarkGrey)?;
            paint(&mut out, 2, h-1, if overlays.connections.is_some() { overlays.connection_text.1 } else if overlays.effort.is_some() {"↑/↓ 選択  ·  Enter 確定  ·  Esc 戻る"} else if picking_model || picking_route {"↑/↓ 選択  ·  Enter 次へ  ·  Esc 戻る"} else { "↑/↓ 選択  ·  Enter 切替  ·  Esc 戻る  ·  /session 名前 で新規作成" }, width.saturating_sub(4), Color::DarkGrey)?;
        }
        queue!(out, EndSynchronizedUpdate)?;
        out.flush()?;
        return Ok(());
    }
    if let Some(view) = overlays.usage {
        paint(&mut out,2,0,"この接続は現在利用できません",width.saturating_sub(4),Color::Yellow)?;
        let body="利用上限などのため、この要求を完了できませんでした。新しいコメントでは現在の接続を一度試し、利用できればそのまま続けます。別の接続アカウントへの切替や再ログインができます。セッションと実行済みの結果は保持しています。";
        let lines=wrap(body,width.saturating_sub(4).max(1));
        let count=lines.len().min(usize::from(h.saturating_sub(8)));
        for (i,line) in lines.iter().take(count).enumerate() {paint(&mut out,2,i as u16+2,line,width.saturating_sub(4),Color::White)?;}
        let y=count as u16+3;
        for (i,name) in view.names.iter().enumerate() {
            paint(&mut out,2,y+i as u16,&format!("{} {}",if view.selected==i {"❯"} else {" "},name),width.saturating_sub(4),if view.selected==i {Color::Cyan} else {Color::White})?;
        }
        paint(&mut out,2,h.saturating_sub(3),&format!("> {}",safe(&input.text)),width.saturating_sub(4),Color::White)?;
        paint(&mut out,2,h.saturating_sub(1),"コメントで再試行 · ↑/↓ と Enter でアカウント選択 · exit 終了",width.saturating_sub(4),Color::DarkGrey)?;
        queue!(out,EndSynchronizedUpdate)?;out.flush()?;return Ok(());
    }
    let candidates = slash_menu(input,activity.is_some(),conversation);
    let draw_commands = |out: &mut crate::terminal_frame::Frame, bottom:u16| -> Result<()> {
        let rows=candidates.len().min(6).min(usize::from(bottom));
        let selected=input.slash_index.min(candidates.len().saturating_sub(1));
        let start=(selected+1).saturating_sub(rows);
        for (i,name) in candidates.iter().skip(start).take(rows).enumerate() {
            let y=bottom-rows as u16+i as u16;
            paint(out,0,y,&" ".repeat(width),width,Color::Grey)?;
            let marker=if start+i==selected {"❯"} else {" "};
            let badge = if skill_candidate(name, conversation.skills()).is_some_and(|skill| !skill.model_invocable) { " [手動のみ]" } else { "" };
            paint(out,0,y,&format!("{marker} {name}{badge}"),width,if start+i==selected {Color::Cyan}else{Color::Grey})?;
        }
        Ok(())
    };
    if w < 38 || h < 14 {
        paint(&mut out, 0, 0, &format!("{}  {status}", args.session), width, Color::Cyan)?;
        let activity_row = h.saturating_sub(3);
        let rows = usize::from(activity_row.saturating_sub(1));
        let mut lines: Vec<_> = log.iter().filter(|entry| !matches!(entry.tone,Tone::Detail) || expanded())
            .flat_map(|entry| wrap(entry.display_text(), width.max(1))).collect();
        if !preview.is_empty() {
            lines.extend(format!("生成中: {}",safe(preview)).lines()
                .flat_map(|line|wrap(line,width.max(1))));
        }
        let end = lines.len().saturating_sub(scroll.min(lines.len().saturating_sub(rows)));
        for (index, line) in lines[end.saturating_sub(rows)..end].iter().enumerate() {
            paint(&mut out, 0, index as u16 + 1, line, width, Color::White)?;
        }
        draw_commands(&mut out, activity_row)?;
        if h >= 3 { paint_turn_status(&mut out, activity_row, activity, status, frame, width)?; }
        let (lines, _, column) = input.layout(width.saturating_sub(2).max(1), 1);
        paint(&mut out, 0, h.saturating_sub(2), &format!("> {}", lines.first().map(String::as_str).unwrap_or("")), width, Color::White)?;
        queue!(out, cursor::MoveTo((2+column).min(width.saturating_sub(1)) as u16, h.saturating_sub(2)), style::ResetColor, cursor::Show)?;
        queue!(out, EndSynchronizedUpdate)?;
        out.flush()?;
        return Ok(());
    }
    let status_symbol = if status == "実行中" { ["◐", "◓", "◑", "◒"][frame % 4] } else { "⏸" };
    let model = args.model.as_deref().unwrap_or(crate::config::DEFAULT_MODEL);
    // The Claude Code route runs the model Claude Code is set to; name it when known.
    let claude_route = model=="claude-default";
    let claude_model = claude_route.then(claude_code_model).flatten();
    let model = if claude_route { claude_model.as_deref().unwrap_or("既定モデル") } else {model};
    // The automatic broker runs at low unless told otherwise; Claude Code keeps its own effort.
    let effort = config.model_options["reasoning_effort"].as_str()
        .or((args.base_url.is_none() && !claude_route).then_some(crate::effort::DEFAULT));
    let account=config.interactive_connection.as_deref().unwrap_or_else(||
        if args.fixture.is_some(){"fixture"}else if config.base_url_explicit{"local"}else{"未選択"});
    let root = args.root.display().to_string();
    let root = std::env::var("HOME").ok().and_then(|home| root.strip_prefix(&home).map(|rest| format!("~{rest}"))).unwrap_or(root);
    let (context, weekly) = meters();
    let notice = (!matches!(status, "実行中" | "待機") && !status.starts_with("終了 0")).then_some(status);
    let composer_rows = composer_rows(input,w,h);
    let composer_top = h - composer_rows as u16 - 3;
    let status_row = composer_top - 1;
    // While team members run, each one has a row above the status line.
    let board = agent_board(frame, width);
    let board_rows = board.len().min(usize::from(status_row).saturating_sub(3)) as u16;
    let history_bottom = status_row - board_rows;
    for (index, (line, color)) in board.iter().take(usize::from(board_rows)).enumerate() {
        paint(&mut out, 0, history_bottom + index as u16, line, width, *color)?;
    }
    let history_rows = usize::from(history_bottom);
    let chat_width = width;
    let mut wrapped=chat_rows(log,chat_width.saturating_sub(4));
    // Codex-style heading at the top of the conversation: name, version and workspace.
    let heading=ChatStyle{fg:Color::DarkGrey,bg:None};
    for line in [String::new(), concat!("  >_ hrns (v", env!("CARGO_PKG_VERSION"), ")").to_owned(), format!("     {root}"), String::new()].into_iter().rev() {
        wrapped.insert(0,(line,heading));
    }
    if !preview.is_empty() {
        let text=safe(preview);
        let style=ChatStyle{fg:Color::DarkGrey,bg:None};
        for line in text.lines() {
            for segment in wrap(line,chat_width.saturating_sub(4).max(1)) {
                wrapped.push((segment,style));
            }
        }
    }
    let end = wrapped.len().saturating_sub(scroll.min(wrapped.len().saturating_sub(history_rows)));
    for (index, (line, style)) in wrapped[end.saturating_sub(history_rows)..end].iter().enumerate() {
        paint_chat(&mut out, index as u16, line, chat_width.saturating_sub(4), *style)?;
    }
    if scroll > 0 {
        let behind = scroll.min(wrapped.len().saturating_sub(history_rows));
        let position = format!("下に {behind} 行 · PgDn で最新へ");
        let w = UnicodeWidthStr::width(position.as_str());
        let x = chat_width.saturating_sub(w+2);
        paint(&mut out, x as u16, 0, &position, w, Color::DarkGrey)?;
    }
    draw_commands(&mut out,history_bottom)?;
    paint(&mut out, 0, composer_top, &"─".repeat(width), width, Color::DarkGrey)?;
    paint_turn_status(&mut out, status_row, activity, status, frame, width)?;
    let inner = width.saturating_sub(5);
    let (lines, cursor_row, cursor_col) = input.layout(inner, composer_rows);
    for row in 0..composer_rows {
        let line = lines.get(row).map(String::as_str).unwrap_or("");
        if row == 0 {
            paint(&mut out, 0, composer_top+1, &format!("> {line}"), inner+2,
                if input.text.is_empty() { Color::DarkGrey } else { Color::White })?;
        } else {
            paint(&mut out, 2, composer_top+1+row as u16, line, inner,
                if input.text.is_empty() { Color::DarkGrey } else { Color::White })?;
        }
    }
    paint(&mut out, 0, h-2, &"─".repeat(width), width, Color::DarkGrey)?;
    let notice_width = notice.map_or(0, UnicodeWidthStr::width);
    let show_notice = notice_width > 0 && notice_width + 40 < width;
    let line_width = if show_notice { width.saturating_sub(notice_width+4) } else { width };
    let mut fields=json!({"symbol":status_symbol,"running":status=="実行中","status":status,
        "root":root,"branch":statusline::branch(&args.root),"session":args.session,"model":model,"effort":effort,"account":account,"provider":if provider=="Claude Code" {"Anthropic"} else {provider},
        "account_label":if provider=="Claude Code" {format!("{account_label}（Claude Code 経由）")} else {account_label.to_owned()},"access":args.access.as_str(),"bundle":args.bundle_name(),"plugin_count":conversation.plugin_count,"profile":crate::config::PROFILE,"policy":config.policy,"context_remaining":context,
        "weekly_remaining":weekly,"width":line_width});
    let (mut line, script_failed)=statusline::status_line(&fields);
    if script_failed && !show_notice && width>60 {
        fields["width"]=json!(width.saturating_sub(UnicodeWidthStr::width("statusline.lua エラー")+3));
        line=statusline::status_line(&fields).0;
    }
    let mut x = 0;
    for (text, color) in &line {
        let text = clip(&safe(text), line_width.saturating_sub(x));
        paint(&mut out, x as u16, h-1, &text, line_width.saturating_sub(x), *color)?;
        x += UnicodeWidthStr::width(text.as_str());
    }
    let remaining = line_width.saturating_sub(x + 2);
    let stats = turn_stats.trim();
    if !script_failed && !stats.is_empty() && UnicodeWidthStr::width(stats) <= remaining {
        let column = line_width - UnicodeWidthStr::width(stats);
        paint(&mut out, column as u16, h-1, stats, line_width-column, Color::DarkGrey)?;
    }
    if let Some(notice) = notice.filter(|_| show_notice) {
        paint(&mut out, (width-notice_width-1) as u16, h-1, notice, notice_width, Color::Yellow)?;
    } else if script_failed && width > 60 {
        let label = "statusline.lua エラー";
        let label_width = UnicodeWidthStr::width(label);
        paint(&mut out, (width-label_width-1) as u16, h-1, label, label_width, Color::Yellow)?;
    }
    queue!(out, cursor::MoveTo((2+cursor_col).min(width-1) as u16, composer_top+1+cursor_row as u16), style::ResetColor, cursor::Show)?;
    queue!(out, EndSynchronizedUpdate)?;
    out.flush()?;
    Ok(())
}

/// The model in Claude Code's user settings (`~/.claude/settings.json`), without a context suffix.
fn claude_code_model() -> Option<String> {
    use std::io::Read;
    let home = std::env::var_os("HOME")?;
    let file = std::fs::File::open(std::path::Path::new(&home).join(".claude/settings.json")).ok()?;
    let mut text = String::new();
    file.take(256 * 1024).read_to_string(&mut text).ok()?;
    let value: Value = serde_json::from_str(&text).ok()?;
    let model = value["model"].as_str()?.split('[').next()?.trim();
    (!model.is_empty() && model.len() <= 80 && model.bytes().all(|b| b.is_ascii_alphanumeric() || b"-._".contains(&b)))
        .then(|| model.to_owned())
}

/// One team member's latest `agent` event, for the live board.
pub(crate) struct AgentRow {
    pub run: u64,
    pub index: u64,
    pub member: String,
    pub route: String,
    pub title: String,
    pub status: String,
    pub line: String,
    pub elapsed_ms: u64,
    pub at: Instant,
}
pub(crate) static AGENTS: Mutex<Vec<AgentRow>> = Mutex::new(Vec::new());

/// The board of the newest team run, shown only while one of its members still runs.
fn agent_board(frame: usize, width: usize) -> Vec<(String, Color)> {
    const SPIN: [&str; 10] = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];
    let Ok(rows) = AGENTS.lock() else { return Vec::new() };
    let Some(run) = rows.iter().map(|row| row.run).max() else { return Vec::new() };
    let rows: Vec<&AgentRow> = rows.iter().filter(|row| row.run == run).collect();
    let running = rows.iter().filter(|row| row.status == "running").count();
    if running == 0 { return Vec::new(); }
    let mut board = vec![(format!("チーム · 実行中 {running} / {}", rows.len()), Color::DarkGrey)];
    for row in rows {
        let (mark, color, seconds) = match row.status.as_str() {
            "running" => (SPIN[(frame + row.index as usize) % SPIN.len()], Color::Cyan,
                (row.elapsed_ms + row.at.elapsed().as_millis() as u64) / 1000),
            "completed" => ("✓", Color::Green, row.elapsed_ms / 1000),
            _ => ("✗", Color::Red, row.elapsed_ms / 1000),
        };
        let mut text = format!("  {mark} {} · {} · {} · {}", row.member, row.route, row.title, compact_elapsed(seconds));
        if !row.line.is_empty() { text.push_str(" · "); text.push_str(&row.line); }
        board.push((clip(&safe(&text), width), color));
    }
    board
}

pub(super) static USAGE: Mutex<Option<(u64, u64)>> = Mutex::new(None);
/// Output tokens per second of the latest model reply that reported both.
pub(super) static LAST_TPS: Mutex<Option<f64>> = Mutex::new(None);
/// Percent remaining: the working context before compaction, and the weekly allowance.
pub(super) static METERS: Mutex<(Option<u64>, Option<u64>)> = Mutex::new((None, None));
pub(super) fn reset_context_meter() {
    if let Ok(mut meters) = METERS.lock() { meters.0 = None; }
}
fn meters() -> (Option<u64>, Option<u64>) { METERS.lock().map(|meters| *meters).unwrap_or((None, None)) }
/// A dedicated status row above the composer in both layouts.
fn paint_turn_status(out: &mut impl Write, y: u16, activity: Option<(&str, Instant)>, status: &str, frame: usize, width: usize) -> Result<()> {
    if let Some((label, since)) = activity { return paint_activity(out, y, frame, width, label, since); }
    if let Some(details) = status.strip_prefix("終了 0 · ").filter(|text| text.starts_with("完了 ")) {
        paint(out, 0, y, details, width, Color::Green)
    } else if matches!(status, "終了 0" | "終了 0 · 応答完了") {
        paint(out, 0, y, "完了", width, Color::Green)
    } else if status == "待機" {
        paint(out, 0, y, concat!("hrns ", env!("CARGO_PKG_VERSION"), " (", env!("HRNS_COMMIT"), ")"), width, Color::DarkGrey)
    } else {
        paint(out, 0, y, status, width, Color::Yellow)
    }
}

#[cfg(test)]
#[test]
fn turn_status_is_flush_left_and_only_success_is_done() {
    for (running, status, label, color) in [
        (false, "待機", concat!("hrns ", env!("CARGO_PKG_VERSION"), " (", env!("HRNS_COMMIT"), ")"), Color::DarkGrey),
        (true, "実行中", "⠋ 応答待ち", Color::Cyan),
        (false, "終了 0 · 応答完了", "完了", Color::Green),
        (false, "作業失敗", "作業失敗", Color::Yellow),
    ] {
        let mut expected = Vec::new();
        queue!(expected, cursor::MoveTo(0, 5), style::SetForegroundColor(color)).unwrap();
        expected.extend_from_slice(label.as_bytes());
        let mut actual = Vec::new();
        paint_turn_status(&mut actual, 5, running.then(|| ("応答待ち", Instant::now())), status, 0, 80).unwrap();
        assert!(actual.starts_with(&expected), "{actual:?}");
    }
}

fn paint_activity(out: &mut impl Write, y: u16, frame: usize, width: usize, phase: &str, since: Instant) -> Result<()> {
    const SPIN: [&str; 10] = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];
    let tail = format!(" · {} · esc で停止", compact_elapsed(since.elapsed().as_secs()));
    let available = width.saturating_sub(UnicodeWidthStr::width(tail.as_str()) + 2).max(1);
    let label = format!("{} {}", SPIN[frame % SPIN.len()], clip(phase, available));
    paint(out, 0, y, &label, width, Color::Cyan)?;
    let x = UnicodeWidthStr::width(label.as_str());
    if x < width { paint(out, x as u16, y, &tail, width - x, Color::DarkGrey)?; }
    Ok(())
}

pub(super) fn compact_elapsed(seconds: u64) -> String {
    match seconds {
        0..60 => format!("{seconds}秒"),
        60..3600 => format!("{}分{:02}秒", seconds / 60, seconds % 60),
        _ => format!("{}時間{:02}分", seconds / 3600, seconds % 3600 / 60),
    }
}

pub(super) fn tone_color(tone: Tone) -> Color {
    match tone {
        Tone::User => Color::Cyan, Tone::Assistant => Color::White,
        Tone::ToolStart => Color::Magenta, Tone::ToolOk => Color::Green,
        Tone::ToolPartial => Color::Yellow,
        Tone::ToolError => Color::Red, Tone::Warning => Color::Yellow,
        Tone::Info => Color::Grey, Tone::DiffAdd => Color::Green,
        Tone::DiffRemove => Color::Red, Tone::DiffHeader => Color::Cyan,
        Tone::Detail => Color::DarkGrey,
    }
}

#[derive(Clone, Copy)]
pub(super) struct ChatStyle { pub(super) fg: Color, pub(super) bg: Option<Color> }

pub(super) fn chat_rows(log: &VecDeque<LogLine>, width: usize) -> Vec<(String, ChatStyle)> {
    let mut rows=Vec::new();
    let mut code=false;
    for entry in log {
        if matches!(entry.tone,Tone::Detail) && !expanded() {continue;}
        let visible=entry.display_text();
        let (prefix,body)=visible.strip_prefix("  ").map_or(("",visible),|body|("  ",body));
        let trimmed=body.trim_start();
        if matches!(entry.tone,Tone::User) || entry.text.starts_with("◆ hrns") {code=false;}
        let fence=matches!(entry.tone,Tone::Assistant) && trimmed.starts_with("```");
        let display=if fence {
            if code {format!("{prefix}└─")}
            else {format!("{prefix}┌─ {}",trimmed.trim_start_matches('`').trim())}
        } else if matches!(entry.tone,Tone::Assistant) && code {
            format!("{prefix}{body}")
        } else if matches!(entry.tone,Tone::Assistant) && trimmed.starts_with('#')
            && trimmed.trim_start_matches('#').starts_with(' ') {
            format!("{prefix}{}",trimmed.trim_start_matches('#').trim_start())
        } else {visible.to_owned()};
        // One rule per speaker: a marker on the first line, continuation lines aligned under
        // its text, and one colour for the whole message. Tool activity sits deeper.
        let display=match entry.tone {
            Tone::User if entry.text.starts_with("あなた: ") => format!("› {display}"),
            Tone::Assistant if entry.text.starts_with("◆ hrns") => format!("● {display}"),
            Tone::ToolStart|Tone::ToolOk|Tone::ToolPartial|Tone::ToolError if entry.text.starts_with("  ") => format!("  {display}"),
            _ => display,
        };
        let style=match entry.tone {
            Tone::User => ChatStyle{fg:Color::White,bg:Some(Color::Rgb{r:25,g:42,b:57})},
            Tone::Assistant if fence => {
                code = !code;
                ChatStyle{fg:Color::Cyan,bg:None}
            },
            Tone::Assistant if code => ChatStyle{fg:Color::White,bg:None},
            Tone::Assistant if !entry.text.starts_with("◆ hrns") && trimmed.starts_with('#') =>
                ChatStyle{fg:Color::Cyan,bg:None},
            Tone::Assistant => ChatStyle{fg:Color::White,bg:None},
            _ => ChatStyle{fg:tone_color(entry.tone),bg:None},
        };
        for line in wrap_hanging(&display,width) {rows.push((line,style));}
    }
    rows
}

pub(super) fn paint_chat(out: &mut impl Write, y:u16, line:&str, width:usize, style:ChatStyle) -> Result<()> {
    if let Some(bg)=style.bg {
        queue!(out,cursor::MoveTo(1,y),style::SetBackgroundColor(bg))?;
        write!(out,"{}"," ".repeat(width+2))?;
        queue!(out,style::ResetColor)?;
    }
    paint(out,2,y,line,width,style.fg)
}

pub(super) fn paint(out: &mut impl Write, x: u16, y: u16, text: &str, width: usize, color: Color) -> Result<()> {
    queue!(out, cursor::MoveTo(x, y), style::SetForegroundColor(color))?;
    write!(out, "{}", clip(&safe(text), width))?;
    Ok(())
}
