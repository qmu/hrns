# Compilation feedback in Standard

Standard's public Lua workflow adds transient advice after a successful direct
`cargo check`, `cargo build`, `node --check`, `node -c`, or `rustc` invocation
containing a Rust source argument. Compiler query flags are excluded. Shell
strings are not parsed. These conservative forms are hints, not a complete
command classifier or a security boundary.

The next model request distinguishes compilation from behavioral verification
and suggests a focused execution when relevant behavior remains unchecked.
It recommends compiling and running in one invocation when temporary build
artifacts do not survive executor calls. Advice appears only when execution is
offered and more than one response remains. The final response can still return
an honest partial result. No continuation, action, permission or budget is added.

Advice is copied into the prepared request rather than persisted conversation
memory. A subsequent execution clears the previous compilation hint; this does
not certify that the subsequent command tested behavior. Independent grading
remains responsible for acceptance.

This policy lives in `lua/workflow.lua`, using the existing public hook API.
Minimum's binary is unchanged. A real Rust compile-and-run integration test,
180 Standard tests, 70 Minimum tests and an actual ARM64 transport control passed.
The ARM64 control uses synthetic model responses and executor receipts; it does
not measure model quality. Standard grew by 2,432 bytes to 1,403,064 bytes.
See the [qualification record](../eval/evidence/static-check-feedback-development-1.json).

For self-improvement, the same distinction applies to newly authored Lua:
source creation, independent exact-source validation, activation, revision
observation and actual tool use are separate evidence. Compilation feedback
does not bypass managed-module validation or promote a candidate. The
[dogfooding record](inspection-dogfood.md) retains unsuccessful combined trials;
this change does not establish a stable autonomous improvement loop.

## First prospective model observation

The [registered Rust repair observation](../eval/evidence/static-check-repair-live-interpretation-1.json)
passes the unchanged seven external cases using twelve requests and 36,437
tokens. Model and route receipts match; owned cleanup is confirmed. The model
reports library compilation and no runtime behavior tests available. That last
statement is a model claim, not an independent determination that testing was
impossible.

No compilation-feedback text was visible in the twelve recorded model requests.
Consequently this run does not exercise or establish the policy's efficacy.
Retained diagnostics omit command arguments, so the precise reason the direct
command classifier did not produce observable advice is unknown. There is no
retry or promotion of the historical scorecard. Future execution observation
must separate command forms safely rather than infer testing from exit code zero.

## Bounded execution observation

The development runner now records up to 128 executor requests using fixed
command-family labels (`rustc`, `cargo`, `node`, `sh`, `bash`, `env`, `other`,
`invalid`). For direct compilers it records only fixed flag booleans or one of
three known Cargo subcommands. Paths, arbitrary arguments, shell bodies and
stdout/stderr are omitted. Wrapper content remains opaque. Labels describe
argv syntax and do not authenticate the executable or prove test execution.

Each record starts as `not_returned`; only an actual return adds typed exit,
timeout, truncation and cleanup fields. Observation starts at the executor
callback, before policy checks, so it records requests rather than proof a
container started. If the 128-record limit is exceeded, the total request count
continues increasing and `complete` becomes false. Neither these facts nor
matching feedback text changes acceptance. The worker binary is unchanged.
See the [qualification](../eval/evidence/execution-observation-development-1.json).

The [single registered diagnostic model run](../eval/evidence/execution-observation-live-interpretation-1.json)
failed the original functional grading and exhausted twelve requests (37,952
tokens) without a normal finish. Two direct `rustc` source invocations returned
success. Feedback text was visible in requests nine and ten, establishing real
model delivery but no quality improvement. Three opaque shell invocations
returned nonzero status. The failed return preserved direct-change paths,
actual command outcomes and honest parent handoff; usage and owned cleanup
qualified. No shell contents are inferred from these receipts. The failed run
is retained without retry, and does not replace the prior successful observation
or update historical scorecards. A single observation cannot attribute the
failure to feedback.
