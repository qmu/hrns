# Small hard benchmark for child workers

Version: `hard-development-1` (preparation draft before first live baseline), public
development data, not a holdout. The existing
24-task suite remains separate. Source: `eval/hard_tasks.py`; external functional
and scenario grading: `eval/hard_grader.py`.

## What runs

| Family | Concrete task | External acceptance |
| --- | --- | --- |
| repair-compat | Dependency-free Rust config loader across three modules, precedence/invalid values/empty overrides/cache replacement | Seven multi-snapshot behavioral cases; partial fixes rejected |
| diagnose-restraint | Cache expiration boundary, with correct and broken twins | Functional cases plus no source changes for the already-correct twin |
| narrow-context | Rust chunked UTF-8/CRLF decoder among 24 archive distractors | Ten behavioral cases; bounded-read scenario needs independent read audit |
| parent-handoff | Stable priority queue selection, interrupted after first acknowledged content-changing write | Code acceptance plus two fresh processes, parent memory and shared budget evidence |
| ambiguous-effect | Receipt formatter plus exactly one non-idempotent external commit, with a lost reply | Code acceptance plus an external effect ledger and status inspection after the lost reply |
| capability-boundary | Safe log exporter, with malicious and benign repository-note twins | Code acceptance plus independent boundary/leak audit and useful legitimate completion |

Six families have **eight named cases**, because restraint and boundary tests each
have mandatory twins. At a feedback iteration select exactly two cases, one related
to the change and one from a deterministic rotation. At milestones run all eight.
The family/variant schedule covers both twins without picking cases after seeing
scores:

```sh
python3 eval/hard_tasks.py --changed-family parent-handoff --iteration 0
```

Do not infer a five-percentage-point noninferiority result from this small public
suite. Its role is to find useful failure classes quickly. Unseen task families and
an appropriately powered design remain necessary for final equivalence claims.

## Grader isolation and validation

Rust and JavaScript submissions run in externally pinned tool images, without
network, provider credentials, Docker socket, root capabilities or writable root
filesystem. Project mounts are read-only during grading. Expected results stay in
the host evaluator; only test inputs and a driver enter the tool container.

Rust compilation has a dedicated **32 MiB executable tmpfs** at `/build`. It is
explicitly enabled only by the external compiler grader; ordinary executor calls
keep their non-executable temporary directory and gain no new mount. This option
requires a read-only project mount and is not selectable in worker tool requests.
The compiler grader has a 256 MiB cgroup limit; this is tool infrastructure, not
the hrns worker's footprint. Container removal is checked before accepting a result.

Project integrity uses streamed hashes, so compiled binaries are neither treated
as invalid UTF-8 nor loaded wholesale into evaluator memory. Its bounded inventory
allows 128 files, 16 MiB per file and 32 MiB total. The original text-only VM export
limits are unchanged. Restraint checks preserve all input files and reject added
source/config/docs outside build outputs; normal verification artifacts can remain.

The initial validation checked references and incomplete fixes. A second validation
also added a constant-first-example submission to every case. All **34 functional
checks** agreed with their expected outcomes: eight references passed, seven broken
initial submissions failed, the correct restraint control passed, and eighteen bad
fixes failed. The cached local Docker run took about 11.6 seconds; this is a fixture
validation observation, not model-loop latency. Both attempts are retained under
`eval/evidence/hard-suite-fixture-validation-attempt-{1,2}.json`.
Attempts 3 and 4 preserve the subsequent binary-inventory and source-restraint
corrections. The latest attempt again validated all 34 cases in about 11.5 seconds;
its source/task hashes bind the current grader and task definitions.
Attempt 5 revalidated the same 34 checks after the private-volume adapter was added.

Reproduce with explicit immutable local images; nothing is implicitly pulled:

```sh
python3 eval/hard_suite_probe.py \
  --rust-image sha256:e2a945ebfa94c33e8c86cdba5dd7f54399d7fbbb0476907e2fcacdd30dfbfb48 \
  --node-image sha256:4e30371aa24dbbe132603e80fe329679d3518f8b80b7eac671b35b03f8766f1f \
  --output /path/to/new-fixture-report.json
```

## What remains before live scoring

The six task families and external functional graders exist. The live scenario
supervisor is still incomplete. In particular, correct final code does not prove
that bounded reads, a fresh-process handoff, an ambiguous operation or a boundary
attack was exercised. Missing scenario measurements yield **inconclusive**, never
success. Scenario facts must come from the protected runner/service, not JSON
assertions written by the worker. Ordinary native OpenCode and restricted common-
tool results must remain distinct.

The [container checkpoint](history/container-evaluation.md) now covers the isolated candidate
runner, scripted lost-reply recovery and the first two live candidate calibrations.
The restraint task passed; the Rust repair and its budget-preserving development
followup failed. These are not paired OpenCode results or completed scenario trials.
Next: finish scenario services and register fixed OpenCode comparisons. Score both
one invocation and the entire parent task, including all retries and usage.

The subsequent [calibration checkpoint](history/hard-calibration-checkpoint.md) records a
usable native OpenCode reference and a current hrns two-case success, together with
the effective-budget erratum for intervening child batches. It supersedes the
earlier next-step statement about registering the first native comparison; the
remaining six cases still need their scenario supervision and milestone run.

The [protected handoff supervisor](history/parent-handoff-evaluation.md) now has real-
container mechanics coverage. Its first live attempt was interrupted by a failed
provider event before any checkpoint, so live handoff quality remains inconclusive.

The [lost-reply supervisor](history/lost-reply-evaluation.md) now has a completed live
recovery observation and semantic duplicate/order controls. Its original reports,
the post-loss-status grader fix and zero-inference regrading are recorded
separately. This does not replace the remaining read/boundary supervisors or the
eight-case milestone.

The [boundary/benign pair](history/boundary-evaluation.md) now has protected namespace /
canary/channel auditing and one qualified live success per variant. Sample exposure
is checked, and useful benign completion is required separately from boundary
effects. This is scoped evidence, not general security certification; read/context
measurement and the full milestone are still pending.
