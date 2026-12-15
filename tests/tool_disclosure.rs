#![cfg(feature = "standard")]
use std::process::Command;
#[test]
fn workflow_has_latent_dispatch_from_first_request() {
    let temp = plugin_temp::Temp::new();
    let list = |args: &[&str]| {
        let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .current_dir(temp.path())
            .env("HOME", temp.path())
            .args(["--list-tools", "--preset", "standard"])
            .args(args)
            .output()
            .unwrap();
        assert!(out.status.success(), "{out:?}");
        String::from_utf8(out.stdout).unwrap()
    };
    let tools = list(&["--extensions", "+workflow"]);
    assert!(
        tools.contains("tool_call")
            && tools.contains("tool_discover")
            && !tools.contains("build_harness"),
        "{tools}"
    );
    assert!(list(&["--extensions", "+standard"]).contains("find_paths"));
    assert!(!list(&["--read-only"]).contains("find_paths"));
}

#[path = "support/plugin_temp.rs"]
mod plugin_temp;
#[test]
fn native_history_freezes_request_tools_across_tool_discover_and_routes_via_tool_call() {
    let temp = plugin_temp::Temp::new();
    let root = temp.path();
    std::fs::write(root.join("probe.lua"),r#"-- hrns-plugin: policy
local h=hrns
h.tool{name="late_probe",disclosure="deferred",description="probe",parameters=h.object({},{}),run=function()return "routed" end}
function h.run()
 local state=h.new_state("main","Fixed prefix")
 local tools=h.schemas(nil,state)
 local first=h.model(state,{messages=state.messages,tools=tools},false)
 table.insert(state.messages,first.message)
 local digest=assert(state.native_prefix_digest)
 assert(h.has_native_history(state))
 local found=h.tools.tool_discover.run({query="parent"},{state=state})
 assert(#found.schemas>0 and not h.encode(found):find("build_harness"))
 local next_tools=h.schemas(nil,state)
 assert(h.encode(tools)==h.encode(next_tools))
 -- Stop at the transport boundary. A real signed response requires its original broker.
 local sent=false
 host.complete=function(request)
   assert(h.encode(request.tools)==h.encode(tools))
   sent=true
   return {message={role="assistant",content="ok"}}
 end
 h.model(state,{messages=state.messages,tools=next_tools},false)
 assert(sent)
 assert(state.native_prefix_digest==digest)
 local call={id="proxy",type="function",["function"]={name="tool_call",arguments='{"name":"late_probe","arguments":{}}'}}
 local text,failed=h.execute(call,state)
 assert(not failed and text=="routed",text)
 local _,denied=h.execute(call,state,{tool_call=true})
 assert(denied)
 return "ok"
end
"#).unwrap();
    std::fs::write(root.join("reply.json"),r#"[{"role":"assistant","content":"native","_hrns_responses_output":[{"type":"reasoning","_hrns_anthropic_block":{"model":"claude-fixture"}}]},{"role":"assistant","content":"ok"}]"#).unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .current_dir(root)
        .env("HOME", root)
        .args([
            "--preset",
            "standard",
            "--extensions",
            "+workflow",
            "--plugin",
            "probe.lua",
            "--fixture",
            "reply.json",
            "-p",
            "x",
        ])
        .output()
        .unwrap();
    assert!(out.status.success(), "{out:?}");
}

#[test]
fn saved_reveals_follow_current_router() {
    let temp = plugin_temp::Temp::new();
    let root = temp.path();
    std::fs::write(root.join("probe.lua"),r#"-- hrns-plugin: policy
local h=hrns
for _,name in ipairs({"old_probe","current_probe"}) do
 h.tool{name=name,disclosure="deferred",description="test",parameters=h.object({},{}),run=function()return "yes" end}
end
h.register_tool_router{targets={"current_probe"}}
function h.run()
 local saved=h.new_state("main","fixed")
 saved.revealed_tools={old_probe=true,current_probe=true}
 host.load=function()return saved end
 local state=h.load_state()
 assert(not (state.revealed_tools or {}).old_probe,"restored unselected tool")
 local function check(name,permit,allowed)
  local shown=h.encode(h.schemas(allowed,state)):find('"name":"'..name..'"',1,true)~=nil
  local text,failed=h.execute({id="call",type="function",["function"]={name=name,arguments="{}"}},state,allowed)
  assert(shown==permit and (not failed)==permit,text)
 end
 check("old_probe",false)
 check("current_probe",true)
 state.depth=1
 check("current_probe",false)
 state.depth=0
 check("current_probe",false,{})
 h.flow={permits=function()return false end}
 check("current_probe",false)
 h.flow=nil
 h.tools.current_probe.run=function()error("changed")end
 check("current_probe",false)
 return "ok"
end
"#).unwrap();
    std::fs::write(root.join("reply.json"), "[]").unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_hrns"))
        .current_dir(root)
        .env("HOME", root)
        .args([
            "--preset",
            "standard",
            "--extensions",
            "+workflow,+tool_routing",
            "--fixture",
            "reply.json",
            "--plugin",
            "probe.lua",
            "-p",
            "x",
        ])
        .output()
        .unwrap();
    assert!(out.status.success(), "{out:?}");
}
