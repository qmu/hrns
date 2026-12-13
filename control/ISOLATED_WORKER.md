# Native scoped children and Docker commands

The legacy Python `isolated_worker.py` and `bounded_workspace.py` launchers and
their own tests have been removed. Current Full uses native scoped children and
its Rust Docker executor, selected by embedded Lua. No Python worker-launch service
is required for that path.

The unused Python `workspace_snapshot.py` tar seed/export implementation and its
own tests are also removed. Current callers were audited: no active runtime or
evaluation imported it. Native declared-file binary handoff uses its own confined
copy and digest checks; no tar implementation was moved into evaluation helpers.
The old implementation is retained in Git at `2afb08d`.

See [native pipeline](../docs/native-pipeline.md), [native browser](../docs/native-browser.md),
[native secret broker](../docs/native-secrets.md) and [native SSH](../docs/native-ssh.md)
for current invocation, isolation, ownership, deadlines and recovery behavior.
The ordinary parent selects declared files, model, memory, preset and plugin
snapshots; Docker command containers have no network or credentials, a read-only
root and parent-controlled mounts. Credentialed network operations stay in the
native parent. A normal local scoped child is not claimed to be an OS sandbox.

The native Docker command executor stages workspace files into a container
`/workspace` tmpfs and writes validated changes back after the command. Its
default per-command limit is 64 MiB and 4096 inodes; parent configuration
`docker.workspace_quota` can select bounded byte and inode ceilings. The command
checks the mount before task effects. Actual Docker controls confirm a successful
write, rejection of a 2 MiB write under a 1 MiB limit, and inode exhaustion at
127 created files under a 128-inode limit, with container cleanup confirmed.
These are container command limits. Direct host writes and a quota across the
whole workspace lifetime remain open. The removed source and old measurements
remain available at Git commit `96dff17`; frozen evidence is unchanged.

Current tracked Python sources are evaluation or build helpers under `eval/` and
`scripts/`. See the [native product migration audit](../docs/history/native-product-migration.md)
for the inspected Full bundle and remaining platform-wide acceptance work.
