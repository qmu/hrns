# Native Full parent

The Python fleet implementation and its three superseded evaluation launchers
have been removed. The product parent is the Full Rust binary with embedded Lua;
no Python fleet service is started or required.

```sh
cargo build --release --locked --features full --bin hrns
# Interactive parent with TUI:
target/release/hrns --root /project
# Always-on parent; queue must be outside the workspace:
target/release/hrns --daemon /operator/queue --root /project
# Web editor, recorded results and submission to that queue:
target/release/hrns --web --web-queue /operator/queue --root /project
```

- [Resource planning and native pipeline](../docs/native-pipeline.md): embedded Lua
  policy, selected model/preset/plugins, explicit inputs/outputs, Docker execution.
- [Generation and revision](../docs/lua-recipes.md): the native parent's
  `build_harness` tool retains measured candidates and failures.
- [Always-on queue](../docs/native-daemon.md): bounded Lua scheduling, durable state,
  exclusive same-host ownership and interrupted outcomes without automatic replay.
- [SSH children](../docs/native-ssh.md): native deployment and recovery with parent
  inference and credentials retained on the parent.
- [Native secret broker](../docs/native-secrets.md): HTTPS/mTLS, cookies, OAuth, S3
  signing and Drive upload through parent-selected actions.
- [Web UI](../ui/README.md): pipeline editing, captured job specifications, result
  graph, queue status and conversations. No mandatory approval dialog.

Cross-host distributed ownership and automatic repair of generated cloud stages
remain open. Do not infer them from same-host takeover or a completed prepared
pipeline. Current tracked Python sources are evaluation or build helpers;
the native controller replaced the earlier Python files under `control/`.

`generated/` retains historical Lua candidates; `images/pipeline/` is an optional
explicit task toolchain for Chromium/PDF/DuckDB, not the harness runtime. Historical
Python source is available in Git at commit `92ccc41`; evidence under
`eval/evidence/` remains unchanged. Current evaluations use `run_native_pipeline.py`
and the native generation/cloud helpers, not the removed Python fleet.
