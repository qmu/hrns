use serde_json::{Value, json};
use std::{fs, process::Command};

#[test]
fn minimum_loads_standard_modules_through_the_public_plugin_api() {
    let dir = std::env::temp_dir().join(format!("hrns-extension-test-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let project = dir.join("project.lua");
    let workflow = dir.join("workflow.lua");
    fs::write(&project, include_str!("../lua/standard.lua")).unwrap();
    fs::write(&workflow, include_str!("../lua/workflow.lua")).unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(&dir)
        .args(["--preset", "minimum", "--extensions", "none", "--plugin"])
        .arg(project)
        .arg("--plugin")
        .arg(workflow)
        .arg("--list-tools")
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let tools: Value = serde_json::from_slice(&out.stdout).unwrap();
    let names: Vec<_> = tools
        .as_array()
        .unwrap()
        .iter()
        .map(|tool| tool["function"]["name"].as_str().unwrap())
        .collect();
    assert!(names.contains(&"list") && names.contains(&"search") && names.contains(&"plan"));
    assert!(!names.contains(&"memory_get") && !names.contains(&"subagent"));
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn minimum_binary_runs_a_user_plugin_without_standard_modules() {
    let dir = std::env::temp_dir().join(format!("hrns-minimum-test-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    fs::write(
        dir.join("plugin.lua"),
        r#"
      assert(hrns.compact == nil)
      hrns.tool {name="hello", description="hello", parameters=hrns.object({}),
        run=function() return "hello from plugin" end}
    "#,
    )
    .unwrap();
    fs::write(dir.join("fixture.json"), json!([
        {"role":"assistant","tool_calls":[{"id":"a","type":"function","function":{"name":"hello","arguments":"{}"}}]},
        {"role":"assistant","content":"Plugin worked."}
    ]).to_string()).unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(&dir)
        .args(["--preset", "minimum", "--plugin"])
        .arg(dir.join("plugin.lua"))
        .arg("--fixture")
        .arg(dir.join("fixture.json"))
        .args(["-p", "test"])
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let state: Value =
        serde_json::from_slice(&fs::read(dir.join(".hrns/main.json")).unwrap()).unwrap();
    assert!(
        state["messages"]
            .as_array()
            .unwrap()
            .iter()
            .any(|m| m["content"] == "hello from plugin")
    );
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn minimum_public_fit_helper_finds_largest_encoded_allocation() {
    let dir = std::env::temp_dir().join(format!("hrns-fit-test-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    fs::write(
        dir.join("fit.lua"),
        r#"
      local h = hrns
      local function items(n)
        local out = h.array({})
        for i = 1, n do out[i] = string.rep("x", 10) end
        return {paths=out, note="é"}
      end
      local n, value = h.fit(items, 64, 0, 100)
      assert(n == 3 and #value.paths == 3, "largest fitting allocation")
      assert(#h.encode(value) <= 64 and #h.encode(items(n + 1)) > 64)
      assert(h.fit(items, 4, 0, 100) == nil, "nothing fits")
      local all = h.fit(items, 100000, 0, 7)
      assert(all == 7, "upper bound is a ceiling")
      assert(not pcall(h.fit, items, 64, 5, 1), "inverted bounds rejected")
      local text = "aé😀b"
      assert(h.utf8_prefix(text, 100) == text, "short text unchanged")
      assert(h.utf8_prefix(text, 2) == "a", "never splits a two-byte character")
      assert(h.utf8_prefix(text, 6) == "aé", "never splits a four-byte character")
      assert(h.utf8_prefix(text, 7) == "aé😀", "boundary prefix kept")
      assert(h.utf8_prefix(text, 0) == "", "zero limit")
      for limit = 0, #text do assert(utf8.len(h.utf8_prefix(text, limit)), "valid prefix") end
      local missing = h.preview("absent.md", 4096)
      assert(missing.unavailable == true, "failed read is unavailable")
      local many = {}
      for i = 1, 150 do many[i] = string.format("file-%03d.txt", i) end
      local body = string.rep("日本語\n\"\\\1", 300)
      local function listing(n, c)
        local shown = {}
        for i = 1, n do shown[i] = many[i] end
        return {paths=h.array(shown), paths_truncated=n < #many, readme={content=h.utf8_prefix(body, c)}}
      end
      local paths, bytes, best = h.fit_pair(listing, 1024, {1, 128}, {4, 4096})
      assert(paths >= 1 and bytes >= 4 and #best.readme.content > 0, "both parts kept")
      assert(#h.encode(best) <= 1024, "pair fits")
      assert(h.fit_pair(listing, 8, {1, 128}, {4, 4096}) == nil, "pair minimum must fit")
      h.tool {name="fit_ok", description="fit checked", parameters=h.object({}), run=function() return "" end}
    "#,
    )
    .unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(&dir)
        .args(["--preset", "minimum", "--extensions", "none", "--plugin"])
        .arg(dir.join("fit.lua"))
        .arg("--list-tools")
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    assert!(String::from_utf8_lossy(&out.stdout).contains("fit_ok"));
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn minimum_try_extension_reports_budget_overflow_and_errors_without_effects() {
    let dir = std::env::temp_dir().join(format!("hrns-trial-test-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    for i in 0..200 {
        fs::write(dir.join(format!("file-{i:03}.txt")), "x").unwrap();
    }
    fs::write(
        dir.join("candidate.lua"),
        r#"
      local h = hrns
      h.tool{name="list_all",description="all paths",parameters=h.object({}),
        run=function() return {paths=host.files('.').paths} end}
      h.tool{name="broken",description="errors",parameters=h.object({}),
        run=function() return host.write('x','y') end}
      h.tool{name="spin",description="loops",parameters=h.object({}),run=function() while true do end end}
      h.tool{name="needs_arg",description="skip",parameters=h.object({p={type='string'}},{'p'}),
        run=function(a) return a.p end}
    "#,
    )
    .unwrap();
    fs::write(
        dir.join("config.json"),
        json!({"extension_trial":true}).to_string(),
    )
    .unwrap();
    fs::write(dir.join("fixture.json"), json!([
        {"role":"assistant","tool_calls":[{"id":"a","type":"function","function":{"name":"try_extension",
          "arguments":json!({"path":"candidate.lua","budgets":[1024,65536]}).to_string()}}]},
        {"role":"assistant","content":"Trial observed."}
    ]).to_string()).unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(&dir)
        .args(["--preset", "minimum", "--config"])
        .arg(dir.join("config.json"))
        .arg("--fixture")
        .arg(dir.join("fixture.json"))
        .args(["-p", "test"])
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let state: Value =
        serde_json::from_slice(&fs::read(dir.join(".hrns/main.json")).unwrap()).unwrap();
    let output = state["messages"]
        .as_array()
        .unwrap()
        .iter()
        .find(|m| m["role"] == "tool")
        .unwrap()["content"]
        .as_str()
        .unwrap()
        .to_owned();
    let report: Value = serde_json::from_str(&output).unwrap();
    assert_eq!(report["activated"], false, "{report}");
    let runs = report["runs"].as_array().unwrap();
    let tool = |run: &Value, name: &str| {
        run["tools"]
            .as_array()
            .unwrap()
            .iter()
            .find(|t| t["tool"] == name)
            .unwrap()
            .clone()
    };
    assert_eq!(
        tool(&runs[0], "list_all")["within_budget"],
        false,
        "{report}"
    );
    assert_eq!(
        tool(&runs[1], "list_all")["within_budget"],
        true,
        "{report}"
    );
    assert!(tool(&runs[0], "broken")["error"].is_string(), "{report}");
    assert_eq!(tool(&runs[0], "needs_arg")["skipped"], "requires arguments");
    assert!(
        tool(&runs[0], "spin")["error"]
            .as_str()
            .unwrap()
            .contains("instruction budget"),
        "{report}"
    );
    assert!(!dir.join("x").exists(), "trial must not write");
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn minimum_try_extension_is_absent_by_default() {
    let dir = std::env::temp_dir().join(format!("hrns-trial-default-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(&dir)
        .args(["--preset", "minimum", "--list-tools"])
        .output()
        .unwrap();
    assert!(out.status.success());
    assert!(!String::from_utf8_lossy(&out.stdout).contains("try_extension"));
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn minimum_try_extension_fixture_replaces_workspace_and_is_removed() {
    let dir = std::env::temp_dir().join(format!("hrns-trial-fixture-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    fs::write(dir.join("README.md"), "small").unwrap();
    fs::write(
        dir.join("candidate.lua"),
        r#"
      local h = hrns
      h.tool{name="inspect",description="paths and preview",parameters=h.object({}),
        run=function()
          local page = host.read_page('README.md', 0, 64)
          return {paths=host.files('.').paths, readme=page.content}
        end}
    "#,
    )
    .unwrap();
    let fixture = vec![
        json!({"path":"README.md","content":"日本語\n".repeat(40)}),
        json!({"path":"src/f{n}.txt","content":"x","count":200}),
    ];
    fs::write(
        dir.join("config.json"),
        json!({"extension_trial":true}).to_string(),
    )
    .unwrap();
    fs::write(dir.join("fixture.json"), json!([
        {"role":"assistant","tool_calls":[{"id":"a","type":"function","function":{"name":"try_extension",
          "arguments":json!({"path":"candidate.lua","budgets":[1024],"fixture":fixture}).to_string()}}]},
        {"role":"assistant","tool_calls":[{"id":"b","type":"function","function":{"name":"try_extension",
          "arguments":json!({"path":"candidate.lua","budgets":[1024]}).to_string()}}]},
        {"role":"assistant","content":"Trials observed."}
    ]).to_string()).unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .arg("--root")
        .arg(&dir)
        .args(["--preset", "minimum", "--config"])
        .arg(dir.join("config.json"))
        .arg("--fixture")
        .arg(dir.join("fixture.json"))
        .args(["-p", "test"])
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let state: Value =
        serde_json::from_slice(&fs::read(dir.join(".hrns/main.json")).unwrap()).unwrap();
    let reports: Vec<Value> = state["messages"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|m| m["role"] == "tool")
        .map(|m| serde_json::from_str(m["content"].as_str().unwrap()).unwrap())
        .collect();
    let first = &reports[0]["runs"][0]["tools"][0];
    assert_eq!(reports[0]["fixture"], true, "{reports:?}");
    assert_eq!(first["within_budget"], false, "{reports:?}");
    let second = &reports[1]["runs"][0]["tools"][0];
    assert_eq!(second["within_budget"], true, "{reports:?}");
    assert!(second["preview"].as_str().unwrap().contains("small"));
    let leftovers: Vec<_> = fs::read_dir(dir.join(".hrns"))
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_name().to_string_lossy().starts_with("trial-"))
        .collect();
    assert!(leftovers.is_empty(), "trial fixture left behind");
    fs::remove_dir_all(dir).unwrap();
}

#[cfg(not(feature = "full"))]
#[test]
fn help_lists_only_what_this_build_has() {
    let out = Command::new(env!("CARGO_BIN_EXE_hrns")).arg("--help").output().unwrap();
    assert!(out.status.success());
    let help = String::from_utf8(out.stdout).unwrap();
    assert!(help.contains("--print") && help.contains("--task FILE"));
    for option in ["--web", "--daemon", "--queue", "--flow", "--deployment-snapshot", "hrns mcp", "Full"] {
        assert!(!help.contains(option), "{option} is Full-only");
    }
    assert!(!help.contains("\n@") && !help.contains("@PRESET@"));
}
