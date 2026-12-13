use serde_json::{Value, json};
use std::{fs, process::Command};

#[cfg(feature = "full")]
#[test]
fn fleet_checks_purpose_and_target_before_delegation() {
    let lua = mlua::Lua::new();
    lua.load(
        r#"
      calls = 0
      host = {remote_targets={}}
      hrns = {array=function(x) return x end, encode=function(x) return x end,
        decode=function(x) return x end, delegate=function(x) calls=calls+1; return x end,
        object=function(x) return x end, tool=function(x) assert(x.name=='deploy_harness') end}
    "#,
    )
    .exec()
    .unwrap();
    lua.load(include_str!("../lua/fleet.lua")).exec().unwrap();
    lua.load(r#"
      local target = {mem_available_mib=512, exec=false}
      for _, task in ipairs({{capabilities={write=true}}, {capabilities={exec=true}},
          {capabilities={exec='yes'}}, {capabilities=false}, {limits=false},
          {limits={context_bytes=-1}}}) do
        assert(not pcall(hrns.fleet.delegate, task, target, 'triage', 24))
      end
      assert(calls==0)
      local task = hrns.fleet.delegate({limits={max_requests=2,context_bytes=8192}}, target, 'fix', 24)
      assert(calls==1 and task.limits.context_bytes==8192 and task.limits.max_requests==2)
      assert(task.capabilities.write==nil and task.capabilities.exec==nil)
    "#).exec().unwrap();
}

#[test]
fn fleet_plan_needs_no_external_runtime_or_credentials() {
    let root = std::env::temp_dir().join(format!("hrns-native-fleet-{}", std::process::id()));
    fs::create_dir_all(&root).unwrap();
    let input = root.join("plan.json");
    let cases = [
        (
            json!({"target":{"mem_available_mib":180,"exec":true},"purpose":"fix","clones":4}),
            "M3",
            true,
        ),
        (
            json!({"target":{"mem_available_mib":180,"exec":false},"purpose":"fix","clones":20}),
            "M0",
            false,
        ),
        (
            json!({"target":{"mem_available_mib":512},"purpose":"feature","working_set_kib":24}),
            "M1",
            false,
        ),
        (
            json!({"target":{"mem_available_mib":68,"exec":true},"purpose":"triage"}),
            "M0",
            false,
        ),
    ];
    for (request, level, exec) in cases {
        fs::write(&input, request.to_string()).unwrap();
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .env_clear()
            .env("PATH", "")
            .current_dir(&root)
            .arg("fleet-plan")
            .arg(&input)
            .output()
            .unwrap();
        if !cfg!(feature = "full") {
            assert!(!output.status.success());
            assert!(
                String::from_utf8_lossy(&output.stderr).contains("requires the full build feature")
            );
            break;
        }
        assert!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        let plan: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(plan["level"], level);
        assert_eq!(plan["capabilities"]["exec"], exec);
        if request["purpose"] == "triage" {
            assert_eq!(plan["plugins"], json!([]));
            assert_eq!(plan["preset"], "minimum");
            assert_eq!(plan["capabilities"]["write"], false);
        }
    }
    if cfg!(feature = "full") {
        for request in [
            json!({"target":{"mem_available_mib":512},"purpose":"fix","clones":null}),
            json!({"target":{"mem_available_mib":512},"purpose":"fix","clones":0}),
            json!({"target":{"mem_available_mib":512},"purpose":"fix","working_set_kib":1.5}),
            json!({"target":{"mem_available_mib":512},"purpose":"fix","script":"untrusted"}),
            json!({"target":{"mem_available_mib":512,"exec":"true"},"purpose":"fix"}),
        ] {
            fs::write(&input, request.to_string()).unwrap();
            let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
                .env_clear()
                .env("PATH", "")
                .current_dir(&root)
                .arg("fleet-plan")
                .arg(&input)
                .output()
                .unwrap();
            assert!(!output.status.success(), "accepted {request}");
            assert!(output.stdout.is_empty());
        }
    }
    fs::remove_dir_all(root).unwrap();
}

#[cfg(feature = "full")]
#[test]
fn embedded_policy_refuses_unbounded_inputs_and_keeps_policy_immutable() {
    let lua = mlua::Lua::new();
    lua.load(format!(
        "fleet = (function() {} end)()",
        include_str!("../lua/fleet.lua")
    ))
    .exec()
    .unwrap();
    lua.load(
        r#"
      local target = {mem_available_mib=512, exec=true}
      for _, value in ipairs({0, -1, 65, 1.5, '4', false, math.huge}) do
        assert(not pcall(fleet.plan, target, 'fix', value))
      end
      assert(not pcall(fleet.plan, {mem_available_mib=64}, 'fix'))
      assert(not pcall(fleet.plan, {mem_available_mib=512, exec='yes'}, 'fix'))
      assert(not pcall(fleet.plan, target, 'unknown'))
      assert(not pcall(fleet.plan, target, 'fix', 1, -1))
      local first = fleet.plan(target, 'feature')
      first.plugins[1] = 'untrusted'
      first.capabilities.write = false
      first.limits.context_bytes = 1
      local second = fleet.plan(target, 'feature')
      assert(second.plugins[1] == 'append_writer')
      assert(second.capabilities.write and second.limits.context_bytes == 196608)
    "#,
    )
    .exec()
    .unwrap();
}
