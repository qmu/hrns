# Independent candidate validation

This is the validation/cache stage of the requested self-improvement loop.
Validation itself does **not** activate code. Optional
[managed live modules](live-modules.md) provide activation and rollback separately.
Ordinary startup `--plugin` still loads explicitly trusted operator code.

For work resumed after a partial result, keep the previous source in a separate
unverified data file. Use a trusted empty module as the initial `--live-plugin`,
not the unverified candidate. Select the prior outcome as unverified memory and
check the exported artifact hash. In the new invocation, validate the current
bytes and obtain a new process-local accepted ID before activation. A saved
accepted ID or a previous model's claim is not approval in another process.
Approval and activation do not rewrite the initial module file or promote a
candidate into the next invocation's startup configuration.

The [fresh-invocation control](../eval/evidence/inspection-unverified-resume-development-1.json)
checks actual old-ID refusal, independent validation, exact-source activation,
selected memory/pending-work preservation and rejection without startup execution.
It includes a retained real-model artifact, but provider decisions in the resumed
workers are synthetic; it does not prove real-model resumed task quality.

A later [real-model resume](../eval/evidence/inspection-feature-resume-live-interpretation-1.json)
passes this separate case: fresh validation, activation and observed tool use in
six requests/17,341 tokens, with the selected prior outcome and pending work
preserved. The original failed creation trial remains failed and its source is
not automatically promoted into startup configuration. This is one observation,
not a claim of reliable autonomous improvement across tasks.

An operator may enable validation with `--candidate-validator /outside/validator.json`,
where the file contains one fixed executable, for example:

```json
["/hrns-validator/check"]
```

The configuration must resolve outside the workspace. The executable must be
under `/hrns-validator/`, without parent traversal or extra configured arguments.
The execution service must supply that program and all its dependencies from an
immutable image or read-only mount outside the editable project, with no mutable
symlink targets. Rust cannot attest the remote service's filesystem or the quality
of its checks. A model-controlled validator is not independent validation.

Enabling this requires parent write/exec permission and a configured isolated
executor; there is no local-exec fallback. Supervised process children do not
inherit this option. Validator attempts share the existing command budget,
timeouts, output limits and mandatory cleanup confirmation. Source code is passed
as data in the last argv element and can therefore appear in command audit logs.
Do not place credentials in candidates. The fixed validator must parse this value
as data, never as shell syntax or a source pathname.

Minimum exposes `hrns.check_candidate(path)`, `hrns.candidate_status()` and
`hrns.candidate_source(id)` through the public Lua API. Standard adds the
`check_candidate` tool when configured. The path uses normal confined workspace
access: no traversal, symlinks, multi-link or special files. The source is bounded
by the smaller of 16 KiB and the configured file limit, and paths by 4096 bytes;
the encoded validator argv
must fit the existing 32 KiB command envelope.

```mermaid
flowchart LR
  A[Minimum edits candidate] --> B[Rust reads exact bytes]
  B --> C[Fixed external validator]
  C --> D{All checks pass?}
  D -->|Yes| E[Retain those exact bytes in RAM]
  D -->|No or unknown| F[Preserve earlier validated sources]
```

The validator receives exactly one JSON argument after its program name:

```json
{"version":1,"id":"opaque-process-local-id","source":"exact Lua text"}
```

Its successful stdout must contain exactly one JSON value with these fields:

```json
{"version":1,"id":"opaque-process-local-id","source":"exact Lua text","accepted":true,"checks":[{"name":"behavior","passed":true}]}
```

The ID and complete source must match. Checks contain 1–32 uniquely named ASCII
identifiers of at most 64 bytes and boolean results. Approval requires exit zero,
no timeout, no truncation, confirmed cleanup, `accepted: true` and every check
passing. Malformed or mismatched reports are rejected. An unavailable executor or
unconfirmed cleanup returns an error and leaves the task's exec effect unknown;
no automatic retry follows. Returned invalid/rejected reports retain their known
exec outcome and do not replace any prior approval.

There are at most eight validation attempts per process, regardless of Lua
configuration mutations. At most eight exact approved sources (128 KiB total
source bytes) and their bounded check metadata are retained. Rejections consume
attempts after the source is admitted. Handles are local to this process and
expire when it exits; they are references, not portable authorization tokens.
Changing the source file after checking it does not change the retained bytes.
`candidate_source(id)` rejects unvalidated IDs. Return metadata explicitly says
`activation: "not_activated"`; no approval executes the candidate in the parent.

The executable example [candidate-validator.js](../examples/candidate-validator.js)
checks a demonstration `normalize_write` extension, using real Minimum workers
with private temporary fixture roots, empty environments, disabled commands and
delegation, bounded Lua resources/output and a five-second worker deadline. It
checks actual ASCII/Unicode file contents, task results and the read-only boundary.
Install it as `/hrns-validator/check` alongside `/hrns-validator/hrns` in an
immutable Node image with `/usr/local/bin/node`; private `/tmp` should be bounded
tmpfs. Node is an optional external validation tool, not a worker dependency.
These small public probes are not a general coding-quality grader or a guarantee
against adversarial extensions. The operator must freeze checks appropriate to
the extension's real behavior and preserve failures.

For Standard's workflow module, install
[workflow-validator.js](../examples/workflow-validator.js) as the fixed executable
instead. Its nine real-worker probes check preservation of pending plans for
partial/blocked/failed/cancelled returns, refusal of completed returns with
pending/in-progress work, completed returns with evidenced done/blocked items,
and rejection of done items without evidence. A separate observer records the
actual plan and plan-tool error, so an empty extension or a blanket refusal cannot
pass solely by producing the expected terminal status. Workers have private roots,
no exec/delegation, three requests, 4 MiB Lua memory, a cumulative one-million
instruction allowance and five-second deadlines. The observer's diagnostic write
is confined to its private root; these checks are not a read-only workload.

Use `--kind workflow` with the offline probe to check the correct module against
six defective candidates, including the original incomplete-outcome regression,
empty implementation, removed completion/evidence gates, initialization failure
and output flooding. The successful seven-container control batch used the exact
Minimum release worker measured on Pi. It establishes validator behavior for
these public cases, not a held-out score or autonomous model improvement. The
validator is optional external Node tooling; hrns gains no worker dependency.
Freeze a separate held-out task before live dogfooding and keep its grading
outside the editor's workspace. Ordinary plugin checks do not replace the managed
controller's separate initialization, migration and runtime rollback controls.

The optional offline probe `eval/probe_candidate_validator_example.py` takes an
ARM64 worker, pinned Node image and new report path; it checks a correct extension,
faulty behavior, initialization failure and output flooding in bounded containers.

Native offline controls include a real Minimum agent loop writing an extension,
independent real-worker behavior checks, rejection of a faulty revision, retained
approved bytes after another edit, forged/incomplete reports and quota/authority
guards. This establishes mechanics, not live autonomous improvement quality,
OpenCode parity, or Pi resource use for this version. Live activation has separate
controls described in the managed-module contract.
