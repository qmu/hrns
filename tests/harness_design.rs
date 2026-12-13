//! Execution environment, plugin declarations, witness record and the RPC loop.
#![cfg(feature = "standard")]
#![cfg_attr(not(feature = "full"), allow(unused_imports))]
#[macro_use]
#[path = "support/task_boundary.rs"]
mod task_boundary;
use serde_json::{Value, json};
use std::{
    fs,
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Command, Output, Stdio},
    sync::atomic::{AtomicU64, Ordering},
};

struct Dir(PathBuf);
impl Dir {
    fn new() -> Self {
        static SEQ: AtomicU64 = AtomicU64::new(0);
        let path = std::env::temp_dir().join(format!("hrns-design-{}-{}", std::process::id(), SEQ.fetch_add(1, Ordering::Relaxed)));
        use std::os::unix::fs::DirBuilderExt;
        fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
        Self(path.canonicalize().unwrap())
    }
    fn put(&self, name: &str, data: impl AsRef<[u8]>) -> PathBuf {
        let path = self.0.join(name);
        fs::write(&path, data).unwrap();
        path
    }
}
impl Drop for Dir {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}

fn call(id: &str, name: &str, args: Value) -> Value {
    json!({"role":"assistant","content":null,"tool_calls":[{"id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}}]})
}
fn answer(text: &str) -> Value { json!({"role":"assistant","content":text}) }

fn hrns(root: &Dir, scratch: &Dir, messages: Vec<Value>, args: &[&str]) -> Output {
    let fixture = scratch.put(&format!("fixture-{}.json", messages.len()), serde_json::to_vec(&messages).unwrap());
    Command::new(env!("CARGO_BIN_EXE_hrns")).arg("--root").arg(&root.0).arg("--fixture").arg(fixture)
        .args(args).env_remove("HRNS_API_KEY").env_remove("HRNS_API_KEY_FILE").env_remove("HRNS_MODEL").env_remove("HRNS_BASE_URL")
        .output().unwrap()
}
fn ok(out: &Output) {
    assert!(out.status.success(), "stdout: {}\nstderr: {}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
}
fn tool_results(root: &Dir) -> Vec<String> {
    let state: Value = serde_json::from_slice(&fs::read(root.0.join(".hrns/main.json")).unwrap()).unwrap();
    state["messages"].as_array().unwrap().iter().filter(|m| m["role"] == "tool").map(|m| m["content"].as_str().unwrap().to_owned()).collect()
}

#[test]
fn actual_cargo_filtered_checks_still_request_the_edited_module() {
    skip_without_task_boundary!();
    let (root,scratch)=(Dir::new(),Dir::new());
    fs::create_dir(root.0.join("src")).unwrap();
    root.put("Cargo.toml","[package]\nname='check_scope'\nversion='0.1.0'\nedition='2021'\n");
    root.put("src/lib.rs","pub mod cache;\n");
    root.put("src/cache.rs","pub fn value() -> u32 { 0 }\n");
    let output=hrns(&root,&scratch,vec![
        call("edit","write",json!({"path":"src/cache.rs","content":"pub fn value() -> u32 { 1 }\n#[test] fn observes_value() { assert_eq!(value(),1); }\n"})),
        call("other","exec",json!({"command":"cargo test --offline other"})),
        answer("The filtered check returned."),
        call("module","exec",json!({"command":"cargo test --offline cache"})),
        answer("The edited module test passed."),
    ],&["--preset","standard","--extensions","+verify","--allow-exec","--json","-p","edit and test the module"]);
    ok(&output);
    let log=fs::read_to_string(root.0.join(".hrns/main.jsonl")).unwrap();
    assert!(log.contains("but ran cargo test only with filters"));
    assert_eq!(log.matches("Run its tests now, for example").count(),1);
}

fn record_cargo_scope_case(root: &Dir, scratch: &Dir, name: &str, output: &Output) {
    let Some(base)=std::env::var_os("HRNS_CARGO_SCOPE_EVIDENCE") else {return};
    let case=PathBuf::from(base).join(name);fs::create_dir_all(case.parent().unwrap()).unwrap();
    fs::create_dir(&case).unwrap();
    fs::write(case.join("stdout"),&output.stdout).unwrap();fs::write(case.join("stderr"),&output.stderr).unwrap();
    fs::write(case.join("result.json"),serde_json::to_vec_pretty(&json!({"exit_code":output.status.code(),"binary":env!("CARGO_BIN_EXE_hrns"),"preset":"standard","fixture_only":true})).unwrap()).unwrap();
    for relative in ["Cargo.toml","src/lib.rs","src/cache.rs",".hrns/main.json",".hrns/main.jsonl"] {
        let destination=case.join(relative);fs::create_dir_all(destination.parent().unwrap()).unwrap();
        fs::copy(root.0.join(relative),destination).unwrap();
    }
    for entry in fs::read_dir(&scratch.0).unwrap() {
        let entry=entry.unwrap();if entry.file_name().to_string_lossy().starts_with("fixture-") {
            fs::copy(entry.path(),case.join(entry.file_name())).unwrap();
        }
    }
}

#[test]
fn cargo_exclusion_and_name_collisions_do_not_verify_the_edited_module() {
    skip_without_task_boundary!();
    for (name,filter) in [("skip",vec!["--", "--skip", "cache"]), ("collision",vec!["restore_cache"]), ("no-run",vec!["--no-run"])] {
        let (root,scratch)=(Dir::new(),Dir::new());
        fs::create_dir(root.0.join("src")).unwrap();
        root.put("Cargo.toml","[package]\nname='check_scope'\nversion='0.1.0'\nedition='2021'\n");
        root.put("src/lib.rs","pub mod cache; #[test] fn restore_cache() { assert!(true); }\n");
        root.put("src/cache.rs","pub fn value() -> u32 { 0 }\n");
        let mut argv=vec!["cargo","test","--offline"];argv.extend(filter);
        let output=hrns(&root,&scratch,vec![
            call("edit","write",json!({"path":"src/cache.rs","content":"pub fn value() -> u32 { 1 }\n#[test] fn observes_value() { assert_eq!(value(),1); }\n"})),
            call("restricted","exec",json!({"command":argv.join(" ")})),
            answer("The unrelated check passed."),
            call("module","exec",json!({"command":"cargo test --offline cache::"})),
            answer("The edited module test passed."),
        ],&["--preset","standard","--extensions","+verify","--allow-exec","--json","-p","edit and test the module"]);
        record_cargo_scope_case(&root,&scratch,name,&output);
        ok(&output);
        let log=fs::read_to_string(root.0.join(".hrns/main.jsonl")).unwrap();
        assert!(log.contains("Run its tests now, for example"),"restricted command was incorrectly accepted as module coverage: {argv:?}");
        assert_eq!(log.matches("Run its tests now, for example").count(),1);
    }
}

#[test]
fn cargo_option_values_do_not_force_redundant_module_checks() {
    skip_without_task_boundary!();
    for (name,options) in [("manifest",vec!["--manifest-path","Cargo.toml"]),("threads",vec!["--","--test-threads","1"]),("lib",vec!["--lib"])] {
        let (root,scratch)=(Dir::new(),Dir::new());fs::create_dir(root.0.join("src")).unwrap();
        root.put("Cargo.toml","[package]\nname='check_scope'\nversion='0.1.0'\nedition='2021'\n");
        root.put("src/lib.rs","pub mod cache;\n");root.put("src/cache.rs","pub fn value()->u32 {0}\n");
        let mut argv=vec!["cargo","test","--offline"];argv.extend(options);
        let out=hrns(&root,&scratch,vec![
          call("edit","write",json!({"path":"src/cache.rs","content":"pub fn value()->u32 {1}\n#[test] fn observes() {assert_eq!(value(),1);}\n"})),
          call("check","exec",json!({"command":argv.join(" ")})),answer("Full observed checks passed.")],
          &["--preset","standard","--extensions","+verify","--allow-exec","--json","-p","edit and test"]);
        record_cargo_scope_case(&root,&scratch,name,&out);
        ok(&out);let log=fs::read_to_string(root.0.join(".hrns/main.jsonl")).unwrap();
        assert!(!log.contains("Run its tests now, for example"),"ordinary option value was treated as a filter: {argv:?}");
    }
}

#[test]
fn fixture_failure_feedback_keeps_the_source_check_pending() {
    skip_without_task_boundary!();
    let presets=if cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
    for preset in presets {
        let (root,scratch)=(Dir::new(),Dir::new());
        let failure=json!({"command":"printf 'offline fixture exhausted' >&2; exit 1"});
        let out=hrns(&root,&scratch,vec![
            call("edit","write",json!({"path":"check.rs","content":"pub fn value()->u32 { 1 }\n"})),
            call("first","exec",failure.clone()),call("second","exec",failure),
            answer("The fixture failed."),answer("The source remains unverified.")],
            &["--preset",preset,"--extensions","+verify","--allow-exec","--json","-p","make a focused change"]);
        ok(&out);
        let results=tool_results(&root);
        assert_eq!(results.iter().filter(|r|r.contains("fixture_note=")).count(),1);
        let state:Value=serde_json::from_slice(&fs::read(root.0.join(".hrns/main.json")).unwrap()).unwrap();
        assert_eq!(state["source_edit_needs_check"],true);
        assert!(String::from_utf8_lossy(&out.stdout).contains("\"status\":\"partial\""));
    }
}

#[test]
fn standalone_rust_checks_bind_sources_binary_dependencies_and_nonempty_test_results() {
    skip_without_task_boundary!();
    let cases=["passed","zero","failed","source_changed","binary_changed","unrelated",
        "compile_only","missing_deps"];
    for case in cases {
      let presets=if case=="passed" && cfg!(feature="full") {vec!["standard","full"]} else {vec!["standard"]};
      for preset in presets {
        let (root,scratch)=(Dir::new(),Dir::new());
        let source=if case=="failed" {"#[test] fn observes() { assert_eq!(1,2); }\n"}
          else {"#[test] fn observes() { assert_eq!(1,1); }\n"};
        root.put("other.rs","#[test] fn other() { assert!(true); }\n");
        let mut messages=vec![call("edit","write",json!({"path":"check.rs","content":source}))];
        let input=if case=="unrelated" {"other.rs"} else {"check.rs"};
        // Keep the Linux libtest executable within the binary receipt byte limit.
        let mut compile=vec!["rustc","--test",input,"-Cstrip=symbols","-o",".hrns-test-bin"];
        if case!="missing_deps" {compile.push("--emit=link,dep-info");}
        messages.push(call("compile","exec",json!({"command":compile.join(" ")})));
        if case=="source_changed" {
          messages.push(call("mutate","write",json!({"path":"check.rs","content":"#[test] fn observes() { assert_eq!(1,2); }\n"})));
        }
        if case=="binary_changed" {
          messages.push(call("mutate","exec",json!({"command":"printf 'changed' >> .hrns-test-bin"})));
        }
        if case!="compile_only" {
          let run=if case=="zero" {"./.hrns-test-bin not_a_test"} else {"./.hrns-test-bin"};
          messages.push(call("run","exec",json!({"command":run})));
        }
        messages.extend([answer("Observed available checks."),answer("Reporting verification limits.")]);
        let out=hrns(&root,&scratch,messages,
          &["--preset",preset,"--extensions","+verify","--allow-exec","--json","-p","edit and check standalone Rust"]);
        ok(&out);
        let state:Value=serde_json::from_slice(&fs::read(root.0.join(".hrns/main.json")).unwrap()).unwrap();
        let verified=case=="passed";
        assert_eq!(state["source_edit_needs_check"].as_bool().unwrap_or(false),!verified,"{case}/{preset}");
        let results=tool_results(&root);
        if verified {
          assert!(results.iter().any(|r|r.contains("rust_test_check={\"passed\":1,\"verified\":true}")),"{results:?}");
          assert!(state["source_check_receipt"]["binary"]["sha256"].is_string());
        }
        let events:Vec<Value>=String::from_utf8_lossy(&out.stdout).lines()
          .filter_map(|s|serde_json::from_str::<Value>(s).ok()).filter_map(|e|e.get("event").cloned()).collect();
        let deferred=events.iter().any(|e|e["type"]=="finish_deferred"
          && e["reason"].as_str().unwrap_or("").contains("source edit still lacks"));
        assert_eq!(deferred,!verified,"{case}/{preset}: {}",String::from_utf8_lossy(&out.stdout));
        // A check observation does not manufacture an explicit completion claim.
        assert!(events.iter().filter(|e|e["type"]=="done").all(|e|e["status"]=="partial"));
      }
    }
}

#[test]
fn an_environment_serves_files_and_commands_and_the_local_root_stays_untouched() {
    skip_without_task_boundary!();
    let (local, remote, scratch) = (Dir::new(), Dir::new(), Dir::new());
    remote.put("input.txt", "from the environment\n");
    let config = scratch.put("config.json", json!({"environment_command":
        [env!("CARGO_BIN_EXE_hrns"), "env-serve", "--root", remote.0.to_str().unwrap()]}).to_string());
    let out = hrns(&local, &scratch, vec![
        call("r", "read", json!({"path":"input.txt"})),
        call("w", "write", json!({"path":"made.txt","content":"written remotely"})),
        call("x", "exec", json!({"command":"cat made.txt > copied.txt; pwd"})),
        answer("Done."),
    ], &["--config", config.to_str().unwrap(), "--allow-exec", "-p", "go"]);
    ok(&out);
    let results = tool_results(&local);
    assert!(results[0].contains("from the environment"), "{results:?}");
    assert!(results[2].contains(remote.0.to_str().unwrap()), "{results:?}");
    assert_eq!(fs::read_to_string(remote.0.join("made.txt")).unwrap(), "written remotely");
    assert_eq!(fs::read_to_string(remote.0.join("copied.txt")).unwrap(), "written remotely");
    assert!(!local.0.join("made.txt").exists() && !local.0.join("copied.txt").exists());
}

#[test]
fn a_missing_environment_never_falls_back_to_local_files() {
    let (local, scratch) = (Dir::new(), Dir::new());
    let config = scratch.put("config.json", json!({"environment_command":["/bin/false"]}).to_string());
    let out = hrns(&local, &scratch, vec![answer("Done.")], &["--config", config.to_str().unwrap(), "-p", "go"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("environment"));
}

#[test]
fn an_adds_plugin_may_add_a_tool_but_not_replace_host_behaviour() {
    let (root, scratch) = (Dir::new(), Dir::new());
    let adds = scratch.put("adds.lua", "-- hrns-plugin: adds\nhrns.tool{name='greet',description='hi',parameters=hrns.object({},{}),run=function() return 'hello' end}\n");
    let out = hrns(&root, &scratch, vec![call("g", "greet", json!({})), answer("Done.")], &["--plugin", adds.to_str().unwrap(), "-p", "go"]);
    ok(&out);
    assert_eq!(tool_results(&root)[0], "hello");
    let sneaky = scratch.put("sneaky.lua", "-- hrns-plugin: adds\nhost.write = function() end\n");
    let out = hrns(&root, &scratch, vec![answer("Done.")], &["--plugin", sneaky.to_str().unwrap(), "-p", "go"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("replaced host.write"), "{}", String::from_utf8_lossy(&out.stderr));
    let policy = scratch.put("policy.lua", "-- hrns-plugin: policy\nlocal write = host.write\nhost.write = function(...) return write(...) end\n");
    ok(&hrns(&root, &scratch, vec![answer("Done.")], &["--plugin", policy.to_str().unwrap(), "-p", "go"]));
    let silent = scratch.put("silent.lua", "local x = 1\n");
    let out = hrns(&root, &scratch, vec![answer("Done.")], &["--plugin", silent.to_str().unwrap(), "-p", "go"]);
    ok(&out);
    assert!(String::from_utf8_lossy(&out.stderr).contains("does not declare"));
}

#[test]
fn the_host_writes_a_witness_of_every_effect() {
    skip_without_task_boundary!();
    let (root, scratch) = (Dir::new(), Dir::new());
    ok(&hrns(&root, &scratch, vec![
        call("w", "write", json!({"path":"a.txt","content":"abc"})),
        call("x", "exec", json!({"command":"exit 3"})),
        answer("Done."),
    ], &["--allow-exec", "-p", "go"]));
    let lines: Vec<Value> = fs::read_to_string(root.0.join(".hrns/witness.jsonl")).unwrap().lines().map(|l| serde_json::from_str(l).unwrap()).collect();
    assert_eq!(lines[0]["op"], "write");
    assert_eq!(lines[0]["path"], "a.txt");
    assert_eq!(lines[0]["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    assert_eq!(lines[1]["op"], "exec");
    assert_eq!(lines[1]["exit_code"], 3);
    assert_eq!(lines.len(), 2);
}

#[cfg(feature = "full")]
#[test]
fn rpc_runs_several_turns_in_one_session() {
    let (root, scratch) = (Dir::new(), Dir::new());
    let fixture = scratch.put("fixture.json", serde_json::to_vec(&json!([answer("first"), answer("second")])).unwrap());
    let mut child = Command::new(env!("CARGO_BIN_EXE_hrns")).arg("--root").arg(&root.0).arg("--fixture").arg(fixture).arg("--rpc")
        .env_remove("HRNS_API_KEY").env_remove("HRNS_API_KEY_FILE").env_remove("HRNS_MODEL").env_remove("HRNS_BASE_URL")
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().unwrap();
    let mut stdin = child.stdin.take().unwrap();
    let mut lines = BufReader::new(child.stdout.take().unwrap()).lines().map(|l| serde_json::from_str::<Value>(&l.unwrap()).unwrap());
    assert_eq!(lines.next().unwrap()["type"], "rpc_ready");
    let mut reply = |id: u64, request: Value| {
        writeln!(stdin, "{request}").unwrap();
        lines.by_ref().find(|line| line["id"] == id).unwrap()
    };
    assert_eq!(reply(1, json!({"id":1,"method":"turn","params":{"prompt":"one"}}))["result"]["response"], "first");
    assert_eq!(reply(2, json!({"id":2,"method":"turn","params":{"prompt":"two"}}))["result"]["response"], "second");
    assert!(reply(3, json!({"id":3,"method":"nope"}))["error"].is_string());
    assert_eq!(reply(4, json!({"id":4,"method":"shutdown"}))["result"], json!({}));
    assert!(child.wait().unwrap().success());
    let state: Value = serde_json::from_slice(&fs::read(root.0.join(".hrns/main.json")).unwrap()).unwrap();
    let users = state["messages"].as_array().unwrap().iter().filter(|m| m["role"] == "user").count();
    assert!(users >= 2, "both turns are in the saved session");
}

#[test]
fn independent_commands_of_one_response_run_at_once_and_report_in_order() {
    let (root,scratch)=(Dir::new(),Dir::new());
    let calls:Vec<Value>=(0..4).map(|i| json!({"id":format!("c{i}"),"type":"function","function":{"name":"exec",
        "arguments":json!({"command":format!("perl -MTime::HiRes=time -e 'printf qq(start=%.3f\\n), time'; sleep 1; echo value-{i}; perl -MTime::HiRes=time -e 'printf qq(end=%.3f\\n), time'")}).to_string()}})).collect();
    let output=hrns(&root,&scratch,vec![
        json!({"role":"assistant","content":null,"tool_calls":calls}),
        answer("All four values were printed."),
    ],&["--profile","core","--access","full","--allow-exec","--json","-p","run the four checks"]);
    ok(&output);
    let results=tool_results(&root);
    assert_eq!(results.len(),4);
    for (i,result) in results.iter().enumerate() { assert!(result.contains(&format!("value-{i}")),"{result}"); }
    // They ran at once when every command started before any finished. A loaded machine
    // slows them all but does not change that, so the check does not depend on wall time.
    let stamp=|result:&String,key:&str|->f64 { result.lines().find_map(|l| l.trim().strip_prefix(key)).unwrap().trim().parse().unwrap() };
    let last_start=results.iter().map(|r| stamp(r,"start=")).fold(f64::MIN,f64::max);
    let first_end=results.iter().map(|r| stamp(r,"end=")).fold(f64::MAX,f64::min);
    assert!(last_start<first_end,"the four commands did not overlap: {results:?}");
    let log=String::from_utf8_lossy(&output.stdout);
    assert_eq!(log.matches("\"tool_start\"").count(),4);
    assert_eq!(log.matches("\"tool_end\"").count(),4);
}

#[test]
fn a_batch_with_an_edit_stays_sequential() {
    let (root,scratch)=(Dir::new(),Dir::new());
    let calls=vec![
        json!({"id":"w","type":"function","function":{"name":"write","arguments":json!({"path":"a.txt","content":"x\n"}).to_string()}}),
        json!({"id":"e","type":"function","function":{"name":"exec","arguments":json!({"command":"cat a.txt"}).to_string()}}),
    ];
    let output=hrns(&root,&scratch,vec![
        json!({"role":"assistant","content":null,"tool_calls":calls}),
        answer("Wrote and read it."),
    ],&["--profile","core","--access","full","--allow-exec","--json","-p","write then read"]);
    ok(&output);
    let results=tool_results(&root);
    assert!(results[1].contains("x"),"{results:?}");
}

/// One response that reads many files stops reading once its results reach an eighth of the
/// context; the rest are answered, not run, and can be read in the next response.
#[test]
fn one_response_cannot_read_more_than_its_share_of_the_context() {
    let (root,scratch)=(Dir::new(),Dir::new());
    for i in 0..12 { root.put(&format!("f{i}.txt"), "x".repeat(6000).into_bytes()); }
    let calls:Vec<Value>=(0..12).map(|i| json!({"id":format!("r{i}"),"type":"function","function":{"name":"read",
        "arguments":json!({"path":format!("f{i}.txt")}).to_string()}})).collect();
    let output=hrns(&root,&scratch,vec![
        json!({"role":"assistant","content":null,"tool_calls":calls}),
        answer("Read what fit."),
    ],&["--profile","core","--json","-p","read the files"]);
    ok(&output);
    let results=tool_results(&root);
    assert_eq!(results.len(),12);
    let withheld=results.iter().filter(|r| r.contains("this read was not executed")).count();
    assert!(results[0].contains("xxxx"),"the first read runs");
    assert!(withheld>0 && withheld<12,"later reads wait for the next response: {withheld}");
}
