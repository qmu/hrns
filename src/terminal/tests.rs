use super::*;

#[test]
fn successive_new_conversations_get_distinct_valid_names() {
    let names: BTreeSet<_> = (0..16).map(|_| fresh_session_name().unwrap()).collect();
    assert_eq!(names.len(), 16);
    assert!(names.iter().all(|name| name.len() <= 48 && crate::storage::valid_name(name)));
}


#[test]
fn session_picker_and_continue_ignore_non_conversation_journals() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let storage=crate::storage::Storage::open(&directory.0).unwrap();
    storage.append("conversation",&json!({"type":"user","text":"try"})).unwrap();
    storage.append("metrics",&json!({"type":"run_start"})).unwrap();
    assert_eq!(latest_session(&directory.0).as_deref(),Some("conversation"));
    let view=SessionView::open(&directory.0,"metrics").unwrap();
    assert_eq!(view.names,["conversation"]);
}

#[test]
fn continue_and_picker_find_a_conversation_with_a_large_first_instruction() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let storage = crate::storage::Storage::open(&directory.0).unwrap();
    storage.append("large", &json!({"type":"run_start"})).unwrap();
    storage.append("large", &json!({"type":"user","text":"x".repeat(68000)})).unwrap();
    assert_eq!(latest_session(&directory.0).as_deref(), Some("large"));
    assert_eq!(SessionView::open(&directory.0, "large").unwrap().names, ["large"]);
}

#[test]
fn finished_broker_process_removes_its_private_temporary_directory() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let temporary=directory.0.join("broker-temporary");
    fs::create_dir(&temporary).unwrap();
    fs::write(temporary.join("worker.json"),b"{}").unwrap();
    let child=Command::new("/usr/bin/true").process_group(0).spawn().unwrap();
    let process=Process{child,stopping:None,escalated:false,ask_input:None,
        failure_reason:Arc::new(Mutex::new(None)),temporary_directory:Some(temporary.clone()),turn_handoff:None};
    drop(process);
    assert!(!temporary.exists());
}

#[test]
fn queue_command_accepts_bounded_relative_schedule_in_either_flag_order() {
    for command in ["/queue --id nightly --in 10m Inspect source",
        "/queue --in 10m --id nightly Inspect source"] {
        let (id,delay,prompt,goal)=queue_command_parts(command).unwrap();
        assert_eq!(id.as_deref(),Some("nightly"));
        assert_eq!(delay,Some(600));
        assert_eq!(prompt,"Inspect source");
        assert!(goal.is_none());
    }
    assert_eq!(queue_command_parts("/queue -- --in is literal").unwrap().2,"--in is literal");
    for command in ["/queue --in 0m invalid","/queue --in 31d invalid",
        "/queue --in 10x invalid","/queue --in 秒 invalid",
        "/queue --in 1m --in 2m invalid","/queue --id one --id two invalid"] {
        assert!(queue_command_parts(command).is_err(),"{command}");
    }
    let due=SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs()+600;
    assert!(job_status(&json!({"status":"queued","not_before":due})).contains("予約（約10分後）"));
}

#[test]
fn jobs_rows_put_newest_active_first_and_archives_after() {
    let state=json!({"jobs":[{"id":"old","status":"queued"},
        {"id":"new","status":"running","usage":{"tokens":712,
            "estimated":false,"usage_complete":true}}],
        "recent_archives":[{"id":"archived","status":"returned","usage":{
            "tokens":900,"estimated":true,"usage_complete":false}}]});
    let rows=jobs_rows(&state).unwrap();
    assert_eq!(rows.iter().map(|row|row.0.as_str()).collect::<Vec<_>>(),
        ["new","old","archived"]);
    assert_eq!(rows.iter().map(|row|row.2).collect::<Vec<_>>(),[false,false,true]);
    assert!(rows[0].1.contains("712 tokens"));
    assert!(rows[1].1.contains("queued"));
    assert!(!rows[1].1.contains("tokens"));
    assert!(rows[2].1.contains("900 tokens（推定・一部未計上）"));
}

#[test]
fn jobs_budget_reports_reservations_without_claiming_a_spend_cap() {
    let capped=jobs_budget_line(&json!({"reserved":12,"limit":40,"refunded":7,"status":"exhausted"}));
    assert!(capped.contains("12/40"));
    assert!(capped.contains("未使用返還 7"));
    assert!(capped.contains("上限到達"));
    assert!(capped.contains("トークン・請求額とは別"));
    assert!(jobs_budget_line(&json!({"reserved":2,"limit":0,"refunded":0})).contains("2/無制限"));
    let tokens=jobs_token_budget_line(&json!({"reserved":120,"limit":200,
        "refunded":40,"overshoot":5,"status":"exhausted"}));
    assert!(tokens.contains("120/200") && tokens.contains("超過 5") && tokens.contains("上限到達"));
    let blocked=json!({"reserved":120,"limit":0,"status":"accounting_blocked"});
    assert!(jobs_budget_line(&blocked).contains("計数上限超過のため新規実行停止"));
    assert!(jobs_token_budget_line(&blocked).contains("計数上限超過のため新規実行停止"));
    let usage=jobs_usage_line(&json!({"recorded_jobs":1,"requests":3,"tokens":42,
        "estimated":true,"incomplete_jobs":1,"unreported_jobs":0,"historical_unknown":true}));
    assert!(usage.contains("42 tokens"));
    assert!(usage.contains("推定を含む · 未計上あり"));
    assert!(usage.contains("請求額ではない"));
}

#[test]
fn slash_completion_respects_cursor_and_running_commands() {
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let args = Args::parse_from(["--root", &root.0.to_string_lossy()]
        .map(str::to_owned).into_iter()).unwrap().unwrap();
    let conversation = crate::interactive::Conversation::for_test(args);
    let mut status=Input::new("/stat".into());
    assert_eq!(complete_slash(&mut status, true, &conversation),None);
    assert_eq!(status.text,"/status");
    let mut queue=Input::new("/que".into());
    assert!(complete_slash(&mut queue, true, &conversation).is_some());
    assert_eq!(queue.text,"/queue");
    let mut note=Input::new("/queue-n".into());
    assert_eq!(complete_slash(&mut note, true, &conversation),None);
    assert_eq!(note.text,"/queue-note ");
    let mut quit=Input::new("/qui".into());
    assert!(complete_slash(&mut quit, true, &conversation).unwrap().contains("一致する"));
    assert_eq!(quit.text,"/qui");
    assert_eq!(complete_slash(&mut quit, false, &conversation),None);
    assert_eq!(quit.text,"/quit");
    let mut middle=Input::new("/status".into());middle.cursor=3;
    assert_eq!(complete_slash(&mut middle, false, &conversation),None);
    assert_eq!(middle.text,"/status");
    let mut ambiguous=Input::new("/jo".into());
    assert_eq!(complete_slash(&mut ambiguous, false, &conversation),Some("候補: /jobs  /job".into()));
    assert_eq!(ambiguous.text,"/job");
}

#[test]
fn harness_progress_names_stage_and_failed_round() {
    let event=json!({"report":"csv-training/main-3/report.json","round":2,
        "status":"evaluated","passed":0,"total":1});
    assert_eq!(harness_round_line(&event),"csv-training · Lua候補 2: 不合格 (0/1)");
}

#[test]
fn local_job_command_handles_usage_and_disconnected_queue() {
    let mut detail = None;
    let mut log = VecDeque::new();
    for command in ["/jobs", "/job-other", "hello"] {
        assert!(!begin_job(command, None, &mut detail, &mut log));
    }
    for command in ["/job", "/job   ", "/job one two", "/job\tone"] {
        assert!(begin_job(command, None, &mut detail, &mut log));
        assert!(detail.is_none());
    }
    assert_eq!(log.len(), 4);
}

#[test]
fn source_find_reaches_later_lines_and_long_line_matches() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let root = &directory.0;
    let text = format!("{}match_on_long_line\n{}",
        "漢".repeat(2000),
        (2..=250).map(|line| format!("line_{line:03}\n")).collect::<String>());
    std::fs::write(root.join("source.txt"), text).unwrap();
    let mut view = open_local_file(root, "source.txt").unwrap();
    let mut pager = view.file.take().unwrap();
    assert!(pager.find(&mut view, "line_181").unwrap());
    assert!(view.lines.first().unwrap().contains("181  line_181"));
    let before = (pager.current, pager.pages.clone(), view.lines.clone());
    assert!(!pager.find(&mut view, "absent_marker").unwrap());
    assert_eq!((pager.current, pager.pages.clone(), view.lines.clone()), before);
    assert!(pager.find(&mut view, "match_on_long_line").unwrap());
    assert!(view.lines.first().unwrap().contains("1  "));
    assert!(view.lines.first().unwrap().contains("match_on_long_line"));
    for query in ["", "\n", &"x".repeat(1025)] {
        assert!(pager.find(&mut view, query).is_err());
    }
}

#[test]
fn source_find_repeating_query_advances_to_next_match() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let root = &directory.0;
    let source = (1..=220).map(|line| format!("// line {line:03} {}\n",
        if line == 20 || line == 180 { "repeat_needle" } else { "other" }))
        .collect::<String>();
    std::fs::write(root.join("source.rs"), source).unwrap();
    let mut view = open_local_file(root, "source.rs").unwrap();
    let mut pager = view.file.take().unwrap();
    assert!(pager.find(&mut view, "repeat_needle").unwrap());
    assert!(view.lines.first().unwrap().contains("20  // line 020 repeat_needle"));
    assert!(pager.find(&mut view, "repeat_needle").unwrap());
    assert!(view.lines.first().unwrap().contains("180  // line 180 repeat_needle"));
    assert!(pager.find(&mut view, "repeat_needle").unwrap());
    assert!(view.lines.first().unwrap().contains("20  // line 020 repeat_needle"));
    assert!(pager.find_direction(&mut view, "repeat_needle", true).unwrap());
    assert!(view.lines.first().unwrap().contains("180  // line 180 repeat_needle"));
    assert!(pager.find_direction(&mut view, "repeat_needle", true).unwrap());
    assert!(view.lines.first().unwrap().contains("20  // line 020 repeat_needle"));
    assert!(pager.find(&mut view, "// line 020").unwrap());
    assert!(view.lines.first().unwrap().contains("20  // line 020 repeat_needle"));
}

#[test]
fn report_pager_keeps_confined_path_rejections() {
    use std::os::unix::fs::symlink;
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let root = &directory.0;
    std::fs::write(root.join("source"), "secret\nsecond\n").unwrap();
    symlink(root.join("source"), root.join("link")).unwrap();
    std::fs::hard_link(root.join("source"), root.join("hard")).unwrap();
    std::fs::create_dir(root.join(".hrns")).unwrap();
    std::fs::write(root.join(".hrns/private"), "secret\nsecond\n").unwrap();
    let absolute = root.join("source").display().to_string();
    for path in ["../source", "link", "hard", ".hrns/private", &absolute] {
        assert!(open_local_file(root, path).is_err(), "{path}");
    }
}

#[test]
fn forward_delete_removes_one_grapheme_and_is_noop_at_end() {
    for grapheme in ["a", "漢", "e\u{301}", "👩‍👩‍👧‍👦", "🇯🇵", "\n"] {
        let mut input = Input::new(format!("前{grapheme}後"));
        input.cursor = "前".len();
        input.killed = Some("saved".into());
        input.delete();
        assert_eq!(input.text, "前後", "{grapheme:?}");
        assert_eq!(input.cursor, "前".len());
        assert_eq!(input.killed.as_deref(), Some("saved"));
    }
    let mut input = Input::new("e\u{301}👩‍💻".into());
    let end = input.text.len();
    input.delete();
    assert_eq!(input.text, "e\u{301}👩‍💻");
    assert_eq!(input.cursor, end);
    let mut empty = Input::default();
    empty.delete();
    assert_eq!(empty.text, "");
    assert_eq!(empty.cursor, 0);
}
#[test]
fn latest_run_final_distinguishes_new_unfinished_work_from_old_done() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root = directory.0.clone();
    let storage = crate::storage::Storage::open(&args.root).unwrap();
    storage.append("main", &json!({"type":"run_start"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::InProgress));
    storage.append("main", &json!({"type":"done","text":"first"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::Completed));
    let next_start = fs::metadata(args.root.join(".hrns/main.jsonl")).unwrap().len();
    assert_eq!(latest_run_state_from(&args, next_start).unwrap(), None);
    storage.append("main", &json!({"type":"run_start"})).unwrap();
    storage.append("main", &json!({"type":"done","status":"answered","text":"answer"})).unwrap();
    assert_eq!(latest_run_state_from(&args, next_start).unwrap(), Some(RunFinal::Answered));
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::Answered));
    assert_eq!(restored_session_status(&args), "待機");
    storage.append("main", &json!({"type":"run_start"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::InProgress));
    storage.append("main", &json!({"type":"queue_yield","id":"queued-work"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::Queued));
    storage.append("main", &json!({"type":"run_start"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::InProgress));
    storage.append("main", &json!({"type":"done","status":"partial","text":"unfinished"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::Partial));
    assert!(restored_session_status(&args).contains("一部完了 · コメントを送信"));
    assert_eq!(latest_run_state(&args).unwrap().map(RunFinal::finished), Some(true));
    storage.append("main", &json!({"type":"run_start"})).unwrap();
    storage.append("main", &json!({"type":"done","status":"blocked","text":"blocked"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::Blocked));
    assert!(restored_session_status(&args).contains("作業保留 · コメントを送信"));
    storage.append("main", &json!({"type":"run_start"})).unwrap();
    storage.append("main", &json!({"type":"done","status":"failed","text":"failed"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::Failed));
    assert!(restored_session_status(&args).contains("作業失敗 · コメントを送信"));
    storage.append("main", &json!({"type":"run_start"})).unwrap();
    storage.append("main", &json!({"type":"done","status":"unexpected","text":"bad"})).unwrap();
    assert_eq!(latest_run_state(&args).unwrap(), Some(RunFinal::Unknown));
    assert_eq!(latest_run_state(&args).unwrap().map(RunFinal::finished), Some(false));
    let note = worker_exit_line(&json!({"exit_code":1,"interrupted":false,"final_event":false}));
    assert!(note.contains("最終回答は記録されていません"));
    assert!(note.contains("新しいコメント"));
}
#[test]
fn status_line_explains_configured_per_turn_budget() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root = directory.0.clone();
    let config = Config::default();
    let line = status_line(&args, &config, false).unwrap();
    assert!(line.contains("1回の作業上限 40 requests / 100000 tokens（送信前判定）"));
    assert!(line.contains("直接 exec 有効 · 子ワーカー exec 不可（隔離 executor 未設定）"));
    let mut configured = config.clone();
    configured.executor_socket = Some(std::path::PathBuf::from("/tmp/hrns-test-executor.sock"));
    assert!(status_line(&args, &configured, false).unwrap().contains("子ワーカー exec 有効"));
    configured.executor_socket = None;
    configured.docker = json!({"program":"/usr/bin/docker",
        "images":[format!("sha256:{}", "a".repeat(64))]});
    assert!(status_line(&args, &configured, false).unwrap()
        .contains("子ワーカー exec 有効（宣言ファイル + Docker）"));
    configured.max_subagents = 0;
    assert!(status_line(&args, &configured, false).unwrap().contains("子ワーカー exec 不可（委譲予算 0）"));
    args.allow_exec = false;
    assert!(status_line(&args, &configured, false).unwrap().contains("直接 exec 無効 · 子ワーカー exec 無効"));
    assert!(status_line(&args, &config, true).unwrap().contains("作業 実行中"));
}
#[test]
fn queue_status_marks_policy_wait_as_part_of_queued_work() {
    let snapshot=json!({"owner_active":true,"owner_lease_active":true,"jobs":[
        {"status":"queued","waiting_for_parent_policy":true},
        {"status":"queued","waiting_for_parent_policy":false},
        {"status":"running"},
        {"status":"unknown"}
    ]});
    assert_eq!(queue_status_line(&snapshot),
        " · 常時稼働親 稼働中 · ジョブ 待機 2（うち親設定待ち 1） / 実行 1 / 未確定 1");
    let stopped=json!({"owner_active":false,"owner_lease_active":false,"jobs":[
        {"status":"running"},{"status":"queued"}
    ]});
    assert_eq!(queue_status_line(&stopped),
        " · 常時稼働親 停止中 · ジョブ 待機 1 / 実行 0 / 未確定 1");
}
#[test]
fn worker_exit_keeps_only_known_failure_reason_codes() {
    assert_eq!(classify_worker_error(" runtime error: model token budget exhausted"), Some("token_budget"));
    assert_eq!(classify_worker_error(" model request budget exhausted"), Some("request_budget"));
    assert_eq!(classify_worker_error(" agent turn budget exhausted; session saved"), Some("turn_budget"));
    assert_eq!(classify_worker_error(" provider output token limit reached; partial output discarded"), Some("output_limit"));
    assert_eq!(classify_worker_error(" provider stream failed; not retried"), Some("provider_transport"));
    assert_eq!(classify_worker_error(" provider transport failure or timeout; request was not retried"), Some("provider_transport"));
    assert_eq!(classify_worker_error("Provider usage limit reached; automatic retries stopped. Work is incomplete; inspect saved results and provider usage settings before continuing."),Some("provider_usage_limit"));
    let stopped=worker_exit_line(&json!({"exit_code":1,"reason_code":"provider_usage_limit","final_event":true,"final_status":"partial"}));
    assert!(stopped.contains("自動再試行は行っていません") && stopped.contains("記録は保存済み"));
    assert_eq!(classify_worker_error(" private provider error"), None);
    let line = worker_exit_line(&json!({"exit_code":1,"interrupted":false,
        "final_event":false,"reason_code":"token_budget"}));
    assert!(line.contains("トークン予算に達しました"));
    assert!(line.contains("新しいコメント"));
    let limited = worker_exit_line(&json!({"exit_code":1,"interrupted":false,
        "final_event":false,"reason_code":"output_limit"}));
    assert!(limited.contains("生成上限"));
    let partial = worker_exit_line(&json!({"exit_code":1,"interrupted":false,
        "final_event":true,"final_status":"partial"}));
    assert!(partial.contains("一部完了の記録は保存済み"));
}
#[test]
fn edit_rows_count_changed_lines() {
    let one = json!({"path":"src/a.rs","old":"a\nb\nc","new":"a\nB\nc"});
    assert_eq!(edit_summary(&one).unwrap(), "src/a.rs (+1 −1)");
    let many = json!({"changes":[{"path":"x","old":"1","new":"1\n2\n3"},{"path":"x","old":"z","new":""},{"path":"y","old":"","new":"q"}]});
    assert_eq!(edit_summary(&many).unwrap(), "x (+2 −1), y (+1 −0)");
    let patch = json!({"path":"t.rs","patch":"@@ -1 +1,2 @@\n-a\n+b\n+c\n d"});
    assert_eq!(edit_summary(&patch).unwrap(), "t.rs (+2 −1)");
}
#[test]
fn mention_completes_a_unique_path() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let root = directory.0.clone();
    assert!(Command::new("git").arg("-C").arg(&root).args(["init", "-q"]).status().unwrap().success());
    fs::create_dir(root.join("src")).unwrap();
    fs::write(root.join("src/alpha.rs"), "").unwrap();
    fs::write(root.join("beta.txt"), "").unwrap();
    let mut input = Input::new("look at @alp".into());
    assert_eq!(complete_mention(&mut input, &root), Some(None));
    assert_eq!(input.text, "look at @src/alpha.rs ");
    let mut plain = Input::new("no mention".into());
    assert_eq!(complete_mention(&mut plain, &root), None);
    fs::write(root.join("screen shot.png"), "").unwrap();
    let mut spaced = Input::new("see @screen".into());
    assert_eq!(complete_mention(&mut spaced, &root), Some(None));
    assert_eq!(spaced.text, "see @\"screen shot.png\" ", "a path with a space is quoted");
}
#[test]
fn chat_wrap_keeps_indent_and_words() {
    let rows = wrap_hanging("  alpha beta gamma delta", 14);
    assert_eq!(rows, vec!["  alpha beta", "  gamma delta"]);
    assert_eq!(wrap_hanging("◆ hrns  日本語の文章です", 20), vec!["◆ hrns  日本語の文章", "        です"]);
    assert_eq!(wrap_hanging("abcdefghij", 4), vec!["abcd", "efgh", "ij"]);
}
#[test]
fn assistant_usage_stays_out_of_history() {
    let tool_only = json!({"message":{"content":"","tool_calls":[{"id":"call"}]},
        "requests":3,"tokens":15022,"estimated_total_tokens":false});
    assert_eq!(assistant_line(&tool_only), "");
    assert_eq!(*USAGE.lock().unwrap(), Some((3, 15022)));
    let answer = json!({"message":{"content":"Done."},"requests":4,"tokens":24770,"telemetry":{"output_tps":41.5}});
    assert_eq!(assistant_line(&answer), "◆ hrns  Done.");
    assert_eq!(*LAST_TPS.lock().unwrap(), Some(41.5));
    assert_eq!(assistant_line(&json!({"message":{"refusal":"Cannot proceed."}})),
        "◆ hrns  Cannot proceed.");
}
#[test]
fn home_end_stay_on_logical_lines_at_every_grapheme_boundary() {
    // Shared by Home/End and Ctrl+A/E; include empty edges and a long line.
    let multiline=format!("\nfirst\n漢e\u{301}👩‍👩‍👧‍👦🇯🇵{}終\n\nlast\n", "x".repeat(110));
    for text in ["", "single", multiline.as_str()] {
        for cursor in text.grapheme_indices(true).map(|(index,_)|index)
            .chain(std::iter::once(text.len())) {
            let start=text[..cursor].rfind('\n').map_or(0,|index|index+1);
            let end=cursor+text[cursor..].find('\n').unwrap_or(text.len()-cursor);
            for to_end in [false,true] {
                let mut input=Input::new(text.into());
                input.cursor=cursor;
                input.preferred_col=Some(7);
                input.killed=Some("saved".into());
                for _ in 0..2 {
                    if to_end {input.line_end()} else {input.line_start()}
                    assert_eq!(input.cursor,if to_end {end} else {start});
                    assert!(text.is_char_boundary(input.cursor));
                    assert!(input.cursor==text.len() || text.grapheme_indices(true)
                        .any(|(index,_)|index==input.cursor));
                    assert_eq!(input.preferred_col,None);
                    assert_eq!(input.killed.as_deref(),Some("saved"));
                    assert_eq!(input.text,text);
                }
            }
        }
    }
}
#[test]
fn home_end_ignore_visual_wrapping_and_allow_grapheme_editing() {
    let mut input=Input::new("first\n漢e\u{301}👩‍👩‍👧‍👦終\nlast".into());
    input.cursor="first\n漢e\u{301}".len();
    assert!(input.vertical(1,4));
    input.line_start();
    assert_eq!(input.cursor,"first\n".len());
    input.delete();
    input.insert("新");
    input.line_end();
    input.backspace();
    input.insert("末");
    assert_eq!(input.take(),"first\n新e\u{301}👩‍👩‍👧‍👦末\nlast");
    assert_eq!(input.cursor,0);
}
#[test]
fn line_deletion_preserves_newlines_and_grapheme_boundaries() {
    let mut input=Input::new("first\n漢字😊mid終端\nlast".into());
    input.cursor="first\n漢字😊mid".len();
    input.delete_line_left();
    assert_eq!(input.text,"first\n終端\nlast");
    assert_eq!(input.cursor,"first\n".len());
    input.delete_line_left();
    assert_eq!(input.text,"first\n終端\nlast");
    input.insert("新");
    input.delete_line_right();
    input.delete_line_right();
    assert_eq!(input.text,"first\n新\nlast");
    assert_eq!(input.cursor,"first\n新".len());
}
#[test]
fn yank_restores_last_nonempty_line_deletion_at_cursor() {
    let original="first\n漢字😊mid終端";
    let mut input=Input::new(original.into());
    input.delete_line_left();
    assert_eq!(input.text,"first\n");
    input.delete_line_left(); // Empty deletion leaves the last saved text intact.
    input.yank();
    assert_eq!(input.text,original);
    input.left();input.left();
    input.delete_line_right();
    assert_eq!(input.text,"first\n漢字😊mid");
    input.delete_line_right();
    input.yank();
    assert_eq!(input.text,original);
    assert_eq!(input.cursor,original.len());
    assert_eq!(input.take(),original);
    input.yank();
    assert!(input.text.is_empty());
}
#[test]
fn word_kill_yanks_exact_utf8_at_cursor_and_preserves_empty_kills() {
    for deleted in ["e\u{301}lan, 日本語 👩‍💻 \t\n", "👩‍👩‍👧‍👦🇯🇵!\n", "word"] {
        let original=format!("{deleted}tail");
        let mut input=Input::new(original.clone());
        input.cursor=deleted.len();
        // The existing word rule removes the last word plus trailing nonwords.
        let end=input.cursor;
        input.word_left();
        let start=input.cursor;
        let expected=original[start..end].to_owned();
        input.cursor=end;
        input.preferred_col=Some(7);
        input.delete_word_left();
        assert_eq!(input.killed.as_deref(),Some(expected.as_str()));
        assert_eq!(input.cursor,start);
        assert_eq!(input.preferred_col,None);
        assert_eq!(input.text,format!("{}tail",&original[..start]));
        input.yank();
        assert_eq!(input.text,original);
        assert_eq!(input.cursor,end);
        input.cursor=0;
        input.delete_word_left();
        assert_eq!(input.killed.as_deref(),Some(expected.as_str()));
        input.yank();
        assert_eq!(input.text,format!("{expected}{original}"));
        assert_eq!(input.cursor,expected.len());
    }
    let mut input=Input::default();
    input.delete_word_left();
    assert_eq!(input.killed,None);
}
#[test]
fn word_and_line_kills_share_the_last_nonempty_yank_buffer() {
    let mut input=Input::new("saved".into());
    input.delete_line_left();
    input.delete_word_left();
    input.yank();
    assert_eq!(input.text,"saved");
    input.insert(" new");
    input.delete_word_left();
    assert_eq!(input.killed.as_deref(),Some("new"));
    input.delete_line_right(); // No-op Ctrl+K must preserve Ctrl+W's text.
    input.yank();
    assert_eq!(input.text,"saved new");
    input.line_start();
    input.delete_line_right();
    input.delete_word_left();
    input.yank();
    assert_eq!(input.text,"saved new");
}
#[test]
fn model_preview_reaches_tui_before_completion_event() {
    let bytes=[
        json!({"event":{"type":"model_preview","delta":"first 雪"}}),
        json!({"event":{"type":"model_activity","phase":"finished","ok":true,"elapsed_ms":1}}),
    ].into_iter().map(|row|format!("{row}\n")).collect::<String>();
    let (tx,rx)=mpsc::sync_channel(8);
    output(io::Cursor::new(bytes),tx,false,None,None);
    assert!(matches!(rx.recv().unwrap(),WorkerMessage::Preview(delta) if delta=="first 雪"));
    assert!(matches!(rx.recv().unwrap(),WorkerMessage::PreviewDone));
}
#[test]
fn long_streamed_tool_output_keeps_conversation_preview_bounded() {
    let mut rows = Vec::new();
    rows.push(json!({"event":{"type":"tool_start","name":"exec","display":"many lines"}}));
    for _ in 0..12 {
        rows.push(json!({"event":{"type":"tool_output","stream":"stdout",
            "text":"line of output\n".repeat(60)}}));
    }
    rows.push(json!({"event":{"type":"tool_output","stream":"stderr",
        "text":"late failure context"}}));
    rows.push(json!({"event":{"type":"tool_end","name":"exec","result":"exit_code=0 timed_out=false truncated=false\nstdout:\nfull result","is_error":false}}));
    let bytes = rows.into_iter().map(|row| format!("{row}\n")).collect::<String>();
    let (tx, rx) = mpsc::sync_channel(32);
    output(io::Cursor::new(bytes), tx, false, None, None);
    let mut details = Vec::new();
    let shown: Vec<String> = rx.iter().filter_map(|message|match message {
        WorkerMessage::Line(line)|WorkerMessage::Tool(_,line)=>Some(line),WorkerMessage::TurnStats(_)|WorkerMessage::Preview(_)|WorkerMessage::PreviewDone
            |WorkerMessage::Activity(_)|WorkerMessage::QueuedJob(_,_)|WorkerMessage::Ask(_)|WorkerMessage::McpRefreshed(_)|WorkerMessage::Agents=>None,
        #[cfg(target_os="macos")]
        WorkerMessage::Desktop(_)=>panic!("unexpected desktop event"),
        WorkerMessage::Detail(text)=>{details.push(text);None}}).collect();
    // The finished tool's output waits, hidden, for Ctrl+O.
    assert_eq!(details.len(), 1);
    assert!(details[0].contains("full result"));
    // Live output never enters the history: only the start and the result rows stay.
    assert_eq!(shown.len(), 2, "{shown:?}");
    assert!(shown.iter().all(|line| line.len() < 300));
    assert!(shown.last().unwrap().contains("✓ exec"));
}
#[test]
fn conversation_scroll_stays_on_reading_position_as_output_arrives() {
    assert_eq!(preserve_history_scroll(0, 12, 16), 0);
    assert_eq!(preserve_history_scroll(5, 12, 16), 9);
    assert_eq!(preserve_history_scroll(9, 16, 12), 5);
    assert_eq!(preserve_history_scroll(3, 16, 10), 0);
}
#[test]
fn long_paste_keeps_bounded_utf8_prefix_and_reports_truncation() {
    let mut input=Input::new("x".repeat(16382));
    input.cursor=1;
    assert!(!input.insert("あbc"));
    assert_eq!(input.text.len(),16382);
    assert_eq!(input.cursor,1);
    assert!(!input.insert("bcde"));
    assert_eq!(input.cursor,3);
    assert_eq!(&input.text[..3],"xbc");
    assert_eq!(input.text.len(),16384);
}
#[test]
fn stopping_tui_worker_terminates_its_process_group() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let marker = directory.0.join("escaped");
    let ready = directory.0.join("ready");
    let child = Command::new("/bin/sh")
        .args(["-c", "(sleep 1; printf escaped > \"$1\") & printf ready > \"$2\"; wait", "sh"])
        .arg(&marker)
        .arg(&ready)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .process_group(0)
        .spawn()
        .unwrap();
    let mut process = Process { child, stopping: None, escalated: false,
        failure_reason: Arc::new(Mutex::new(None)), temporary_directory:None, turn_handoff:None, ask_input:None };
    let deadline = Instant::now() + Duration::from_secs(2);
    while !ready.exists() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(10));
    }
    assert!(ready.exists());
    process.stop();
    let deadline = Instant::now() + Duration::from_secs(2);
    while process.poll().unwrap().is_none() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(10));
    }
    assert!(process.poll().unwrap().is_some());
    std::thread::sleep(Duration::from_millis(1200));
    assert!(!marker.exists(), "a command in the worker's process group kept running");
}
#[test]
fn job_refresh_failure_preserves_saved_body_and_scroll() {
    let mut view = DetailView::job("work".into(), &json!({"status":"queued","response":"saved"}));
    view.scroll = 3;
    view.refresh_job(None, 80, 24);
    assert!(view.status.contains("更新失敗"));
    assert!(view.status.contains("未接続"));
    assert_eq!(view.lines, ["saved"]);
    assert_eq!(view.scroll, 3);
    assert_eq!(view.job_id.as_deref(), Some("work"));
}
#[test]
fn job_detail_identifies_the_recorded_owner_without_guessing_legacy_jobs() {
    let known=DetailView::job("one".into(),&json!({"status":"unknown",
        "owner_node_id":"pi_a","owner_generation":3,"reason":"owner stopped"}));
    assert!(known.lines.iter().any(|line|line.contains("実行親: 世代 3 · ノード pi_a")));
    let legacy=DetailView::job("old".into(),&json!({"status":"unknown","reason":"owner stopped"}));
    assert!(!legacy.lines.iter().any(|line|line.contains("実行親:")));
}

#[test]
fn non_job_detail_refresh_is_noop() {
    let mut view = DetailView::new("file or search".into(), "saved".into(), "body");
    view.scroll = 2;
    view.refresh_job(None, 80, 24);
    assert_eq!(view.status, "saved");
    assert_eq!(view.lines, ["body"]);
    assert_eq!(view.scroll, 2);
    assert!(view.job_id.is_none());
}

#[test]
fn job_status_exposes_pipeline_and_harness_outcomes() {
    let waiting=json!({"status":"queued","waiting_for_parent_policy":true});
    assert_eq!(job_status(&waiting),"queued · 実行親の設定待ち");
    assert!(DetailView::job("waiting".into(),&waiting).lines.iter()
        .any(|line|line.contains("投入時と同じ設定の親が必要")));
    assert_eq!(job_status(&json!({"status":"returned","pipeline_outcome":"blocked"})),
        "returned · pipeline blocked");
    assert_eq!(job_status(&json!({"status":"returned","harness_outcome":"failed"})),
        "returned · harness failed");
    assert_eq!(job_status(&json!({"status":"returned","agent_outcome":"partial"})),
        "returned · agent partial");
    assert_eq!(job_status(&json!({"status":"unknown","recorded_status":"running",
        "pipeline_outcome":"completed"})),"unknown · 効果不明");
    let plan=json!({"status":"returned","repair_chain_outcome":"plan_ready",
        "pipeline_intents":["runs/a/report.json"],
        "pipeline_reports":["runs/a/report.json"],
        "repair_plans":[{"path":"repaired.json",
        "sha256":"a".repeat(64),"pipeline_report":"runs/a/report.json",
        "harness_report":"training/a/report.json"}]});
    assert!(job_status(&plan).contains("修復計画あり"));
    assert!(!job_status(&plan).contains("未実行"));
    assert!(DetailView::job("work".into(),&plan).lines.iter()
        .any(|line|line.contains("repaired.json")));
    assert_eq!(auto_job_summary("work",&plan)["repair_plan_count"],1);
    let summary=auto_job_summary("work",&plan);
    assert_eq!(summary["repair_plans"][0]["pipeline_report"],"runs/a/report.json");
    assert_eq!(summary["repair_plans"][0]["harness_report"],"training/a/report.json");
    let paused=json!({"status":"returned","repair_effects_reason":"stopped_image",
        "pipeline_intents":["runs/a/report.json"],
        "pipeline_reports":["runs/a/report.json"],
        "repair_plans":[{"path":"repaired.json","sha256":"a".repeat(64),
            "pipeline_report":"runs/a/report.json","harness_report":"training/a/report.json"}]});
    assert_eq!(auto_job_summary("work",&paused)["repair_effects_reason"],"stopped_image");
    assert!(repair_ready(&auto_job_summary("work",&plan)));
    let mut interrupted=plan.clone();
    interrupted["status"]=json!("unknown");
    let interrupted_summary=auto_job_summary("work",&interrupted);
    assert!(!repair_ready(&interrupted_summary));
    assert_eq!(interrupted_summary["repair_plans"][0]["requires_explicit_run"],false);
    assert!(!auto_completion_prompt(&interrupted_summary.to_string(),repair_ready(&interrupted_summary))
        .contains("queue_repaired_pipeline with source_job promptly"));
    let incomplete=json!({"status":"returned","repair_chain_outcome":"plan_ready",
        "repair_plans":[{"path":"repaired.json","sha256":"a".repeat(64),
            "pipeline_report":"runs/a/report.json","harness_report":"training/a/report.json"}]});
    assert!(!repair_ready(&auto_job_summary("work",&incomplete)));
    assert!(DetailView::job("work".into(),&paused).lines.iter()
        .any(|line|line.contains("自動再開を保留")));
    assert!(auto_completion_prompt(&summary.to_string(),true)
        .contains("queue_repaired_pipeline with source_job promptly"));
    assert!(!auto_completion_prompt("{}",false).contains("queue_repaired_pipeline"));
    let submitted=json!({"status":"returned","repair_chain_outcome":"plan_ready",
        "pipeline_intents":["runs/a/report.json"],
        "pipeline_reports":["runs/a/report.json"],
        "repair_plans":[{"path":"repaired.json","sha256":"a".repeat(64),
            "pipeline_report":"runs/a/report.json","harness_report":"training/a/report.json"}],
        "repair_followups":[{"id":"follow","status":"queued"}]});
    let submitted_summary=auto_job_summary("work",&submitted);
    assert!(job_status(&submitted).contains("修復後続ジョブあり"));
    assert!(!job_status(&submitted).contains("修復計画あり"));
    assert_eq!(submitted_summary["repair_followup_submitted"],true);
    assert!(!repair_ready(&submitted_summary));
    assert_eq!(submitted_summary["repair_plans"][0]["requires_explicit_run"],false);
    assert!(!DetailView::job("work".into(),&submitted).lines.iter()
        .any(|line|line.contains("/pipeline --repair")));
    assert!(auto_completion_prompt(&submitted_summary.to_string(),false)
        .contains("follow its recorded job"));
    assert_eq!(job_status(&json!({"status":"unknown"})), "unknown · 効果不明");
    let failed = json!({"status":"failed","error":"broker unavailable"});
    assert!(job_notice("work", &failed).contains("failed · broker unavailable"));
    assert_eq!(DetailView::job("work".into(), &failed).lines, ["broker unavailable"]);
    let measured=json!({"status":"returned","response":"done","usage":{
        "requests":3,"tokens":712,"estimated":false}});
    assert_eq!(DetailView::job("work".into(),&measured).lines[0],
        "使用量: 3 requests / 712 tokens");
}

#[test]
fn automatic_repair_summary_reads_only_bounded_stopped_browser_evidence() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    fs::create_dir_all(directory.0.join("runs")).unwrap();
    fs::write(directory.0.join("runs/report.json"),json!({
        "stopped_at":"download","steps":[{"id":"download","status":"partial",
            "executor_receipts":[{"surface":"browser","browser_failure_kind":"selector_not_found",
                "browser_stopped_at":6,"browser_completed_ops":["navigate","fill","click"],
                "browser_failed_op":"fill","browser_selector_preflight_no_effect":true,
                "outcome_unknown":true,"stdout":"private-canary"}]}]
    }).to_string()).unwrap();
    let result=json!({"pipeline_reports":["runs/report.json"]});
    let evidence=auto_stopped_browser_receipt(&directory.0,&result).unwrap();
    assert_eq!(evidence["completed_ops"],json!(["navigate","fill","click"]));
    assert_eq!(evidence["failed_op"],"fill");
    assert_eq!(evidence["selector_preflight_no_effect"],true);
    assert_eq!(evidence["outcome_unknown"],true);
    assert!(!evidence.to_string().contains("private-canary"));
    fs::write(directory.0.join("runs/report.json"),json!({
        "stopped_at":"download","steps":[{"id":"download","status":"partial",
            "executor_receipts":[{"surface":"browser","browser_failure_kind":"selector_not_found",
                "browser_completed_ops":["private-canary"],"browser_failed_op":"private-canary",
                "browser_selector_preflight_no_effect":true}]}]
    }).to_string()).unwrap();
    let forged=auto_stopped_browser_receipt(&directory.0,&result).unwrap();
    assert!(forged["completed_ops"].is_null());
    assert!(forged["failed_op"].is_null());
    assert!(!forged.to_string().contains("private-canary"));
}

#[test]
fn automatic_repair_summary_bounds_local_step_and_training_evidence() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    fs::create_dir_all(directory.0.join("runs")).unwrap();
    fs::create_dir_all(directory.0.join("training")).unwrap();
    fs::create_dir_all(directory.0.join("runs/invoices-1/extract")).unwrap();
    let plugin_one="return 1";
    let plugin_two="return 2";
    fs::write(directory.0.join("runs/invoices-1/extract/plugin-1.lua"),plugin_one).unwrap();
    fs::write(directory.0.join("runs/invoices-1/extract/plugin-2.lua"),plugin_two).unwrap();
    let sha_one=format!("{:x}",Sha256::digest(plugin_one));
    let sha_two=format!("{:x}",Sha256::digest(plugin_two));
    fs::write(directory.0.join("runs/report.json"),json!({
        "run":"runs/invoices-1","stopped_at":"extract",
        "steps":[{"id":"extract","status":"partial","artifacts":[],
            "plugins":[{"source_snapshot":"runs/invoices-1/extract/plugin-1.lua","sha256":sha_one},
                {"source_snapshot":"runs/invoices-1/extract/plugin-2.lua","sha256":sha_two}],
            "artifacts_complete":false,"executor_receipts":[{"surface":"command",
                "exit_code":0,"timed_out":false,"outcome_unknown":false,
                "stdout":"private-canary"}]}]
    }).to_string()).unwrap();
    fs::write(directory.0.join("training/report.json"),json!({
        "status":"finished","accepted":true,"best":{"round":1},
        "rounds":[{"passed":1,"cases":[{"private":"private-canary"}]}],
        "source":"private-canary"
    }).to_string()).unwrap();
    let result=json!({"status":"returned","repair_chain_outcome":"plan_ready",
        "pipeline_reports":["runs/report.json"],"harness_reports":["training/report.json"]});
    let summary=auto_job_summary_with_report(&directory.0,"repair",&result);
    assert_eq!(summary["stopped_step_receipt"]["step"],"extract");
    assert_eq!(summary["stopped_step_receipt"]["published_artifacts"],0);
    assert_eq!(summary["stopped_step_receipt"]["executor_receipts"][0]["surface"],"command");
    assert_eq!(summary["stopped_step_receipt"]["isolated_commands_only"],false);
    assert_eq!(summary["stopped_step_receipt"]["external_effects_verified"],false);
    assert_eq!(summary["stopped_step_receipt"]["retained_plugins"],json!([
        {"path":"runs/invoices-1/extract/plugin-1.lua","expected_sha256":sha_one,
            "snapshot_matches_report":true},
        {"path":"runs/invoices-1/extract/plugin-2.lua","expected_sha256":sha_two,
            "snapshot_matches_report":true}]));
    fs::write(directory.0.join("runs/invoices-1/extract/plugin-2.lua"),"return 3").unwrap();
    let changed=auto_job_summary_with_report(&directory.0,"repair",&result);
    assert_eq!(changed["stopped_step_receipt"]["retained_plugins"][1]["snapshot_matches_report"],false);
    assert_eq!(summary["repair_training_receipt"]["rounds"][0]["passed"],1);
    assert_eq!(summary["repair_training_receipt"]["accepted"],true);
    assert!(!summary.to_string().contains("private-canary"));
    let prompt=auto_completion_prompt(&summary.to_string(),true);
    assert!(prompt.contains("bounded stopped_step_receipt"));
    assert!(prompt.contains("avoid dumping whole reports"));
    fs::write(directory.0.join("runs/report.json"),json!({
        "run":"runs/invoices-1","stopped_at":"extract",
        "steps":[{"id":"extract","status":"partial","artifacts":[],"plugins":[],
            "deployment":{"image":format!("sha256:{}","a".repeat(64)),"remote":null},
            "executor_receipts":[{"surface":"command","exit_code":0,
                "timed_out":false,"cleanup_confirmed":true,"stdout":"private-canary"}]}]
    }).to_string()).unwrap();
    let bounded=auto_job_summary_with_report(&directory.0,"repair",&result);
    assert_eq!(bounded["stopped_step_receipt"]["isolated_commands_only"],true);
    assert!(!bounded.to_string().contains("private-canary"));
    fs::write(directory.0.join("runs/report.json"),json!({
        "run":"runs/invoices-1","stopped_at":"extract",
        "steps":[{"id":"extract","status":"partial","artifacts":[],"plugins":[],
            "deployment":{"image":format!("sha256:{}","a".repeat(64)),"remote":null},
            "executor_receipts":[{"surface":"command","exit_code":0,
                "timed_out":false,"cleanup_confirmed":true},
                {"surface":"http","outcome_unknown":true}]}]
    }).to_string()).unwrap();
    let mixed=auto_job_summary_with_report(&directory.0,"repair",&result);
    assert_eq!(mixed["stopped_step_receipt"]["isolated_commands_only"],false);
    let uncertain=json!({"status":"failed","repair_plans":[{"path":"repaired.json",
        "sha256":"a".repeat(64),"pipeline_report":"runs/initial/report.json",
        "harness_report":"training/repair/report.json"}],
        "pipeline_intents":["runs/initial/report.json","runs-repair/suffix/report.json"]});
    let summary=auto_job_summary("repair",&uncertain);
    assert!(job_status(&uncertain).contains("修復後半の効果不明"));
    assert!(job_notice("repair",&uncertain).contains("修復後半の効果不明"));
    assert_eq!(summary["repair_suffix_may_have_started"],true);
    assert_eq!(summary["repair_plans"][0]["requires_explicit_run"],false);
    assert!(auto_completion_prompt(&summary.to_string(),false)
        .contains("do not queue that plan again"));
    let complete_records=json!({"status":"returned","repair_chain_outcome":"plan_ready",
        "pipeline_intents":["runs/initial/report.json"],
        "pipeline_reports":["runs/initial/report.json"],
        "repair_plans":[{"path":"repaired.json","sha256":"a".repeat(64),
            "pipeline_report":"runs/initial/report.json",
            "harness_report":"training/repair/report.json"}],
        "repair_suffix_may_have_started":true});
    assert!(!crate::daemon::repair_suffix_may_have_started(&complete_records));
    assert!(!repair_ready(&auto_job_summary("repair",&complete_records)));
    assert!(job_status(&complete_records).contains("修復後半の効果不明"));
}

#[test]
fn running_notice_requires_active_owner_and_is_emitted_once() {
    let mut seen=BTreeSet::new();
    let row=json!({"status":"running"});
    assert!(running_job_notice("work",&row,false,&mut seen).is_none());
    assert!(running_job_notice("work",&json!({"status":"queued"}),true,&mut seen).is_none());
    assert!(running_job_notice("work",&row,true,&mut seen).unwrap().contains("実行を開始"));
    assert!(running_job_notice("work",&row,true,&mut seen).is_none());
}
#[test]
fn automatic_job_summary_keeps_latest_report_paths_and_total_count() {
    let result=json!({"status":"returned","session":"queue-actual-session","pipeline_outcome":"partial",
        "pipeline_reports":["r1","r2","r3","r4","r5","r6"],
        "usage":{"requests":4,"tokens":1220,"estimated":true},
        "error":"e".repeat(300)});
    let summary=auto_job_summary("job",&result);
    assert_eq!(summary["id"],"job");
    assert_eq!(summary["session"],"queue-actual-session");
    assert_eq!(summary["pipeline_outcome"],"partial");
    assert_eq!(summary["pipeline_report_count"],6);
    assert_eq!(summary["pipeline_reports"],json!(["r3","r4","r5","r6"]));
    assert_eq!(summary["usage"],json!({"requests":4,"tokens":1220,"estimated":true}));
    assert!(summary["error"].as_str().unwrap().len()<=160);
    let stopped=auto_job_summary("budget",&json!({"status":"returned",
        "agent_outcome":"partial","agent_reason":"broker_budget_exhausted"}));
    assert_eq!(stopped["agent_outcome"],"partial");
    assert_eq!(stopped["agent_reason"],"broker_budget_exhausted");
    let deployed=json!({"status":"returned","harness_outcome":"finished",
        "harness_accepted":true,"harness_deployment_outcome":"completed",
        "harness_deployment_report":"deployments/run-1/report.json"});
    let summary=auto_job_summary("builder",&deployed);
    assert_eq!(summary["harness_deployment_report"],"deployments/run-1/report.json");
}
#[test]
fn native_pipeline_readback_hints_never_promote_generic_unknown_children() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=crate::confined::Confined::open(&directory.0).unwrap();
    let mut report=json!({"kind":"native_pipeline_v1","id":"native","run":"runs/native",
        "status":"failed","action_journal_id":"a".repeat(32),
        "specification":{"document":{"steps":[{"id":"upload","native_effect":{"kind":"s3_create"}},
            {"id":"suffix"}]}},
        "steps":[{"id":"upload","status":"unknown","invocation_id":"b".repeat(64),
            "native_observation":{"token":"secret","url":"https://private.invalid"}},
            {"id":"suffix","status":"pending"}]});
    let path="runs/native/report.json";
    for status in ["failed","partial","running"] {
        report["status"]=json!(status);
        root.write(path,report.to_string().as_bytes()).unwrap();
        let view=pipeline_summary(&directory.0,path).unwrap();
        assert!(view.resume_report.is_some());
        assert!(!view.lines.join(" ").contains("private.invalid"));
        let result=json!({"status":"returned","pipeline_outcome":"failed","pipeline_reports":[path]});
        let hint=auto_pipeline_recovery_receipt(&directory.0,&result).unwrap();
        assert_eq!(hint["native_effect_readback_steps"],json!(["upload"]));
        assert!(!hint.to_string().contains("private.invalid"));
        assert!(!hint.to_string().contains("secret"));
        let unknown=json!({"status":"unknown","pipeline_reports":[path]});
        let hint=auto_pipeline_recovery_receipt(&directory.0,&unknown).unwrap();
        assert_eq!(hint["source_job_outcome_unknown"],true);
        assert_eq!(hint["automatic_replay"],false);
    }
    // A native operation at the end still needs a way to confirm completion.
    report["steps"].as_array_mut().unwrap().pop();
    report["specification"]["document"]["steps"].as_array_mut().unwrap().pop();
    assert!(pipeline_readback_hint(&report).is_some());
    for key in ["action_journal_id","specification"] {
        let mut invalid=report.clone();invalid.as_object_mut().unwrap().remove(key);
        assert!(pipeline_readback_hint(&invalid).is_none());
    }
    report["specification"]["document"]["steps"][0]["native_effect"]=Value::Null;
    root.write(path,report.to_string().as_bytes()).unwrap();
    assert!(pipeline_readback_hint(&report).is_none());
    assert!(pipeline_summary(&directory.0,path).unwrap().resume_report.is_none());
    assert!(auto_pipeline_recovery_receipt(&directory.0,
        &json!({"status":"unknown","pipeline_reports":[path]})).is_none());
}
#[test]
fn automatic_pipeline_recovery_receipt_names_only_blocked_and_pending_steps() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=crate::confined::Confined::open(&directory.0).unwrap();
    root.write("runs/gate/report.json",serde_json::to_string(&json!({
        "kind":"native_pipeline_v1","run":"runs/gate","status":"failed",
        "steps":[{"id":"upload","status":"effect_unverified",
            "external_effect_checks":[{"token":"secret-value","url":"https://private.invalid"}]},
            {"id":"suffix","status":"pending"}]
    })).unwrap().as_bytes()).unwrap();
    let result=json!({"status":"returned","pipeline_outcome":"failed",
        "pipeline_reports":["runs/gate/report.json"]});
    let summary=auto_job_summary_with_report(&directory.0,"job",&result);
    let receipt=&summary["pipeline_recovery_receipt"];
    assert_eq!(receipt["effect_unverified_steps"],json!(["upload"]));
    assert_eq!(receipt["pending_steps"],json!(["suffix"]));
    assert_eq!(receipt["source_report"],"runs/gate/report.json");
    assert!(!summary.to_string().contains("secret-value"));
    assert!(!summary.to_string().contains("private.invalid"));
    assert!(auto_completion_prompt(&summary.to_string(),false).contains("queue_pipeline_resume"));
    let completed=json!({"status":"returned","pipeline_outcome":"completed",
        "pipeline_reports":["runs/gate/report.json"]});
    assert!(auto_job_summary_with_report(&directory.0,"job",&completed)
        .get("pipeline_recovery_receipt").is_none());
    root.write("runs/gate/report.json",serde_json::to_string(&json!({
        "kind":"native_pipeline_v1","run":"runs/gate","status":"failed",
        "steps":[{"id":"upload","status":"effect_unverified"},
            {"id":"broken","status":"failed"},{"id":"suffix","status":"pending"}]
    })).unwrap().as_bytes()).unwrap();
    assert!(auto_job_summary_with_report(&directory.0,"job",&result)
        .get("pipeline_recovery_receipt").is_none());
}
#[test]
fn queued_followups_wait_for_their_origin_session() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let mut jobs=BTreeMap::from([
        ("job-a".to_owned(),"origin".to_owned()),
        ("job-b".to_owned(),"other".to_owned()),
        ("job-c".to_owned(),"origin".to_owned()),
    ]);
    let mut ready=Vec::new();
    for id in ["job-a","job-b","job-c"] {
        queue_auto_completion(&directory.0,&mut jobs,&mut ready,id,&json!({"status":"returned"}));
    }
    assert!(jobs.is_empty());
    assert_eq!(take_auto_ready(&mut ready,"other",16)[0].1,"job-b");
    assert_eq!(ready.len(),2);
    assert!(take_auto_ready(&mut ready,"unknown",16).is_empty());
    assert_eq!(ready.len(),2);
    assert_eq!(take_auto_ready(&mut ready,"origin",1)[0].1,"job-a");
    assert_eq!(take_auto_ready(&mut ready,"origin",16)[0].1,"job-c");
    assert!(ready.is_empty());
}
#[test]
fn saved_queue_watches_survive_restart_and_started_followups_do_not_replay() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let storage=crate::storage::Storage::open(&directory.0).unwrap();
    storage.append("main",&json!({"type":"user","text":"Queue work"})).unwrap();
    for id in ["one","two"] {
        storage.append("main",&json!({"type":"tui_queue_watch","id":id})).unwrap();
    }
    assert_eq!(saved_auto_watches(&directory.0,"main").unwrap(),
        BTreeSet::from(["one".to_owned(),"two".to_owned()]));
    storage.append("main",&json!({"type":"tui_queue_followup_start","ids":["one"]})).unwrap();
    assert_eq!(saved_auto_watches(&directory.0,"main").unwrap(),
        BTreeSet::from(["one".to_owned(),"two".to_owned()]));
    storage.append("main",&json!({"type":"tui_worker_exit","exit_code":1})).unwrap();
    assert_eq!(saved_auto_watches(&directory.0,"main").unwrap(),
        BTreeSet::from(["one".to_owned(),"two".to_owned()]));
    storage.append("main",&json!({"type":"tui_queue_followup_start_failed","ids":["one"]})).unwrap();
    assert_eq!(saved_auto_watches(&directory.0,"main").unwrap(),
        BTreeSet::from(["one".to_owned(),"two".to_owned()]));
    storage.append("main",&json!({"type":"tui_queue_followup_start","ids":["one"]})).unwrap();
    storage.append("main",&json!({"type":"user","text":
        "Automatic hrns queue completion, not a new user instruction. Persisted result summaries:"})).unwrap();
    assert_eq!(saved_auto_watches(&directory.0,"main").unwrap(),
        BTreeSet::from(["two".to_owned()]));
    storage.append("main",&json!({"type":"user","text":"A new operator task"})).unwrap();
    assert_eq!(saved_auto_watches(&directory.0,"main").unwrap(),
        BTreeSet::from(["two".to_owned()]));
}
#[test]
fn typed_followup_acceptance_ignores_prompt_prefix() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let storage=crate::storage::Storage::open(&directory.0).unwrap();
    storage.append("main",&json!({"type":"tui_queue_watch","id":"one"})).unwrap();
    storage.append("main",&json!({"type":"tui_queue_followup_start","ids":["one"],"delivery_version":1})).unwrap();
    storage.append("main",&json!({"type":"user","text":
        "Automatic hrns queue completion, not a new user instruction."})).unwrap();
    assert!(saved_auto_watches(&directory.0,"main").unwrap().contains("one"));
    storage.append("main",&json!({"type":"user","text":"arbitrary text","queue_followup_ids":["one"]})).unwrap();
    assert!(saved_auto_watches(&directory.0,"main").unwrap().is_empty());
}

#[test]
fn tui_budget_grants_reuse_continuations_and_reject_policy_changes() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let home=directory.0.join("home");let root=directory.0.join("workspace");
    fs::create_dir(&home).unwrap();fs::create_dir(&root).unwrap();
    let policy=json!({"requests":8,"tokens":10000});
    assert!(tui_budget_grant(&home,&root,"main",&policy,false).is_err());
    let first=tui_budget_grant(&home,&root,"main",&policy,true).unwrap();
    assert_eq!(tui_budget_grant(&home,&root,"main",&policy,false).unwrap(),first);
    assert!(tui_budget_grant(&home,&root,"main",&json!({"requests":9}),false).is_err());
    let second=tui_budget_grant(&home,&root,"main",&policy,true).unwrap();
    assert_ne!(first,second);assert!(first.is_dir());
    assert_eq!(tui_budget_grant(&home,&root,"main",&policy,false).unwrap(),second);
    fs::remove_dir(&second).unwrap();
    assert!(tui_budget_grant(&home,&root,"main",&policy,false).is_err());
}

#[test]
fn grant_retention_limit_preserves_the_active_budget() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let home=directory.0.join("home");let root=directory.0.join("workspace");
    fs::create_dir(&home).unwrap();fs::create_dir(&root).unwrap();
    let policy=json!({"requests":8});
    let active=tui_budget_grant(&home,&root,"main",&policy,true).unwrap();
    for index in 0..127 {fs::create_dir(active.parent().unwrap().join(format!("{index:032x}"))).unwrap();}
    assert!(tui_budget_grant(&home,&root,"main",&policy,true).is_err());
    assert_eq!(tui_budget_grant(&home,&root,"main",&policy,false).unwrap(),active);
}

#[test]
fn followup_hop_limit_survives_restart_and_continue() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let storage=crate::storage::Storage::open(&directory.0).unwrap();
    for _ in 0..9 {
        storage.append("main",&json!({"type":"tui_queue_followup_start","ids":["one"],"delivery_version":1})).unwrap();
        storage.append("main",&json!({"type":"user","text":"result","queue_followup_ids":["one"]})).unwrap();
        storage.append("main",&json!({"type":"run_start","resumed":true})).unwrap();
    }
    assert_eq!(saved_auto_hops(&directory.0,"main").unwrap(),8);
    storage.append("main",&json!({"type":"user","text":"A new operator task"})).unwrap();
    assert_eq!(saved_auto_hops(&directory.0,"main").unwrap(),0);
    storage.append("main",&json!({"type":"tui_worker_exit","interrupted":true})).unwrap();
    assert!(saved_auto_recovery(&directory.0,"main").unwrap().1);
    storage.append("main",&json!({"type":"run_start","resumed":true})).unwrap();
    assert!(!saved_auto_recovery(&directory.0,"main").unwrap().1);
}

#[test]
fn typed_followup_snapshot_covers_missing_user_event() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let storage=crate::storage::Storage::open(&directory.0).unwrap();
    storage.append("main",&json!({"type":"tui_queue_watch","id":"one"})).unwrap();
    storage.append("main",&json!({"type":"tui_queue_followup_start","ids":["one"],"delivery_version":1})).unwrap();
    storage.save("main",&json!({"queue_followup_received":{"one":"a".repeat(64)}})).unwrap();
    assert!(saved_auto_watches(&directory.0,"main").unwrap().is_empty());
}

#[test]
fn parent_can_persist_a_queue_watch_after_worker_exit() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    assert!(saved_auto_watches(&directory.0,"origin").unwrap().is_empty());
    let mut pending=BTreeMap::from([("queued-after-worker".to_owned(),"origin".to_owned())]);
    let mut auto_jobs=BTreeMap::new();
    assert_eq!(retry_queue_watch(&directory.0,&mut pending,&mut auto_jobs).unwrap(),
        Some("queued-after-worker".to_owned()));
    assert!(pending.is_empty());
    assert_eq!(auto_jobs.get("queued-after-worker").map(String::as_str),Some("origin"));
    assert_eq!(saved_auto_watches(&directory.0,"origin").unwrap(),
        BTreeSet::from(["queued-after-worker".to_owned()]));
    assert!(saved_auto_watches(&directory.0,"other").unwrap().is_empty());
}
#[test]
fn accepted_queue_tool_receipt_restores_missing_watch_without_replay() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let storage=crate::storage::Storage::open(&directory.0).unwrap();
    storage.append("main",&json!({"type":"tool_end","name":"queue_pipeline",
        "is_error":false,"result":json!({"id":"from-tool",
            "followup_persisted":false}).to_string()})).unwrap();
    storage.append("main",&json!({"type":"tool_end","name":"queue_pipeline_resume",
        "is_error":false,"result":json!({"id":"resume-tool",
            "followup_persisted":false}).to_string()})).unwrap();
    storage.append("main",&json!({"type":"tool_end","name":"queue_job",
        "is_error":true,"result":json!({"id":"rejected",
            "followup_persisted":false}).to_string()})).unwrap();
    storage.append("main",&json!({"type":"tool_end","name":"read",
        "is_error":false,"result":json!({"id":"not-a-job",
            "followup_persisted":false}).to_string()})).unwrap();
    assert_eq!(saved_auto_watches(&directory.0,"main").unwrap(),
        BTreeSet::from(["from-tool".to_owned(),"resume-tool".to_owned()]));
    storage.append("main",&json!({"type":"tui_queue_followup_start",
        "ids":["from-tool","resume-tool"]})).unwrap();
    storage.append("main",&json!({"type":"user","text":
        "Automatic hrns queue completion, not a new user instruction. Persisted result summaries:"})).unwrap();
    assert!(saved_auto_watches(&directory.0,"main").unwrap().is_empty());
}
#[test]
fn job_detail_shows_report_paths_without_hiding_the_result() {
    let result=json!({"status":"returned","response":"completed",
        "pipeline_reports":["r1.json","r2.json","r3.json","r4.json","r5.json"],
        "harness_reports":["build/report.json"],
        "harness_deployment_report":"deploy/report.json"});
    let lines=DetailView::job("job".into(),&result).lines;
    assert_eq!(lines[0],"パイプラインレポート: 5件");
    assert!(!lines.iter().any(|line|line.contains("r1.json")));
    assert!(lines.iter().any(|line|line=="  r5.json"));
    assert!(lines.iter().any(|line|line=="  ほか 1件"));
    assert!(lines.iter().any(|line|line=="  build/report.json"));
    assert!(lines.iter().any(|line|line=="配備レポート: deploy/report.json"));
    assert_eq!(lines.last().unwrap(),"completed");
}
#[test]
fn job_report_shortcut_keeps_detail_when_missing_or_unsafe() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let mut missing=DetailView::job("missing".into(),&json!({"status":"returned"}));
    missing.open_report(&directory.0);
    assert_eq!(missing.job_id.as_deref(),Some("missing"));
    assert!(missing.status.contains("レポートはありません"));
    assert!(missing.return_detail.is_none());

    let mut unsafe_path=DetailView::job("unsafe".into(),&json!({"status":"returned",
        "pipeline_reports":["safe.json","../outside.json"]}));
    assert_eq!(unsafe_path.pipeline_report.as_deref(),Some("../outside.json"));
    unsafe_path.open_report(&directory.0);
    assert_eq!(unsafe_path.job_id.as_deref(),Some("unsafe"));
    assert!(unsafe_path.status.contains("レポートを開けません"));
    assert!(unsafe_path.return_detail.is_none());
}
#[test]
fn job_pipeline_summary_shows_parent_routes_and_retains_job_detail() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    fs::write(directory.0.join("report.json"),json!({"kind":"native_pipeline_v1","id":"invoice",
        "status":"completed","steps":[{"id":"extract","status":"completed",
            "model_receipt":{"requests":2,"tokens":345,"estimated":false,
                "requested_models":["gpt-6.1-sol","gpt-6.1-sol"],"requested_models_complete":true}},
            {"id":"archive","status":"failed","deployment":{"requested_model":"gpt-6-luna"},
            "model_receipt":{"requests":1,"tokens":100,"estimated":true,"unaccounted_requests":1,
                "requested_models_complete":false}}]}).to_string()).unwrap();
    let mut view=DetailView::job("job".into(),&json!({"status":"returned",
        "pipeline_reports":["report.json"]}));
    view.open_pipeline_summary(&directory.0);
    assert!(view.lines.iter().any(|line|line.contains("親の要求: gpt-6.1-sol → gpt-6.1-sol")));
    assert!(view.lines.iter().any(|line|line.contains("指定モデル: gpt-6-luna（要求履歴なし）")));
    assert!(view.lines.iter().any(|line|line.contains("1 requests / 100 tokens · 推定を含む · 利用量未計上 1件")));
    assert_eq!(view.return_detail.as_ref().and_then(|detail|detail.job_id.as_deref()),Some("job"));
}
#[test]
fn failed_pipeline_summary_names_effect_readback_and_typed_resume() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=crate::confined::Confined::open(&directory.0).unwrap();
    root.write("runs/gate/report.json",serde_json::to_string(&json!({
        "kind":"native_pipeline_v1","id":"gate","run":"runs/gate","status":"failed",
        "steps":[{"id":"upload","status":"effect_unverified"},
            {"id":"suffix","status":"pending"}]
    })).unwrap().as_bytes()).unwrap();
    let view=pipeline_summary(&directory.0,"runs/gate/report.json").unwrap();
    assert!(view.lines.iter().any(|line|line.contains(
        "/pipeline --resume runs/gate/report.json")));
    assert!(view.lines.iter().any(|line|line.contains("再送せず")));
    assert_eq!(view.resume_report.as_ref().map(|(path,_)|path.as_str()),
        Some("runs/gate/report.json"));
    let mut job=DetailView::job("gate-job".into(),&json!({"status":"returned",
        "pipeline_reports":["runs/gate/report.json"]}));
    job.open_pipeline_summary(&directory.0);
    assert!(job.resume_report.is_some());
    assert_eq!(job.return_detail.as_ref().and_then(|detail|detail.job_id.as_deref()),
        Some("gate-job"));
}
#[test]
fn composer_control_p_n_share_arrow_navigation_and_restore_draft() {
    for (up, down, modifiers) in [
        (KeyCode::Up, KeyCode::Down, KeyModifiers::NONE),
        (KeyCode::Char('p'), KeyCode::Char('n'), KeyModifiers::CONTROL),
    ] {
        let mut recall = PromptRecall::default();
        recall.remember("older\nprompt");
        recall.remember("newer\nprompt");
        let draft = "日本\nx\n日本";
        let mut input = Input::new(draft.into());
        let up = composer_direction(up, modifiers).unwrap();
        let down = composer_direction(down, modifiers).unwrap();
        recall.navigate(&mut input, up, 10);
        assert_eq!(input.cursor, "日本\nx".len());
        assert_eq!(recall.position, None);
        recall.navigate(&mut input, up, 10);
        assert_eq!(input.cursor, "日本".len());
        recall.navigate(&mut input, down, 10);
        recall.navigate(&mut input, down, 10);
        assert_eq!(input.cursor, draft.len());
        recall.navigate(&mut input, up, 10);
        recall.navigate(&mut input, up, 10);
        recall.navigate(&mut input, up, 10);
        assert_eq!(input.text, "newer\nprompt");
        recall.navigate(&mut input, up, 10);
        recall.navigate(&mut input, up, 10); // Oldest boundary.
        assert_eq!(input.text, "older\nprompt");
        recall.navigate(&mut input, down, 10);
        assert_eq!(input.text, "newer\nprompt");
        recall.navigate(&mut input, down, 10);
        recall.navigate(&mut input, down, 10); // Draft boundary.
        assert_eq!(input.text, draft);
        assert_eq!(input.cursor, draft.len());
        assert_eq!(recall.position, None);

        let mut wrapped = Input::new("日本雪".into());
        recall.navigate(&mut wrapped, up, 4);
        assert_eq!(wrapped.cursor, "日".len());
        assert_eq!(recall.position, None);
        recall.navigate(&mut wrapped, down, 4);
        assert_eq!(wrapped.cursor, wrapped.text.len());
    }
    for code in [KeyCode::Char('p'), KeyCode::Char('n')] {
        assert_eq!(composer_direction(code, KeyModifiers::NONE), None);
        assert_eq!(composer_direction(code, KeyModifiers::ALT), None);
    }
    let mut recall = PromptRecall::default();
    let mut input = Input::new(String::new());
    recall.navigate(&mut input, -1, 10);
    recall.navigate(&mut input, 1, 10);
    assert!(input.text.is_empty());
    assert_eq!(recall.position, None);
}
#[test]
fn prompt_recall_restores_draft_and_limits_memory() {
    let mut recall = PromptRecall::default();
    for index in 0..105 { recall.remember(&format!("message {index}")); }
    assert_eq!(recall.entries.len(), 100);
    assert_eq!(recall.entries.front().map(String::as_str), Some("message 5"));
    let mut input = Input::new("下書き".into());
    recall.up(&mut input);
    assert_eq!(input.text, "message 104");
    recall.up(&mut input);
    assert_eq!(input.text, "message 103");
    recall.down(&mut input);
    recall.down(&mut input);
    assert_eq!(input.text, "下書き");
    assert_eq!(input.cursor, input.text.len());
    recall.reset_navigation();
    recall.remember("message 104");
    assert_eq!(recall.entries.len(), 100);
}
#[test]
fn compaction_reports_size_change_and_signed_continuity() {
    assert_eq!(compaction_line(&json!({"before_bytes":10240,"after_bytes":2048})),"  セッションを圧縮しました（10K → 2K）");
    assert!(compaction_line(&json!({"native_memory_transition":{"signed_continuity":false}})).contains("署名付き履歴を原文保存"));
}
#[test]
fn history_scroll_limit_uses_wrapped_rows_and_viewport() {
    let mut log = VecDeque::new();
    for _ in 0..20 { push(&mut log, "abcdef".repeat(20)); }
    let empty=Input::default();
    let (page, limit) = history_geometry(&log, &empty, 80, 24);
    assert_eq!(page, 19);
    assert_eq!(limit, 20 * 2 - page);
    let (wide_page, wide_limit) = history_geometry(&log, &empty, 160, 24);
    assert_eq!(wide_page, page);
    assert!(wide_limit < limit);
    let (small_page, small_limit) = history_geometry(&log, &empty, 30, 10);
    assert_eq!(small_page, 6);
    assert!(small_limit > limit);
    let long=Input::new("one\ntwo\nthree\nfour\nfive\nsix".into());
    assert_eq!(composer_rows(&long,80,24),6);
    assert_eq!(history_geometry(&log,&long,80,24).0,14);
    assert_eq!(composer_rows(&long,80,15),4);
    assert_eq!(composer_rows(&long,80,14),3);
    assert_eq!(composer_rows(&long,30,10),1);
    let longer=Input::new((0..12).map(|n|format!("line {n}")).collect::<Vec<_>>().join("\n"));
    assert_eq!(composer_rows(&longer,80,24),8);
}
#[test]
fn input_layout_tracks_cursor_cells_and_bounds_paste_at_unicode_boundaries() {
    let mut input=Input::new("abcdef日本".into());
    input.cursor=3;
    assert_eq!(input.layout(5,2),(vec!["abcde".into(),"f日本".into()],0,3));
    input.cursor=input.text.len();
    assert_eq!(input.layout(5,1),(vec!["f日本".into()],0,4));
    input=Input::new("日".repeat(5461));
    input.cursor=0;input.insert("本");
    assert_eq!(input.text.len(),16383);
    assert_eq!(input.cursor,0);
    input.delete();input.insert("本");
    assert_eq!(input.cursor,3);
    input.left();input.backspace();
    assert_eq!(input.cursor,0);
    input.right();input.backspace();
    assert!(input.text.is_char_boundary(input.cursor));
    assert_eq!(input.take().len(),16380);
    assert_eq!(input.cursor,0);
}
#[test]
fn multiline_vertical_navigation_preserves_column_and_wraps_unicode() {
    let mut input=Input::new("abc\nx\nabc".into());
    input.cursor=3;
    assert!(input.vertical(1,10));assert_eq!(input.cursor,5);
    assert!(input.vertical(1,10));assert_eq!(input.cursor,9);
    assert!(input.vertical(-1,10));assert_eq!(input.cursor,5);
    assert!(input.vertical(-1,10));assert_eq!(input.cursor,3);
    assert!(!input.vertical(-1,10));
    let mut wrapped=Input::new("日本雪".into());
    wrapped.cursor=wrapped.text.len();
    assert!(wrapped.vertical(-1,4));
    assert_eq!(wrapped.cursor,"日".len());
    assert!(wrapped.text.is_char_boundary(wrapped.cursor));
}
#[test]
fn japanese_and_combining_text_use_terminal_cells() {
    assert_eq!(wrap("日本語abc", 4), ["日本", "語ab", "c"]);
    assert_eq!(clip("日本語abc", 5), "日本");
    assert_eq!(wrap("e\u{301}日本", 3), ["e\u{301}日", "本"]);
    assert_eq!(wrap("日本", 1), ["?", "?"]);
    assert_eq!(wrap("first\nsecond", 8), ["first", "second"]);
    assert_eq!(safe("a\tb\x1b"), "a    b");
    let mut log = VecDeque::new();
    push(&mut log, "◆ hrns  first\nsecond");
    assert!(matches!(log[1].tone,Tone::Assistant));
    assert_eq!(log[1].text,"  second");
}

#[test]
fn conversation_styles_keep_code_and_tool_activity_distinct() {
    let mut log=VecDeque::new();
    push(&mut log,"あなた: please fix this");
    push(&mut log,"◆ hrns  Result\n## Change\n```rust\nlet n = 1;\n```\nVerified.");
    push(&mut log,"  ▶ exec · cargo test");
    push(&mut log,"  ✓ exec · exit 0");
    let rows=chat_rows(&log,80);
    assert!(rows.iter().any(|(line,_)|line=="› please fix this"));
    assert!(rows.iter().any(|(line,_)|line=="● Result"));
    assert!(rows.iter().any(|(line,_)|line=="  Verified."));
    assert!(rows.iter().any(|(line,_)|line=="    ▶ exec · cargo test"));
    let style=|needle:&str| rows.iter().find(|(line,_)|line.contains(needle)).unwrap().1;
    assert!(style("please fix this").bg.is_some());
    assert_eq!(style("Change").fg,Color::Cyan);
    assert_eq!(style("Result").fg,style("Verified.").fg);
    assert!(rows.iter().any(|(line,_)|line.contains("┌─ rust")));
    assert!(rows.iter().any(|(line,_)|line.contains("└─")));
    assert!(!rows.iter().any(|(line,_)|line.contains("```")));
    assert!(rows.iter().all(|(line, style)| style.bg.is_some() == (line == "› please fix this")));
    assert!(style("Verified.").bg.is_none());
    assert_eq!(style("cargo test").fg,Color::Magenta);
    assert_eq!(style("exit 0").fg,Color::Green);
}

#[test]
fn emoji_clusters_are_single_edit_and_display_units() {
    let family="👩‍👩‍👧‍👦";
    let flag="🇯🇵";
    let accent="e\u{301}";
    let mut input=Input::new(format!("a{family}{flag}{accent}b"));
    input.left();
    input.backspace();
    assert_eq!(input.text,format!("a{family}{flag}b"));
    input.left();
    input.backspace();
    assert_eq!(input.text,format!("a{flag}b"));
    input.delete();
    assert_eq!(input.text,"ab");
    assert_eq!(wrap(&format!("a{family}b"),3),[format!("a{family}"),"b".into()]);
    assert_eq!(clip(&format!("a{family}b"),2),"a");
    assert_eq!(clip(&format!("a{family}b"),3),format!("a{family}"));
    let mut input=Input::new(format!("{family}\n{flag}"));
    assert!(input.vertical(-1,8));
    assert_eq!(input.cursor,family.len());
    assert_eq!(input.layout(8,3).2,2);
}

#[test]
fn paste_limit_preserves_whole_emoji_clusters() {
    let mut input=Input::new("x".repeat(16380));
    assert!(!input.insert("👩‍💻tail"));
    assert_eq!(input.text.len(),16380);
    assert!(input.insert("é"));
    assert_eq!(input.text.len(),16382);
}

#[test]
fn word_shortcuts_edit_multilingual_prompt_without_splitting_clusters() {
    let mut input=Input::new("fix e\u{301}lan, 日本語 👩‍💻 now".into());
    input.word_left();
    assert_eq!(&input.text[input.cursor..],"now");
    input.delete_word_left();
    assert_eq!(input.text,"fix e\u{301}lan, now");
    input.word_left();
    assert_eq!(&input.text[input.cursor..],"e\u{301}lan, now");
    input.word_right();
    assert_eq!(&input.text[input.cursor..],"now");
    input.word_right();
    assert_eq!(input.cursor,input.text.len());
    assert!(input.text.is_char_boundary(input.cursor));
}

#[test]
fn long_reply_is_split_for_scrolling_and_visible_limit_is_explicit() {
    let mut log = VecDeque::new();
    push(&mut log, format!("◆ hrns  {}VISIBLE_TAIL", "x".repeat(5000)));
    assert!(log.iter().any(|line| line.text.contains("VISIBLE_TAIL")));
    assert!(log.iter().all(|line| line.text.chars().count() <= 4096));
    let mut oversized = VecDeque::new();
    push(&mut oversized, "y".repeat(65537));
    assert_eq!(oversized.back().unwrap().text, "[表示は 65536 文字で打ち切りました。]");
}

#[test]
fn saved_history_and_pipeline_reject_oversized_json_trees() {
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=directory.0.clone();
    let storage=crate::storage::Storage::open(&args.root).unwrap();
    storage.append("main",&json!({"type":"user","text":"ordinary-before"})).unwrap();
    drop(storage);
    // Simulate an externally modified log: below its byte ceiling, above
    // the decode work budget. A later valid event must remain available.
    let wide=format!("[{}]",vec!["0";40000].join(","));
    let mut file=fs::OpenOptions::new().append(true)
        .open(args.root.join(".hrns/main.jsonl")).unwrap();
    writeln!(file,"{{\"type\":\"user\",\"text\":\"must-not-display\",\"padding\":{wide}}}").unwrap();
    writeln!(file,"{}",json!({"type":"user","text":"ordinary-after"})).unwrap();
    drop(file);
    let mut log=VecDeque::new();let mut recall=PromptRecall::default();
    history(&args,&mut log,&mut recall);
    assert!(log.iter().any(|line|line.text=="あなた: ordinary-before"));
    assert!(log.iter().any(|line|line.text=="あなた: ordinary-after"));
    assert!(!log.iter().any(|line|line.text.contains("must-not-display")));
    assert!(saved_auto_watches(&args.root,"main").unwrap_err().to_string()
        .contains("JSON decode node bound exceeded"));
    fs::create_dir_all(args.root.join("runs/bounded")).unwrap();
    fs::write(args.root.join("runs/bounded/report.json"),format!(
        "{{\"kind\":\"native_pipeline_v1\",\"steps\":[],\"padding\":{wide}}}")).unwrap();
    let error=pipeline_summary(&args.root,"runs/bounded/report.json").err().unwrap();
    assert!(error.to_string().contains("JSON decode node bound exceeded"));
}

#[test]
fn history_restores_tool_activity_and_skips_partial_last_event() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root = directory.0.clone();
    let storage = crate::storage::Storage::open(&args.root).unwrap();
    storage.append("main", &json!({"type":"user","text":"check","original_input":"check"})).unwrap();
    storage.append("main", &json!({"type":"tool_start","name":"read"})).unwrap();
    storage.append("main", &json!({"type":"tool_end","name":"read","result":"ok","is_error":false})).unwrap();
    drop(storage);
    use std::io::Write as _;
    fs::OpenOptions::new().append(true).open(args.root.join(".hrns/main.jsonl")).unwrap()
        .write_all(br#"{"type":"assistant","message":{"content":"uncommitted"}}"#).unwrap();
    let mut log = VecDeque::new();
    let mut recall = PromptRecall::default();
    history(&args, &mut log, &mut recall);
    assert!(log.iter().any(|line| line.text == "あなた: check"));
    assert_eq!(recall.entries.back().map(String::as_str), Some("check"));
    assert!(log.iter().any(|line| line.text == "  ✓ read"));
    assert!(!log.iter().any(|line| line.text.starts_with("  ▶ ")));
    assert!(!log.iter().any(|line| line.text.contains("uncommitted")));
}

#[test]
fn tool_receipt_shows_file_and_size_without_raw_json() {
    let event = json!({"type":"tool_end","name":"write","is_error":false,
        "arguments":"{\"path\":\"hello.txt\",\"content\":\"secret body\"}",
        "result":"{\"written\":\"hello.txt\",\"bytes\":17}"});
    assert_eq!(tool_line(&event), "  ✓ write · hello.txt · 17 B");
    assert!(!tool_line(&event).contains("secret body"));
}
#[test]
fn tool_help_receipt_names_the_guide_without_raw_json_or_terminal_controls() {
    let mut event = json!({"name":"tool_help","is_error":false,
        "result":json!({"name":"fan","description":"Worker API guidance."}).to_string()});
    assert_eq!(tool_line(&event), "  ✓ tool_help · fan · Worker API guidance.");
    event["result"]=json!({"name":"fan","description":"\u{1b}[2Jguidance"}).to_string().into();
    assert!(!tool_line(&event).contains('\u{1b}'));
    event["is_error"]=json!(true);
    assert!(tool_line(&event).starts_with("  ✗ tool_help"));
}
#[test]
fn tool_start_shows_command_and_path_without_write_content() {
    let exec=json!({"name":"exec","display":"/bin/sh -c sleep 4"});
    assert_eq!(tool_start_line(&exec),"  ▶ exec · /bin/sh -c sleep 4");
    let write=json!({"name":"write","display":"hello.txt"});
    assert_eq!(tool_start_line(&write),"  ▶ write · hello.txt");
    assert!(!tool_start_line(&write).contains("private body"));
}
#[test]
fn exec_receipt_reports_command_exit_and_timeout_truthfully() {
    let mut event = json!({"type":"tool_end","name":"exec","is_error":false,
        "arguments":"{\"argv\":[\"cargo\",\"test\"]}",
        "result":"exit_code=101 timed_out=false truncated=false\nstdout:\n\nstderr:\nfailed test"});
    assert_eq!(tool_line(&event), "  ✗ exec · cargo test · 失敗 · exit 101 · failed test");
    event["result"] = json!("exit_code=nil timed_out=true truncated=true\nstdout:\npartial");
    assert_eq!(tool_line(&event), "  ✗ exec · cargo test · timeout · 出力は一部 · partial");
    event["result"] = json!("exit_code=0 timed_out=false truncated=false\nstdout:\nall passed\nstderr:");
    assert_eq!(tool_line(&event), "  ✓ exec · cargo test");
}

#[test]
fn delegated_child_outcome_controls_tool_tone() {
    let mut event = json!({"type":"tool_end","name":"delegate_docker","is_error":false,
        "result":json!({"result":{"status":"failed"},"artifacts_complete":false,
            "artifacts":[],"executor_receipts":[{"exit_code":0}]}).to_string()});
    let mut log = VecDeque::new();
    push(&mut log, tool_line(&event));
    assert_eq!(log.back().unwrap().text, "  ✗ delegate_docker · 子が失敗 · 出力未公開");
    assert!(matches!(log.back().unwrap().tone, Tone::ToolError));
    event["result"] = json!(json!({"result":{"status":"partial"},"artifacts_complete":false}).to_string());
    push(&mut log, tool_line(&event));
    assert!(matches!(log.back().unwrap().tone, Tone::ToolPartial));
    event["result"] = json!(json!({"result":{"status":"completed"},"artifacts_complete":true,
        "artifacts":[{"path":"out.txt"}]}).to_string());
    push(&mut log, tool_line(&event));
    assert_eq!(log.back().unwrap().text, "  ✓ delegate_docker · 子が完了 · 公開 1 件");
    assert!(matches!(log.back().unwrap().tone, Tone::ToolOk));
    event["result"] = json!(json!({"result":{"status":"completed"},"artifacts_complete":false}).to_string());
    assert_eq!(tool_line(&event), "  ✗ delegate_docker · 子は完了・出力未公開");
    event["result"] = json!("not JSON");
    assert_eq!(tool_line(&event), "  ✗ delegate_docker · 子の結果を確認できません");
}

#[test]
fn private_home_broker_path_still_binds_a_socket() {
    use std::os::unix::{fs::PermissionsExt, net::UnixListener};
    let home=PathBuf::from("/tmp").join(format!("hrns-broker-home-{}",std::process::id()));
    fs::create_dir(&home).unwrap();
    let dir = broker_directory(&home).unwrap();
    assert!(dir.starts_with(home.canonicalize().unwrap().join(".hrns")));
    assert_eq!(
        fs::metadata(&dir).unwrap().permissions().mode() & 0o777,
        0o700
    );
    fs::create_dir(dir.join("broker")).unwrap();
    let listener = UnixListener::bind(dir.join("broker/inference.sock")).unwrap();
    drop(listener);
    fs::remove_dir_all(dir).unwrap();
    fs::remove_dir_all(home).unwrap();
}

#[test]
fn memory_view_keeps_page_tail_after_many_newlines_and_never_promotes_summary_to_evidence() {
    let root=std::env::temp_dir().join(format!("hrns-memory-view-{}-{}",std::process::id(),SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()));
    fs::create_dir(&root).unwrap();
    let store=crate::storage::Storage::open(&root).unwrap();
    let source=format!("[{}{{\"role\":\"user\",\"content\":\"VISIBLE-SOURCE-TAIL\"}}]","\n".repeat(900));
    let signal=AtomicBool::new(false);
    let receipt=store.save_history("main",&source,&signal).unwrap();
    let id=receipt["id"].as_str().unwrap();
    let node=store.commit_history("main",id,"A failed check remains unresolved.",&json!([]),&signal).unwrap();
    store.save("main",&json!({"messages":[{"role":"user","content":"A failed check remains unresolved."}],"history_roots":node["roots"]})).unwrap();
    let map=saved_memory_view(&root,"main","/memory").unwrap();
    assert!(map.status.contains("モデル呼出しなし"));
    assert!(map.lines.join("\n").contains("現在の検証結果ではありません"));
    let view=saved_memory_view(&root,"main",&format!("/memory source {id}")).unwrap();
    assert!(view.lines.len()>512);
    assert!(view.lines.join("\n").contains("VISIBLE-SOURCE-TAIL"));
    assert!(view.lines.join("\n").contains("原文末尾です"));
    drop(store);fs::remove_dir_all(root).unwrap();
}

#[test]
fn memory_search_preserves_literal_spaces_and_bounds_without_changing_session() {
    let root=std::env::temp_dir().join(format!("hrns-memory-search-{}-{}",std::process::id(),SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()));
    fs::create_dir(&root).unwrap();
    let store=crate::storage::Storage::open(&root).unwrap();let signal=AtomicBool::new(false);
    let source=format!("[{{\"role\":\"user\",\"content\":\"{}雪  detail | 雪  detail\"}}]","x".repeat(15000));
    let receipt=store.save_history("main",&source,&signal).unwrap();let id=receipt["id"].as_str().unwrap();
    let node=store.commit_history("main",id,"Old note",&json!([]),&signal).unwrap();
    store.save("main",&json!({"messages":[{"role":"user","content":"Old note"}],"history_roots":node["roots"]})).unwrap();
    let before=crate::storage::Storage::load_snapshot(&root,"main").unwrap();
    let first=source.find("雪  detail").unwrap();let second=source.rfind("雪  detail").unwrap();
    let view=saved_memory_view(&root,"main",&format!("/memory search {id} 0 雪  detail")).unwrap();
    assert!(view.status.contains(&format!("offset {first}")));
    assert!(view.lines.join("\n").contains("雪  detail | 雪  detail"));
    assert!(view.lines.join("\n").contains(&format!("/memory search {id} {} 雪  detail",first+"雪  detail".len())));
    let view=saved_memory_view(&root,"main",&format!("/memory search {id} {} 雪  detail",first+"雪  detail".len())).unwrap();
    assert!(view.status.contains(&format!("offset {second}")));
    let missing=saved_memory_view(&root,"main",&format!("/memory search {id} 0 missing")).unwrap();
    assert!(missing.lines.join("\n").contains("一致なし"));
    for command in [format!("/memory search {id}"),format!("/memory search {id} 0"),format!("/memory search {id} bad query"),format!("/memory search {id} 0 {}","雪".repeat(86))] {
        assert!(saved_memory_view(&root,"main",&command).is_err());
    }
    assert!(saved_memory_view(&root,"other",&format!("/memory search {id} 0 detail")).is_err());
    assert_eq!(crate::storage::Storage::load_snapshot(&root,"main").unwrap(),before);
    let original=fs::read_dir(root.join(".hrns")).unwrap().map(|e|e.unwrap().path())
        .find(|p|p.file_name().unwrap().to_string_lossy().ends_with(&format!("-{id}.txt"))).unwrap();
    assert_eq!(fs::read_to_string(&original).unwrap(),source);
    fs::write(&original,source.replace("detail","broken")).unwrap();
    for query in ["雪","missing"] {
        assert!(saved_memory_view(&root,"main",&format!("/memory search {id} 0 {query}")).is_err());
    }
    drop(store);fs::remove_dir_all(root).unwrap();
}

#[test]
fn goal_command_requires_explicit_cumulative_limits_and_status_distinguishes_claim() {
    let before=SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs();
    let (id,delay,prompt,goal)=queue_command_parts("/queue --goal --requests 200 --tokens 1000000 --iterations 20 --for 14d --slice 5m --id project --in 1m Work autonomously").unwrap();
    assert_eq!(id.as_deref(),Some("project"));assert_eq!(delay,Some(60));assert_eq!(prompt,"Work autonomously");
    let goal=goal.unwrap();assert_eq!(goal["max_requests"],200);assert_eq!(goal["iteration_seconds"],300);
    assert!(goal["deadline"].as_u64().unwrap()>=before+14*86400);
    for command in ["/queue --goal Work", "/queue --requests 2 Work",
        "/queue --goal --requests 0 --tokens 10 --iterations 2 --for 1h --slice 1m Work",
        "/queue --goal --requests 2 --tokens 10 --iterations 2 --for 1h --slice 30s Work",
        "/queue --goal --requests 2 --tokens 10 --iterations 2 --for 1h --slice 1m --in 1h Work",
        "/queue --goal --requests 2 --tokens 10 --iterations 2 --for 31d --slice 1m Work",
        "/queue --goal --requests 2 --requests 3 --tokens 10 --iterations 2 --for 1h --slice 1m Work"] {
        assert!(queue_command_parts(command).is_err(),"{command}");
    }
    let job=json!({"status":"returned","goal":goal,"goal_progress":{"iterations":2,"revision":2,
        "status":"claimed_completed","reason":"Checked current files.","usage":{"requests":2,"decision_calls":0,"tokens":30}}});
    assert!(job_status(&job).contains("完了申告・未検証"));
    let detail=DetailView::job("project".into(),&job);
    assert!(detail.lines.join("\n").contains("累積要求: 2 + 判断 0 / 200"));
    assert!(detail.lines.join("\n").contains("外部の受入検証"));
}

#[test]
fn goal_detail_distinguishes_pending_inflight_and_acknowledged_information() {
    let mut job=json!({"status":"running","prompt":"Preserve the original objective.",
        "goal":{"max_iterations":8,"max_requests":20,"token_threshold":10000,"deadline":5000,"iteration_seconds":60},
        "goal_progress":{"iterations":2,"revision":1,"status":"active","usage":{"requests":2,"decision_calls":0,"tokens":10}},
        "goal_notes":[{"id":"first","text":"Known fact"},{"id":"second","text":"Current dispatch"},{"id":"third","text":"Waiting fact"}],
        "goal_notes_delivered":1,"goal_note_input":{"index":2}});
    let text=DetailView::job("goal".into(),&job).lines.join("\n");
    for expected in ["追加情報: 3件 · 受領済み 1件 · 未確定 2件",
        "受領済み · first: Known fact","処理中・受領未確定 · second: Current dispatch","未受領 · third: Waiting fact",
        "内容の理解や課題の達成を保証しません"] {assert!(text.contains(expected),"{expected}: {text}");}
    job["goal_notes"][2]["text"]=json!("line1\nline2\u{1b}[31m");
    let preview=DetailView::job("goal".into(),&job).lines.join("\n");
    assert!(preview.contains("line1 line2"));assert!(!preview.contains('\u{1b}'));
    job["goal_notes_delivered"]=json!(2);job.as_object_mut().unwrap().remove("goal_note_input");
    let text=DetailView::job("goal".into(),&job).lines.join("\n");
    assert!(text.contains("受領済み · second"));assert!(!text.contains("処理中・受領未確定"));
    job["goal_notes"]=json!((0..8).map(|i|json!({"id":format!("n{i}"),"text":"x".repeat(1024)})).collect::<Vec<_>>());
    let text=DetailView::job("goal".into(),&job).lines.join("\n");
    assert!(text.contains("直近4件を表示"));assert!(!text.contains("· n3:"));assert!(text.contains("· n4:"));assert!(text.len()<5000);
}

#[test]
fn removed_commands_are_not_completed_or_advertised() {
    for name in ["/diff","/continue"] {
        assert!(!IDLE_COMMANDS.contains(&name));assert!(!RUNNING_COMMANDS.contains(&name));
    }
    let note=worker_exit_line(&json!({"exit_code":1,"final_event":false}));
    assert!(!note.contains("/diff") && !note.contains("/continue") && note.contains("新しいコメント"));
}
#[test]
fn model_picker_labels_providers_without_claiming_availability() {
    assert_eq!(provider_model_label("gpt-test"),"OpenAI · gpt-test");
    assert_eq!(provider_model_label("claude-test"),"Anthropic · claude-test");
    assert_eq!(provider_model_label("gemini-test"),"Google · gemini-test");
    assert_eq!(provider_model_label("custom"),"設定済み接続 · custom");
}
#[test]
fn plain_exit_leaves_without_interpreting_ordinary_comments_as_commands() {
    for text in ["exit"," exit ","EXIT","/exit","/quit"] {assert!(exits_tui(text));}
    for text in ["exit later","exiting","hello"] {assert!(!exits_tui(text));}
}

#[test]
fn connection_model_choices_never_change_provider() {
    assert!(same_connection_model("gpt-configured","gpt-other-configured"));
    assert!(!same_connection_model("gpt-configured","claude-configured"));
    assert!(!same_connection_model("claude-default","gpt-configured"));
    assert!(same_connection_model("claude-default","claude-configured"));
    assert!(same_connection_model("o3","gpt-configured"));
    assert!(!same_connection_model("o3","claude-default"));
    assert!(IDLE_COMMANDS.contains(&"/accounts"));
}
#[test]
fn picker_keys_close_on_ctrl_c_and_move_with_j_k() {
    use crossterm::event::KeyEvent;
    let key=|code,mods|Event::Key(KeyEvent::new(code,mods));
    let code=|event:Event|match event {Event::Key(key)=>key.code,_=>unreachable!()};
    assert_eq!(code(picker_key(key(KeyCode::Char('c'),KeyModifiers::CONTROL),true,true)),KeyCode::Esc);
    assert_eq!(code(picker_key(key(KeyCode::Char('c'),KeyModifiers::CONTROL),false,false)),KeyCode::Char('c'));
    assert_eq!(code(picker_key(key(KeyCode::Char('j'),KeyModifiers::NONE),true,true)),KeyCode::Down);
    assert_eq!(code(picker_key(key(KeyCode::Char('k'),KeyModifiers::NONE),true,true)),KeyCode::Up);
    assert_eq!(code(picker_key(key(KeyCode::Char('j'),KeyModifiers::NONE),true,false)),KeyCode::Char('j'));
}
#[test]
fn a_long_paste_is_one_placeholder_and_comes_back_on_send() {
    let mut input = Input::new("review: ".into());
    let log: String = (1..=120).map(|n| format!("line {n}\n")).collect();
    assert!(input.paste(&log));
    assert_eq!(input.text, "review: [貼り付け #1: 120 行]");
    input.insert(" please");
    assert_eq!(input.take(), format!("review: {log} please"));
    assert!(input.pastes.is_empty(), "taking the text forgets the pastes");
    let mut short = Input::new(String::new());
    assert!(short.paste("one line"));
    assert_eq!(short.text, "one line");
    // A paste whose own text looks like another placeholder is put back as it was.
    let first: String = (1..=30).map(|n| format!("a{n}\n")).collect();
    let tricky: String = format!("{}[貼り付け #1: 30 行]\n", (1..=30).map(|n| format!("b{n}\n")).collect::<String>());
    let mut both = Input::new(String::new());
    both.paste(&first);
    both.paste(&tricky);
    assert_eq!(both.take(), format!("{first}{tricky}"));
}

#[test]
fn a_user_stop_reads_as_a_stop_not_a_failure() {
    let line = worker_exit_line(&json!({"exit_code":1,"interrupted":true,"final_event":false}));
    assert!(line.starts_with("⎿ 止めました。"), "{line}");
    assert!(!line.contains("終了コード") && !line.contains("中断"), "{line}");
    let limited = worker_exit_line(&json!({"exit_code":1,"interrupted":true,"reason_code":"token_budget"}));
    assert!(limited.contains("トークン予算"), "{limited}");
}

#[test]
fn team_members_show_live_rows_and_one_history_line_each_when_done() {
    let event = |index: u64, member: &str, status: &str, extra: Value| {
        let mut e = json!({"type":"agent","run":7,"index":index,"member":member,"harness":"codex","model":"gpt-6.2-sol",
            "effort":"low","service_tier":"fast","title":format!("task {index}"),"status":status,"line":"working","elapsed_ms":3000});
        for (k, v) in extra.as_object().unwrap() { e[k] = v.clone(); }
        json!({"event":e})
    };
    let rows = [event(0,"a","running",json!({})), event(1,"b","running",json!({})),
        event(0,"a","completed",json!({"answer":"changed a.txt"})),
        event(1,"b","failed",json!({"reason":"timed out"}))];
    let bytes = rows.iter().map(|row| format!("{row}\n")).collect::<String>();
    let (tx, rx) = mpsc::sync_channel(32);
    output(io::Cursor::new(bytes), tx, false, None, None);
    let shown: Vec<String> = rx.iter().filter_map(|m| match m { WorkerMessage::Line(l) => Some(l), _ => None }).collect();
    assert_eq!(shown, ["  ✓ a · codex gpt-6.2-sol low fast · task 0 · 3秒", "  ✗ b · codex gpt-6.2-sol low fast · task 1 · 3秒 · timed out"], "{shown:?}");
    let agents = super::render::AGENTS.lock().unwrap();
    assert_eq!(agents.iter().map(|r| (r.member.as_str(), r.status.as_str())).collect::<Vec<_>>(), [("a","completed"),("b","failed")]);
}

#[test]
fn a_file_dropped_on_the_terminal_is_attached_and_pasted_prose_stays_prose() {
    let dir = std::env::temp_dir().join(format!("hrns-drop-{}", std::process::id()));
    let root = dir.join("work");
    std::fs::create_dir_all(root.join("my dir")).unwrap();
    std::fs::write(root.join("my dir/a.rs"), "fn main() {}\n").unwrap();
    std::fs::write(dir.join("notes.txt"), "outside\n").unwrap();
    let inside = format!("{}/my\\ dir/a.rs", root.display());
    let outside = format!("'{}'", dir.join("notes.txt").display());
    let paths = super::run::dropped_paths(&format!("{inside} {outside}")).unwrap();
    assert_eq!(paths.len(), 2);
    assert_eq!(super::run::attach_dropped_path(&root, &paths[0]).unwrap(), crate::prompt_images::DroppedFile::Reference("@\"my dir/a.rs\" ".into()));
    assert_eq!(super::run::attach_dropped_path(&root, &paths[1]).unwrap(), crate::prompt_images::DroppedFile::Text("```notes.txt\noutside\n```".into()));
    assert!(super::run::dropped_paths("please read /etc and fix it").is_none());
    assert!(super::run::dropped_paths(&format!("{}/missing.rs", root.display())).is_none());
    let _ = std::fs::remove_dir_all(&dir);
}


#[test]
fn skill_completion_and_detail_keep_names_badges_and_page_navigation() {
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let args = Args::parse_from(["--root", &root.0.to_string_lossy()]
        .map(str::to_owned).into_iter()).unwrap().unwrap();
    let mut conversation = crate::interactive::Conversation::for_test(args);
    conversation.add_test_skills(&[("manual-check", true), ("changelog", false)]);

    let mut input = Input::new("/skill man".into());
    assert!(slash_menu(&input, true, &conversation).is_empty());
    let menu = slash_menu(&input, false, &conversation);
    assert_eq!(menu, ["/skill manual-check"]);
    assert!(!skill_candidate(&menu[0], conversation.skills()).unwrap().model_invocable);
    assert_eq!(complete_slash(&mut input, false, &conversation), None);
    assert_eq!(input.text, "/skill manual-check ");

    let mut shorthand = Input::new("/cha".into());
    assert_eq!(complete_slash(&mut shorthand, false, &conversation), None);
    assert_eq!(shorthand.text, "/changelog ");

    let row = json!({"name":"manual-check","model_invocable":false,"scope":"project",
        "description":"説".repeat(1024)});
    let diagnostic = json!({"code":"missing_description","path":".skills/broken/SKILL.md",
        "message":"詳".repeat(1000)});
    let view = DetailView::skills(&json!({"enabled":true,"page":1,"pages":2,
        "skills":vec![row;40],"diagnostics":vec![diagnostic;128]}), 64);
    assert!(view.lines[0].contains("[手動のみ]"));
    assert!(view.lines.iter().any(|line| line.contains("missing_description")));
    assert_eq!(view.lines.last().unwrap(), "残り 24 件 · /skills 2");
    assert!(view.lines.len() <= 512);
    assert!(view.lines.join("\n").chars().count() <= 8192);
}

#[test]
fn activation_tool_result_shows_the_skill_name() {
    let event = json!({"name":"activate_skill","arguments":r#"{"name":"changelog"}"#,
        "result":"<skill_content>body</skill_content>"});
    assert_eq!(tool_line(&event), "  ✓ スキル changelog");
}

#[test]
fn turn_provenance_dropped_name_with_quotes_round_trips_as_one_reference() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let name = r#"notes "draft" @other.png copy.png"#;
    let path = directory.0.join(name);
    fs::write(&path, [137, 80, 78, 71]).unwrap();
    let crate::prompt_images::DroppedFile::Reference(reference) =
        super::run::attach_dropped_path(&directory.0, &path).unwrap()
    else { panic!("expected a workspace reference") };
    let paths = |text: &str| crate::prompt_images::user_image_paths(&json!({"messages":[
        {"role":"user","content":text,"_hrns_user_text_span":[0,text.len()]}
    ]}));
    assert_eq!(paths(&reference), [vec![name]]);
    assert_eq!(paths(&format!("{reference}@other.png")), [vec![name,"other.png"]]);
}

#[test]
fn turn_provenance_stopping_a_worker_revokes_its_unconsumed_handoff() {
    use crate::mcp_security::turn_handoff::{DeferredTurn, Handoff};
    let root = crate::supervisor::scoped::Directory::new().unwrap();
    let handoff = Handoff::create(&root.0, "main", DeferredTurn::external(None, "pending".into())).unwrap();
    let nonce = handoff.nonce.clone();
    let dir = crate::confined::Confined::private_state(&root.0).unwrap()
        .open_private_subdirectory("mcp-turn-input").unwrap();
    let lock = crate::storage::tests::after_owner_drop(|| dir.workspace_lock());
    let mut worker = Process {
        child: Command::new("/bin/sleep").arg("5").process_group(0).spawn().unwrap(),
        stopping: None, escalated: false, ask_input: None,
        failure_reason: Arc::new(Mutex::new(None)), temporary_directory: None,
        turn_handoff: Some(handoff),
    };
    worker.stop();
    drop(lock);
    assert!(Handoff::consume(&root.0, "main", &nonce).is_err());
}
