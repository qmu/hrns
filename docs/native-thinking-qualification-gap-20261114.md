# Native thinking configuration: pre-inference gap audit

2026-11-14. Source inspected at `1089bbbf`; no provider inference or credential access. Previous turn was progress: committed actual SIGKILL/resume evidence. This audit changes the next action: a paid signature qualification is premature until thinking configuration is explicit.

## Observed implementation

`src/control/anthropic.rs::request_effort` accepts only `{effort}`. `request` copies that choice into `output_config.effort` and deliberately emits no `thinking` configuration. `parent_effort_maps_exactly_without_changing_model_or_output_cap` asserts this absence. `src/control/inference.rs::Ledger::validate` rejects unknown top-level request fields in the strict profile. Thus adding `thinking` only in client model_options would not establish a supported end-to-end parent-authorized setting.

Native history preservation and synthetic signatures remain useful mechanism evidence. They do not establish that real thinking is enabled, or that effort matches another harness's thinking configuration. Historical runs remain unchanged.

## Primary documentation checked

- [Thinking](https://platform.claude.com/docs/en/build-with-claude/thinking): the documented Opus4.6/4.7/4.8 and Sonnet4.6 modes require explicit adaptive thinking; newer families have different defaults.
- [Effort](https://platform.claude.com/docs/en/build-with-claude/effort): effort and thinking are distinct controls, and supported combinations depend on the model.
- [Extended thinking](https://platform.claude.com/docs/en/build-with-claude/extended-thinking): older models do not support adaptive mode. Adaptive mode can skip thinking on easy requests.

These are documentation observations, not actual account/model acceptance. Do not enable adaptive mode for every `claude-*` alias, infer model capability from a prefix, or force a manual thinking budget across unrelated models.

## Bounded implementation and acceptance sequence

1. Add an explicit parent-owned native-thinking policy, frozen with model, effort and output allowance. Default remains unspecified; first scope is exact adaptive/disabled modes. Manual thinking budgets, display steering and beta headers are separate capabilities, not silently inferred. A child request must not widen or change the parent mode. Reject unsupported combinations before credentials/reservation; never downgrade on error.
2. Trace the policy through Unix serve and HTTP gateway, durable policy/restart comparison, actual API serialization and any command fallback. An explicitly requested native mode must never disappear into a CLI route that cannot enforce it. Keep ordinary OpenAI requests unchanged. Treat mode as part of history compatibility: switching after native blocks requires an explicit parent memory transition rather than silently replaying under another mode.
3. Exercise actual Rust HTTP serialization, bad-mode refusal before auth/reservation, restart drift, foreign-provider rejection, fallback refusal and unchanged default behavior. Run all three Cargo configurations sequentially, then normal Full build. Extend the actual Full synthetic tool/resume driver with an explicit parent mode; retained old runs are not regraded.
4. Only then commit/push a separate live plan with an exact available model ID, documentation-supported mode/effort, bounded calls/output and conservative cost. First gate is provider request acceptance; signed-history qualification additionally requires an actual thinking/signature block followed by a tool-result continuation accepted by the same model. A response without thinking is unexercised for that gate, even when its answer is correct. No retry-until-signature; keep that outcome. Unknown usage halts the registered campaign with its reservation retained.

This closes a planning ambiguity, not a product feature or ranking gap. Real-model task comparisons still need equal task acceptance and comparable reasoning settings; provider handshake success alone cannot improve execution/efficiency ratings. Useful multiweek persistence and all nine goal axes remain open.

## Implementation follow-up

The parent option is now implemented in `server::options` / `grant_thinking`, with
strict single-model policy validation, private post-admission injection, direct-key
requirement, unchanged effort/output, native HTTP serialization and mode-bound
history. Default mode keeps existing digests. Provider model/effort capability is
not inferred locally: an explicit parent selection is sent unchanged and an
unsupported combination remains a provider failure. Local refusal covers malformed
mode, foreign model/client profile and caller override; it does not prove vendor
capability. This distinction replaces the overly broad pre-auth combination gate
in the prospective sequence above. Live qualification remains a separate gate.
