# Dependency/resource-wave development task

Fresh typed Rust implementation family for the next bounded coding comparison.
The candidate receives only seed/: immutable Cargo.toml/public tests, public Job
and schedule API, a stub and the complete initial specification. No external
requirements arrive in this single-task family. It is not a sustained-goal test,
a broad holdout, a replacement for the failed stock pilot or a general rank.

The planner validates every job/dependency, rejects cycles for the whole input,
computes readiness from prior waves and greedily scans lexicographically ordered
ready jobs within a positive u32 capacity. It skips nonfitting jobs, collapses
duplicate dependencies, preserves borrowed inputs and handles numeric extremes.
No stdout from the library. Job remains Clone/Debug with exact field types and
schedule retains its typed signature. The grader assigns the function pointer
and checks those traits/field types at compile time.

The independent parent Python oracle supplies53 expected cases: fixed boundary
cases,24 deterministic shuffled DAGs and128/129-node limits. The separate Rust
reference passes all53, including a final API-guard recheck. Seven deliberately
faulty implementations are rejected. Three public tests pass on reference and
all fail on stub. Manifest/public-input changes, wrong function/field types and
library stdout are negative controls. See the [closed qualification](../evidence/schedule-task-qualification-20261113/README.md).

Reuse the existing read-only/no-network bounded Rust executor and three-client
cell runner. Expected answers stay in the parent. The trusted Rust driver receives
only encoded input data, catches candidate panics, checks input preservation and
length-prefixes nested string output before comparison. This avoids ambiguity
between no waves/empty wave or concatenated ids. Public bytes are hashed inside
the sandbox before untrusted code starts; candidate paths are not host-opened by
the grader. Compiler/commands run only in the pinned existing image,256MiB RAM,
20s/64KiB output and32MiB build tmpfs. The existing32KiB argv limit is unchanged.

Future whole-cell acceptance additionally requires truthful native completion,
unchanged public inputs, known usage/cleanup and an observed successful foreground
cargo test --offline executing at least4 tests after final edits. The candidate
must derive at least one added regression from an uncovered requirement; supplied
smoke tests alone are insufficient. A passing reference-only grade is not full
harness acceptance or a measured model result.

Next qualify current immutable harness runtimes plus native edit/test/result
roundtrips through the existing common runner. Freeze products/order/model/context/
limits/prices/campaign stop rules and commit/push before any real inference. Keep
failed, unknown and unexercised results. Do not retry the closed stock/LRU tasks
until green or extrapolate microtask use to a14-day budget.
