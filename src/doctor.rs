//! `hrns doctor`: what this workspace and environment give a run, one fact per line. No credential
//! is printed. Parent-configured MCP servers can be started for diagnostics.

pub(crate) fn report(root: &std::path::Path) -> Vec<String> {
    let mut lines = vec![format!("hrns {} (Full, commit {})", env!("CARGO_PKG_VERSION"), env!("HRNS_COMMIT")), format!("workspace: {}", root.display())];
    let env_extensions = std::env::var("HRNS_EXTENSIONS").ok().filter(|v| !v.trim().is_empty());
    lines.push(format!("HRNS_EXTENSIONS: {}", env_extensions.as_deref().unwrap_or("(not set; default extensions)")));
    lines.push(format!("HRNS_NOTIFY: {}", std::env::var("HRNS_NOTIFY").ok().filter(|v| !v.is_empty()).unwrap_or_else(|| "(not set)".into())));
    let project = env_extensions.as_deref().is_some_and(|v| v.split(',').any(|n| n.trim().trim_start_matches('+') == "project"));
    lines.push(match (root.join("AGENTS.md").is_file(), root.join("CLAUDE.md").is_file(), project) {
        (true, _, true) => "AGENTS.md: read (root and nested AGENTS.md, and a CLAUDE.md it names, with the project extension)".into(),
        (true, _, false) => "AGENTS.md: read (root, up to 4 KiB); nested AGENTS.md need --extensions +project".into(),
        (false, true, true) => "CLAUDE.md: read (no AGENTS.md; project extension)".into(),
        (false, true, false) => "CLAUDE.md: present but not read; add --extensions +project or HRNS_EXTENSIONS=+project".into(),
        (false, false, _) => "AGENTS.md / CLAUDE.md: none".into(),
    });
    match crate::mcp_client::declared_servers(root) {
        Ok(declared) if declared.is_empty() => lines.push("MCP: no servers in .mcp.json, ~/.hrns/mcp.json or ~/.codex/config.toml".into()),
        Ok(declared) => {
            lines.push(format!("MCP: {} server(s) declared; used with --access full --extensions +mcp_servers", declared.len()));
            let started = std::time::Instant::now();
            match crate::mcp_client::diagnostic(root) {
                Ok((servers, problems)) => {
                    // Without a kept tool list a run waits for this before it starts.
                    let workspace = declared.values().any(|spec| spec["_hrns_config_source"] == "workspace");
                    let parent_configured = declared.values().any(|spec| spec["_hrns_config_source"] != "workspace");
                    let kept = !workspace && crate::mcp_client::declared_digest(root).ok()
                        .and_then(|digest| crate::mcp_client::cached_tools(root, &digest))
                        .is_some_and(|catalogue| catalogue.errors.is_empty());
                    if parent_configured {
                        lines.push(format!("  started in {:.1} s ({})", started.elapsed().as_secs_f64(),
                            if kept { "tool list kept: a run starts them only when a tool is called" }
                            else { "no kept tool list yet: the next run starts them first" }));
                    }
                    for (server, count) in servers {
                        lines.push(format!("  {server}: starts, {count} tool(s)"));
                    }
                    for problem in problems {
                        if problem.starts_with("workspace MCP server ") {
                            lines.push(format!("  {problem}"));
                        } else {
                            lines.push(format!("  not usable: {problem}"));
                        }
                    }
                }
                Err(error) => lines.push(format!("  cannot start: {error}")),
            }
        }
        Err(error) => lines.push(format!("MCP: {error}")),
    }
    lines.push(match crate::undo::list(root) {
        Ok(runs) if runs.is_empty() => "undo: nothing recorded".into(),
        Ok(runs) => format!("undo: {} run(s) recorded (hrns undo --list)", runs.len()),
        Err(error) => format!("undo: {error}"),
    });
    lines.push(format!("iconv (web_fetch encodings): {}",
        if std::path::Path::new("/usr/bin/iconv").is_file() { "available" } else { "not at /usr/bin/iconv" }));
    lines
}
