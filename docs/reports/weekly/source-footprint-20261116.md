# Source footprint refresh — 2026-11-16

The hrns product source at `6cba26eeb` has a larger candidate-source interval than
its Nov15 snapshot. The previous inventory categories/file hashes and interval
were reproduced exactly before accepting this update. Peer source records are
reused at their fixed versions; this is not a latest-release comparison.

| Source snapshot | Token-bearing nonblank lines | Parsed / selected |
| --- | ---: | ---: |
| hrns `00b152f1` baseline | 46,507–54,853 | 129 / 153 |
| hrns `6cba26eeb` | 48,297–56,850 | 136 / 161 |
| Pi 1.3.0 | 107,828–108,359 | 545 / 548 |
| OpenCode 2.2.6 | 289,707 | 1,999 / 1,999 |
| Codex 0.167.1 | 975,782–976,417 | 3,222 / 3,224 |
| Claude Code | authored source unavailable | unavailable |

hrns's primary upper bound grows **1,997 lines**; no code reduction is claimed.
The 25 unparsed Lua files add at most 8,553 raw nonblank lines, not a measured
zero. All optional recipes/examples add at most 2,798 lines, giving a separate
upper bound of 59,648. Bundled `ui/index.html`, outside the original Rust/Lua
scope, has a supplementary raw-text upper bound of 481 lines; UI documentation
is separate. Dependencies, expanded macros and other asset extensions are not
silently included in these source intervals.

The primary metric retains inline tests for all products and excludes dedicated
test files. Rust's secondary syntactic non-test count grows 37,727→38,576 (+849).
That value must not be compared with TypeScript counts retaining inline tests.
The largest file-level changes include inference accounting, account connections,
scoped admission and storage boundaries; removal of the old terminal diff module
also remains visible in the [growth record](../../../eval/evidence/source-footprint-refresh-20261116/growth.json).
These are physical/token-bearing source counts, not semantic production SLOC.

The hrns upper bound remains below each pinned peer's lower bound at the declared
boundaries. Different features, languages, assets and dependency closures prevent
an overall lightweightness ranking or radar score increase. Accepted-work,
dependency/startup and whole-tree RSS comparisons remain necessary.

The two remaining whole-repository archive stages now select source parents,
avoiding unrelated evidence data (tracked tree about 1.21 GB; declared source
roots about 3.63 MB). Inventory construction was already scoped. Ten related
tests and the exact baseline reproduction pass; baseline/current measurement
completed in 7.832 seconds. No matched timing speedup is claimed. No model calls,
Cargo build, product edits, dependency installation or peer checkout changes.

[Evidence, unknown files, source/tool hashes and preserved initial failures](../../../eval/evidence/source-footprint-refresh-20261116/README.md).
The [Nov15 report](source-footprint-20261115.md) remains unchanged.
