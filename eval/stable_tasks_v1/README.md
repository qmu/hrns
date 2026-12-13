# Prospective stable-interface quality/cost comparison

Status: task/grader development, NOT an executable inference registration. No
model call is authorized by this file. Existing graph, journal and memory studies
remain closed and unchanged. New execution must use a complete pushed registration.

## Two independent public development families

- csv-record: one strict UTF-8 CSV record, escaped quotes, quoted CR/LF, exact
  terminal handling and byte-based field encodings.139 deterministic cases,
  including all strings of length1–4 over a/comma/quote.
- ttl-cache: monotonic canonical u64 timestamps, checked expiry arithmetic,
  boundary expiration, replacement, retrieval and removal.254 deterministic cases,
  including all three-event combinations of six elementary events.

Both require the same Rust run(&str)->String API, no dependencies, unchanged
README/Cargo.toml/public test and a new focused local regression. The initial
implementation is deliberately incomplete. Cases are public development data,
not a private holdout. The Python CSV oracle uses regex field tokens, while the
Rust reference scans bytes. The Python cache expires all entries eagerly, while
the Rust reference checks only the queried/removed entry lazily. Equivalent
behavior, not copied code, defines acceptance.

The independent parent grader compiles the final source under a pinned read-only
Rust container and runs every case. Cases are split into batches of100 to respect
the existing128-argument executor cap. All batches count; no sampling or missing
batch can pass. Compile failure is not valid mutant detection. Every batch keeps
its original execution receipt and cleanup result. Protected files are compared
byte-for-byte separately from functional acceptance.

## Fixed proposed four-cell design (not yet registered)

Order: csv baseline, csv stable, cache stable, cache baseline. One attempt each;
no replenishment, replacement or retry. Same current qualified Linux Full binary,
native parent, fixed model claude-sonnet-4-6/high/thinking-disabled, input/context,
resource bounds and independent graders. Only the explicit stable recipe changes.
The two orders counterbalance position across families; this is not independent
replication within a family and cannot establish a general rank.

Reuse the qualified common native controller, with8 requests,4096 max output,
65536 assumed input-token bound,557056 aggregate token threshold per cell,
180s provider timeout,600s cell wall and4 foreground commands capped at20s.
Candidate1GiB/1CPU/128PIDs and32MiB bounded workspace. Total32 admissions and
2,228,224 threshold/reservation-equivalent tokens. At the existing frozen uniform
15 USD/million accounting convention this is33.42336 USD equivalent, NOT a billing
or financial hard cap. Input bound remains an assumption; unresolved reservations,
actual known usage and incomplete cells must all be retained.

Acceptance requires all independent cases, exact protected inputs, at least two passing tests in a final-source foreground Cargo
run (the single preserved public test plus an added regression), with the added
regression diff reviewed against the stated behavior, clean native completion with a nonempty brief report, known reconciled usage,
identity/resource consistency and confirmed cleanup. No exact final-text marker.
Report semantic truth is not automatically graded. Compare token/wall costs only
between equally accepted outcomes; lower cost on an incomplete task is not savings.

Stop the whole comparison on unknown usage, failed cleanup, changed identity or
unqualified infrastructure. Preserve unexercised cells and every failed/rejected
result. Neither a single family nor a lower catalog byte count permits default
promotion. Persistence,100/1000-way quality, elasticity, extension, compatibility,
source/runtime lightweightness and the full nine-axis goal remain open.

## Required next work

Add the new task adapter and bounded-batch receipt handling to the common
controller without changing old contracts. Freeze and compare effective frontends
for both arms. Qualify supplied-reference end-to-end runs and failure/accounting
controls. Then pin task/seed/source/runtime hashes, parent/binary identities,
recipe, images, budgets, order, output paths and stop rules in an executable
registration, commit/push it, verify upstream bytes and only then admit inference.

## Controller qualification checkpoint

The [common-controller controls](../evidence/stable-controller-controls-20261115/README.md)
now pass all four supplied-reference workflow paths, including stable-arm lookup
and routed source receipts, final-source Cargo tests and recursive batch-grader
cleanup. Existing controller57 and task contract7 tests pass. This is readiness
evidence, not an executable registration or a model-efficiency observation. Hash
and publish the four-cell registration before any inference; do not infer that a
passing reference fixture authorizes replacement/retries of a real observation.

## Closed first model observations

The [registered four-cell campaign](../evidence/stable-policy-review-20261115/README.md)
is closed: both CSV cells accepted, both TTL cells rejected on the same lone-LF
boundary. All13 calls settle135,298 known tokens. CSV stable uses25.99% fewer total
tokens with18.23% higher whole-cell time; TTL has no accepted cost ratio. No latent
tool is invoked. Keep frozen tasks and outcomes unchanged; future revisions need
fresh qualification and registration. The smaller policy is still opt-in.
