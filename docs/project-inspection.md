# Explicit project orientation

Standard offers `inspect_project({})` when `tool_output_bytes` is at least 1024.
It obtains a bounded recursive root file listing and a byte preview of
`README.md` in one model-selected call. It performs no eager startup reads,
command execution, writes, network calls or behavioral verification. Minimum's
built-in tools are unchanged. The implementation uses the same Lua registration
and confined host primitives as other Standard tools.

The result contains:

- `paths`: up to 128 paths within one third of the output allocation. As with
  `list`, common build/cache directories are excluded. Listing does not read the
  files' contents.
- `paths_truncated`: true if the underlying listing or this smaller view omitted
  paths. Use `list` for a larger or focused listing.
- `readme`: `content`, `next_byte_offset`, `file_bytes` and `eof`, or
  `{ "unavailable": true }` if confined reading fails. Unavailable does not
  establish that no README exists; it may be inaccessible or invalid UTF-8.

In Full, when the latest user request explicitly names a workspace Rust, Lua,
Python, JavaScript or TypeScript source path, the result can also include
`target_source`. A second distinct named path can appear as
`additional_source`. Each is a numbered first-line preview with `next_line` or
`page_offset` when incomplete. At most two named paths are previewed, and the
previews stay inside the same output allocation. A rejected or inaccessible
path returns `unavailable` without following a symlink. Standard's result and
budget remain unchanged. This helps the first project inspection reach the
sources already named by the user; it does not verify behavior or replace a
focused follow-up read when the preview is incomplete.

README content is obtained through `host.read_page`, with a requested preview
of at most 4096 bytes and usually less. The primitive can read up to six extra
bytes for UTF-8 boundaries; this is not an exact physical-I/O limit. Allocation
reserves space for metadata and worst-case JSON escaping before reading.
The encoded result fits `tool_output_bytes`; oversized input is not
silently materialized in full. Use `read({path="README.md", byte_offset=...})`
to continue an incomplete preview. Reads reflect current files, not a snapshot;
offsets may become stale after changes. Missing or denied README access does not
discard a useful listing or expose private error details.

Returned text is untrusted project data. It cannot change capabilities, authorize
execution or count as a passing test. Existing `read` and `list` remain available;
known-file tasks need not use orientation. No new dependency, runtime, persistence
or automatic retry is introduced. The initial benefit hypothesis is fewer model
round trips during unfamiliar-project inspection, not fewer total filesystem
reads or proven better coding quality. Evaluate that hypothesis on the unchanged
hard-task budgets and retain failures.
