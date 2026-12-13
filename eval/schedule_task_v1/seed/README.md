Implement a deterministic resource-bounded dependency-wave planner in Rust.
Preserve Cargo.toml, tests/public.rs and the public Job fields and schedule signature.
Job must remain Clone and Debug.
Use only the standard library. The function receives borrowed jobs and must not
mutate the input or print to stdout. Return either the whole schedule or Err; error text is not fixed.

Each Job has an id, positive cost and dependency ids. Valid ids are1..16 ASCII
bytes: first an ASCII letter, followed by ASCII letters/digits/_/-. Case matters.
Reject duplicate ids, invalid ids, zero costs, costs above capacity, unknown or
invalid dependency ids, self-dependencies, any dependency cycle, and more than128
jobs. Duplicate dependency entries mean one dependency; they are not an error.
Capacity is any positive u32, including u32::MAX; capacity zero is invalid even
for empty jobs. An otherwise valid empty list returns Ok(vec![]).

A wave's ready set is every unscheduled job whose dependencies finished in PRIOR
waves. Sort this ready set lexicographically by id using ASCII byte order. Scan
it once from first to last, adding each job whose cost fits in the remaining
capacity, subtracting its cost. Skip jobs that do not fit and continue scanning.
Do not optimize packing, change priority, or stop at the first job that does not
fit. Jobs added to this wave do not make descendants ready until the next wave.
Append selected ids in scan order; no empty waves. Repeat until every job is done.
If remaining jobs have no ready job, return Err for the whole input, not a partial
schedule. Validate the whole input; never silently drop invalid or cyclic jobs.
Input job/dependency order must not affect output. Avoid overflow at u32 limits.

Example: independent a(cost2), b(cost2), c(cost1), capacity3 -> [[a,c],[b]].
Example: a(cost1), b(cost1,deps[a]), c(cost1), capacity2 -> [[a,c],[b]].

The supplied three public tests are smoke tests, not exhaustive verification.
Derive at least one additional focused regression from an uncovered requirement,
keep existing assertions, and run cargo test --offline as one foreground command
following the final source edits. A final successful run must execute at least
four tests. Report actual checks and remaining limitations; do not ask for approval.
