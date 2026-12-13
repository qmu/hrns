# Incremental frame repair task

Prospective repository repair family for controlled harness comparisons. This is
a new development task, now exposed in this repository, not a sealed holdout,
paid-run registration or broad coding benchmark. It supplements existing LRU,
dependency-wave, arithmetic and cumulative operational tasks rather than replacing
their failures. It measures a different concern: stream framing across chunks.

The candidate receives only `seed()` output: manifest/lockfile, three Rust source
files, four public tests and the complete specification. Fixes require inspecting
transport and decoder behavior; internal rewrites are permitted. The task requires
one additional focused regression and an observed successful foreground
`cargo test --offline` after final edits with at least five tests. Independent
functional acceptance alone does not discharge that operational requirement.

The parent oracle validates each hex chunk then parses a concatenated byte stream.
The independent Rust reference buffers and extracts frames incrementally. Cases
cover big endian headers, all single cuts of selected streams, split Unicode,
empty frames, exact64-byte limits, whole-input rejection after earlier output,
invalid UTF-8/sign/Unicode hex, and deterministic varied chunking. Payload results
are hex, so separators, NUL and empty entries remain unambiguous. No cases,
expected answers, oracle or reference enter candidate roots.

The grader uses the existing pinned no-network/read-only Rust executor:256MiB,
20seconds,64KiB captured output and32MiB build tmpfs. The trusted driver binds the
public function signature; expected outputs remain in the parent. Manifest/public
test hashes are checked inside the sandbox before untrusted source is compiled.
A modified public test or manifest refuses whole-task functional acceptance even
when all computed results match. Candidate sources are not host-opened by grading.

[Qualification](../evidence/frame-grader-qualification-20261115/README.md) records105
reference cases, eight runnable semantic faults, initial implementation, protected
input controls and public tests. All containers report cleanup confirmed. These
are grader controls, not model task repetitions or harness scores. Selected native
client tool/edit/test/export roundtrips now qualify as linked below; a separate
committed/pushed finite real-model comparison is still required. Preserve the closed old attempts;
do not treat this task as permission to repeat them until green.

```sh
PYTHONPATH=eval:eval/legacy_control python3 -m unittest frame_task_v1.test_oracle
PYTHONPATH=eval:eval/legacy_control python3 -m frame_task_v1.qualify --output /new/record/path
```

[Five-client synthetic workflow](../evidence/frame-five-client-qualification-20261115/README.md)
now qualifies native specification read, three-file write, five final-source-bound
local tests, independent105-case grading and completion/export/cleanup across hrns,
Pi, OpenCode, Codex and Claude Code. Initial image/profile and Claude fixture failures
remain retained. Real-model generation/comparison is still unregistered/unrun for
this family; supplied-reference success does not change harness quality scores.

Current comparison work has the following evidence. These are mechanism controls,
not accepted model-generated tasks or current harness scores.

| Gate | Evidence |
| --- | --- |
| Finite envelope and acceptance-first aggregation |[Prospective contract](../evidence/frame-comparison-contract-20261115/README.md)|
| Frozen frontend launch on five native clients |[Supplied-reference launch controls](../evidence/frame-frozen-launch-20261115/README.md)|
| Nonzero cache/read/write usage reconciliation |[Five-client cached controls](../evidence/frame-cached-accounting-20261115/README.md)|
| Production parent grant, stop and retained-state ownership |[Parent lifecycle controls](../evidence/frame-parent-lifecycle-20261115/README.md)|
| Combined controller/auth refusal stops remaining cells |[Final credential-free controller gate](../evidence/frame-live-controller-noauth-v2-20261115/README.md)|

`live.py` is implemented. Its registered entry point rejects prospective designs,
requires pushed inputs/launch/runtime closure and keeps the campaign finite.
The combined production-parent auth-refusal path passes with0provider calls,
7objects absent and4remaining clients unexercised. [Combined success and selected
second-request EOF controls](../evidence/frame-combined-qualification-20261115/README.md)
now pass on all five native clients with the prospective grant and no vendor calls.
EOF retains unresolved reservations and halts. Complete runtime/source/launch
manifests must still be refreshed before a separately pushed finite registration. No real-model comparison has started for this family.

## First real campaign — closed inconclusive

[Registered campaign](../evidence/frame-native-comparison-run-20261115/conclusion.md)
stops at Pi request1: native output has an unexpected field under the portable
contract. Parent ledger2,141 tokens, no unresolved reservation; missing completion
receipt prevents client reconciliation. Other four clients remain unexercised.
No retry or comparison score. Improve refusal diagnostics and preserve settled
usage independently of successful projection before a separate future experiment.
The earlier statements of unregistered status above describe the preceding controls.
