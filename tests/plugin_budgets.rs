#![cfg(feature = "standard")]

#[path = "support/plugin_temp.rs"]
mod plugin_temp;

use std::{fs, process::Command};

#[test]
fn source_gate_and_coding_tools_can_be_selected_independently() {
    for (preset, selection, gate, coding, verify) in [
        ("minimum", "none", false, false, false),
        ("minimum", "+source_gate,+verify", true, false, true),
        ("minimum", "+verify", false, false, true),
        ("standard", "-coding_tools", true, false, false),
        ("standard", "-source_gate", false, true, false),
    ] {
        let temp = plugin_temp::Temp::new();
        let plugin = temp.path().join("check.lua");
        let fixture = temp.path().join("reply.json");
        let root = temp.path().join("workspace");
        fs::create_dir_all(root.join("src")).unwrap();
        fs::write(&fixture, r#"[{"role":"assistant","content":"ok"}]"#).unwrap();
        fs::write(&plugin, format!(r#"-- hrns-plugin: adds
local h = hrns
local function loaded(name)
  for _, module in ipairs(h._load_record) do if module == name then return true end end
  return false
end
assert(loaded("source_gate") == {gate})
assert(loaded("coding_tools") == {coding})
assert(loaded("verify") == {verify})
assert(h.policy.verify == {verify} and h.policy.guidance == {verify})
assert((h.tools.edit_many ~= nil) == {coding})
assert((h.tools.lua_syntax ~= nil) == {coding})
local ctx = {{state={{}}}}
local write = h.tools.write.run({{path="sample.lua", content="return 1\n"}}, ctx)
assert(write == "wrote sample.lua (9 bytes)", write)
assert((h.core_edit_receipts ~= nil) == {gate})
local unchanged = h.tools.edit.run({{path="sample.lua", edits={{{{old="1",new="1"}}}}}}, ctx)
assert(unchanged == "edited sample.lua (0 replacements)")
local edit = h.tools.edit.run({{path="sample.lua", edits={{{{old="1",new=")"}}}}}}, ctx)
assert(edit:find("Lua syntax", 1, true) ~= nil == {gate}, edit)
assert(host.read("sample.lua") == "return )\n")
local ok, err = pcall(h.tools.edit.run, {{path="sample.lua", edits={{{{old="absent",new="1"}}}}}}, ctx)
assert(not ok and tostring(err):find("old text not found",1,true))
assert(host.read("sample.lua") == "return )\n")
if {gate} then
  assert(type(h.source_receipt("sample.lua", false).sha256) == "string")
end
if {verify} and not {gate} then
  h.tools.write.run({{path="src/main_mod.rs", content="pub fn first() {{}}"}}, ctx)
  local state = {{id="verify-standalone"}}
  for _, fn in ipairs(h.hooks.tool_end) do
    fn({{name="write",arguments=h.encode({{path="src/main_mod.rs"}}),result="wrote"}}, state)
  end
  assert(state.verify_rust_receipts.main_mod.paths["src/main_mod.rs"].sha256 ==
    host.file_receipt("src/main_mod.rs").sha256)
end
local ok, failure = pcall(h.tools.exec.run, {{command="exit 0"}}, ctx)
assert(not ok and tostring(failure):find("exec is disabled",1,true), tostring(failure))
if {coding} then
  local receipt = h.tools.source_receipt.run({{path="sample.lua"}}, ctx)
  assert(receipt.bytes == 9 and #receipt.sha256 == 64)
  local edited = h.tools.edit_many.run({{changes={{{{path="sample.lua", old="return", new="local x ="}},
    {{path="sample.lua", old=")", new="1"}}}}}}, ctx)
  assert(edited.changed_paths[1] == "sample.lua")
end
"#)).unwrap();
        let setup=Command::new(env!("CARGO_BIN_EXE_hrns")).args(["--preset",preset,"--extensions",selection,"--root"]).arg(&root)
            .arg("--fixture").arg(&fixture).args(["-p","init"]).output().unwrap();
        assert!(setup.status.success(),"{setup:?}");
        let output = Command::new(env!("CARGO_BIN_EXE_hrns"))
            .args([
                "--preset",
                preset,
                "--extensions",
                selection,
                "--no-exec",
                "--root",
            ])
            .arg(&root)
            .arg("--plugin")
            .arg(&plugin)
            .arg("--fixture")
            .arg(&fixture)
            .args(["-p", "x"])
            .env("HOME", temp.path())
            .output()
            .unwrap();
        assert!(
            output.status.success(),
            "{preset} {selection}: {}",
            String::from_utf8_lossy(&output.stderr)
        );
    }
}
