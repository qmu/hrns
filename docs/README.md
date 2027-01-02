# Documentation map

Start with [product-requirements.md](product-requirements.md): user statements outrank everything here.

User documentation is the bilingual plggpress site in [`../site/`](../site). This directory is the design and
evidence record behind it. When a change alters behaviour a user sees, update the matching page there too.

## Where code belongs

| Question | Answer |
| --- | --- |
| Is it a security boundary, resource limit, or parsing that must be trusted? | Rust |
| Is it a prompt, heuristic, retry or continuation decision, or command catalogue? | Lua |
| Does it need a UI or a parent capability? | Full |
| Does it make a headless agent work better? | Standard: select a named plugin or profile policy row |
| Could a leaf worker do without it? | Then it is not in Minimum |

The tiers are described in [tier-design.md](tier-design.md).

## Checks before pushing

Run these one after another, because they can share a target directory. CI runs the same three.

```sh
cargo test --no-default-features   # Minimum
cargo test                         # Standard
cargo test --all-features          # Full
```

The `eval/sustained_goal` Python regression includes actual CLI checks against `target/debug/hrns` built with
Full. Finish the three configurations and `cargo build --all-features` before running it; do not run it during
feature builds that can replace that executable.

Linux tests need more than macOS ones; `.github/workflows/tiers.yml` is the reference. Run as a non-root user, allow
unprivileged user namespaces, build `hrns` first and set `HRNS_TEST_NATIVE_EXECUTABLE=target/debug/hrns`, set
`CARGO_PROFILE_TEST_DEBUG=0` (enrollment fixtures refuse executables over 64 MiB), and have `~/.rustup/update-hashes`.
On Linux, native exec in an ephemeral child also needs an existing private `.hrns` directory. CI runs no model.

`tests/minimum.rs` proves Minimum only under `--no-default-features`. Tests for Full behaviour need
`#[cfg(feature = "full")]`. Unit tests of a large module live in `src/<module>/tests.rs`.

## Current reference

- Engineering rules: [engineering-rules.md](engineering-rules.md) (product invariants and working rules).
- Retired 2026-11-22, kept as records: the [2026-11-17 re-plan](replan-20261117.md) (Japanese), its
  [research](replan-20261117-research/README.md), [deviations log](replan-20261117-deviations.md) and
  [ledger](replan-ledger.md). The ledger still records real-model runs.

The [repository comparison summary](../README.md#how-it-compares) states current nine-axis
limits and priorities. [Benchmark development history](../BENCHMARK_HISTORY.md) preserves
older narrative and measurements at their recorded scopes. Keep detailed new run records
in their evidence directories; update the summary instead of appending a second history to README.

- Tiers and Lua: [tier-design](tier-design.md), [lua](lua.md), [lua-recipes](lua-recipes.md) ([日本語](lua-recipes.ja.md)), [live-modules](live-modules.md), [plugin-manager](plugin-manager-design.md)
- TUI: [tui-operations](tui-operations.md), [2026-11-29 の新機能（日本語）](new-basics-20261129.ja.md), [tui-design](tui-design-20261104.md)
- Web UI: [how to run and use it](../ui/README.md) (trails, queue, `--web-origin` for a proxy you run), [column trail design](design-web-columns.md)
- Parent and native services: [child-protocol](child-protocol.md), [native-daemon](native-daemon.md), [native-fan](native-fan.md), [fan-and-subagents](fan-and-subagents.md), [external-agents](external-agents.md), [flagship-parity-design](flagship-parity-design.md), [native-pipeline](native-pipeline.md), [native-secrets](native-secrets.md), [native-ssh](native-ssh.md), [native-mcp](native-mcp.md) (also using other MCP servers), [web-fetch](web-fetch.md), [native-browser](native-browser.md), [native-servo-browser](native-servo-browser.md), [desktop-use](desktop-use.md) ([現在地と再開のしかた](desktop-use-resume.ja.md)), [native-executor-service](native-executor-service.md), [native-http-gateway](native-http-gateway.md)
- Observability: per-call tokens and output TPS are measured in `src/provider/telemetry.rs`, appended to `.hrns/metrics.jsonl` by `Storage::append_metric`, and exported over OTLP/HTTP JSON by `src/otel.rs` (Standard/Full; user page `site/ops/observability.md`)
- Comparison record and refactoring: [nine-axis evaluation review](evaluation-review-20261111.md), [comparison suite](comparison-suite.md), [subagent-benchmark](subagent-benchmark.md) (frozen same-model benchmark against Claude Code and its baseline), [good-problems-plan](good-problems-plan-20261103.md), [refactoring-review](refactoring-review-20261104.md)

- Native goal owner: [source audit and remaining integration](native-goal-owner-gap-20261111.md) (evaluation continuation is not a finished native Full product)

- Community memory: [Pi/community source research and Full architecture](community-memory-design-20261111.md) (source retention, bounded hierarchy and read-only TUI map are opt-in; request-only step decay is opt-in; deletion not shipped)

## Historical

[history/](history/) (handoffs, checkpoints, `*-evaluation`, `next-cycle-plan`, `roadmap`, `validation`, `native-product-migration`), and
everything else in this directory not listed above, records how a decision was reached and may not match current code. Do not treat it as a
specification. `codex-handoff.md` stays here because `AGENTS.md` links to it.

- Common executor comparison: [installed Pi API and existing OpenCode/native MCP source audit](common-executor-comparison-gap-20261112.md) (read-only feasibility; qualification remains open).

- Weekly comparison material: [English A3 reviews and reproducible snapshots](reports/weekly/README.md), [proposed fair evaluation method](reports/weekly/evaluation-method.md).

- Coverage-first restart: [bounded development sequence](coverage-restart-20261112.md), [missing-client qualification and retained failures](../eval/evidence/coverage-restart-summary-20261112/README.md).

- Sustained goal evaluation: [native/shared tracks, useful-work checkpoints and budget progression](sustained-goal-evaluation-protocol.md). Persistence remains in the product goal despite its omission from the weekly radar.

- Claude Code common file route: [actual native MCP read/write and root-boundary qualification](../eval/evidence/claude-common-files-20261113/README.md) (scripted macOS track; Linux commands/model quality remain open).

- Prospective journal comparison family: [specification and qualification](../eval/journal_task_v1/README.md) (in-memory transaction/idempotent replay; native-client and model comparisons still open).

- Full-parent fan accounting: [actual integration gap and required broker-owned scopes](native-fan-accounting-gap-20261115.md) (child/admission gates pass, parent stays unknown until trusted settlement; no global-counter-delta shortcut).

- Full operation throughput: [archived timing decomposition](../eval/evidence/native-operation-timing-audit-20261116/README.md) (fixture and between-response intervals both grow; causal profiling remains open).

- Full fixture profiling: [closed instrumented diagnosis](../eval/evidence/native-operation-profile-run-20261116/README.md) (100 passes; 1000 fails at deadline; record-writing intervals dominate observed fixture stages).

- Recorder overhead control: [synchronous/deferred comparison](../eval/evidence/native-recorder-comparison-run-20261116/README.md) (all four cells pass; deferred export reduces response-path waits but not total observation cost; default unchanged).

- Native write diagnosis: [fixed short stack samples](../eval/evidence/native-child-stack-run-20261116/README.md) and [coalesced diagnostic-line qualification](../eval/evidence/native-diagnostic-line-qualification-20261116/README.md) (1552 Cargo tests, exact pre/post diagnostic bytes; [scale result](../eval/evidence/native-diagnostic-line-scale-run-20261116/README.md) passes but shows no large long-batch throughput gain).

- Scoped fan setup: [durable pre-open intent and single fence attempt](../eval/evidence/native-scope-setup-20261116/README.md) (three reproduced failure controls, 1555 Cargo tests and 15 actual CLI methods; unknown open identity and known nonzero native settlement remain open).

- Exact scoped-opening lookup: [native lost-response/wrong-identity recovery and private-directory collision fix](../eval/evidence/native-scope-opening-lookup-20261116/README.md) (1567 final Cargo tests, 17 final CLI methods; original work is not replayed or graded complete).

- Native ledger-to-Full trial: [closed inconclusive setup and next repair](../eval/evidence/native-scope-pipeline-run-20261116/README.md) (supplied call used host-only fields; no scope/child dispatch, later case unexercised; existing 12 native regressions still pass).

- Native nonzero scope integration: [frozen supplied-provider known/unknown controls](../eval/evidence/native-scope-pipeline-v2-run-20261116/README.md) (both expectations pass; unknown task remains incomplete; no provider HTTP or comparative score claim).

- Nonzero scoped interruption: [single ordered native/Full supplied-provider matrix](../eval/evidence/native-nonzero-cancel-run-20261116/README.md) (settled SIGINT, outstanding SIGINT and owner loss controls pass; all tasks incomplete, original open/unknown authority retained).

- Goal cumulative usage integrity: [reproduced malformed fan totals and shared validation repair](../eval/evidence/native-goal-usage-validation-20261116/README.md) (original failed regression retained; valid settled fan totals remain cumulative across later plain iterations).

- Queued goal with native scoped Full children: [two-quanta supplied-provider integration](../eval/evidence/native-goal-scope-run-20261116/README.md) (same goal/session, shrinking invocation grants,12 settled synthetic requests; real autonomous quality remains open).

- Symbolic parallel-work diagnosis: [debug Full stacks with exact UUID and native workflow acceptance](../eval/evidence/native-symbolic-stack-run-20261116/README.md) (checkpoint growth/stabilization, log sync and task-boundary paths observed; no release speedup claim).

- Checkpoint identity preservation: [source/recovery validation](../eval/evidence/native-checkpoint-inode-20261116/README.md) and [closed ordered release comparison](../eval/evidence/native-checkpoint-release-run-20261116/README.md) (no clear100-job gain; first1000-job candidate fails, matched large comparison remains unexercised).

- Native operation resource observations: [fixed1000-workflow windows8/32/16/100](../eval/evidence/native-concurrency-curve-run-20261116/README.md) (all observations complete, only100-window workload accepted; memory/deadline tradeoff and15k source-linked event appends, no default/ranking change).

- Durable group-journal exploration: [development boundaries](durable-group-journal-plan-20261116.md) and [test-only framing/fence prototype](../eval/evidence/native-batch-journal-framing-20261116/README.md) (runtime transport/recovery/integration unimplemented; no performance or default change).

- Batch-log read preparation: [bounded two-pass test-only inspection](../eval/evidence/native-batch-journal-streaming-20261116/README.md) (six framing/fence/read tests, no whole-log payload retention; ownership/transport/projection recovery remain unimplemented).

- Batch-log ownership preparation: [test-only pinned namespace/file guards](../eval/evidence/native-batch-journal-owner-20261116/README.md) (ten codec/owner tests, controlled pending-enrollment regression and retained initial failure; transport/projection unimplemented).

- Local event durability: [directory-publication prerequisite](../eval/evidence/native-event-publication-20261116/README.md) (1588 Cargo tests and six native JSON/slot goal-event methods; new-log namespace fences, no shared batching or performance claim).

- Batch-log projection preparation: [explicit test-only JSONL reconstruction](../eval/evidence/native-batch-journal-projection-20261116/README.md) (16 codec/owner/projection tests, 1594 total Cargo checks; exact stream separation and conflicting-history preservation, no runtime recovery or performance claim).

- Managed-event fallback boundary: [ordinary startup refusal and retained CLI/PTY evidence](../eval/evidence/native-event-owner-quarantine-20261116/README.md) (1605 Cargo tests, 12 headless-suite methods including actual TUI refusal; creator remains test-only, no active shared backend or automatic recovery).

- Event-sync opportunity screen: [closed unsafe diagnostic](../eval/evidence/native-event-sync-diagnostic-run-20261116/README.md) (100-job omission is faster under reduced durability; both normal1000-job runs fail, matched-completion gate unmet; shared-backend performance expansion frozen, no product sync removal or score change).

- Coding verification scope: [Cargo exclusion/name-collision repair and actual CLI receipts](../eval/evidence/cargo-module-check-scope-20261116/README.md) (original failing regression retained, six final cases and 1609 Cargo tests; once-only module advice, no human gate or task-quality/token score promotion).

- Input-efficiency opportunity: [current Full byte control and next acceptance gate](input-efficiency-next-step-20261116.md) (optional concise descriptions reduce this local initial body20.4% with original parameter schemas intact; initial no-tools final-frame setup retained, no measured token/task gain or default change).

- Shared-journal prototype retirement: [preserved source/history and current runtime-source audit](../eval/evidence/batch-journal-prototype-retirement-20261116/README.md) (unintegrated Full-test-only codec/projection/creator removed; ordinary event fences and unresolved-state refusal retained; no product performance or source-ranking claim).

- Token-efficiency evaluation reset: [日本語の評価方法見直し](token-efficiency-evaluation-v2-20261116.md) (primary same-OpenAI-model hrns/Pi/OpenCode/Codex roster, separate Claude Code-inclusive product track, acceptance-first common accounting; complete controlled comparison still unexecuted, no paid run launched).

See [Plugin bundles](tier-design.md#plugin-bundles) for selection, JSON inheritance, disclosure and worker handoff.
