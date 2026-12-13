# Product requirements recovered from the user's messages

Read this before choosing implementation work. User statements take precedence
over assistant-authored architecture notes. Product completion means integrated
user workflows, not a collection of passing component tests.

## 2026-11-18 所有者判断

個人用ツールのため、後方互換性は要件にしない。classic は 2026-11-23 に削除し、core だけの構成にした（git 履歴から復元できる）。現行の改善を他のハーネスと複数課題で比較し、品質を確認してから新しい構成に切り替える（D2）。

D5 は承認。実モデルの総上限は 1,500 万トークン、今回の作業全体の追加支出は累計 1 万円まで。

## Primary evidence

Source: local Claude Code history under
`~/.claude/projects/-Users-tamurayoshiya-projects-hrns/`.
Line references identify original messages, not generated summaries or stop-hook
feedback. Timestamps below are UTC.

| User statement | Source | Requirement |
| --- | --- | --- |
| Default lightweight, optional resource use through Lua plugins for more performance | `22a42262-836d-46c7-b961-d412932a068a.jsonl:12128`, 2026-10-22 17:21 | Keep small defaults; policy and heavier capabilities are optional extensions. |
| Parent selects/customizes/writes Lua for purpose-specific lightweight clones across Pi/x86/Docker; always-on, redundant, periodic coordination | `7ff77942-751b-40c2-800a-dc582cdc29c2.jsonl:4292`, 2026-10-23 18:08 | The interactive product is also the deployment parent. This was initially called Standard, then assigned to the new third tier. |
| 「何もなしをミニマル」「一定水準のコーディングエージェントのUIなしをスタンダード」「UI + 現代的コーディング・エージェントの基本機能」 | same history `:4307`, 2026-10-23 18:10 | Three tiers. The no-UI requirement applies to Standard, not Full. |
| Compete on realistic complex problems; dynamic resource APIs, decision models and creative Lua loops; EN/JA recipe book also explains Full features | same history `:7582`, 2026-10-24 14:46 (`/goal` user command) | Product implementation and registered comparative evaluations must progress together. |
| Workflow control models should always be visualizable and editable in Web UI, including browser use by AI | same history `:8883`, clarified `:8926` | Web workflow GUI remains required. Not a demand to visually program all Lua. |
| Full generates/tests/improves specialized harnesses and memory plans for certificate login → PDFs → JSON → CSV → DuckDB/S3, plus Drive, with selective strong models and runtime repair | same history `:9800`, 2026-10-24 16:47 | This integrated robust, observable, cost-conscious workflow is the user's v1 acceptance example. |

## 2026-11-17 user statement

> この HRNS に求めるものというのは、Codex のような実行力です。Claude Code は現在安全寄りに倒しすぎていて、ユーザー自身に
> 操作を肩代わりさせることをたくさん要求してきますが、Codex はほぼユーザーの要求に対してきちんと応えてくれて、本当に確認が
> 必要なときだけ確認してくるという挙動をします。HRNS は基本的にミニマルな設計となっているので、確認をするのも Lua で
> プラグインを書いてそういった挙動ができるようになる仕組みであるはずです。
> なので、その実行力を持ちつつ、モデルが選べて、エフォートも選べて、なおかつトークン効率が良いというところで他のハーネスに
> 対して軽量であるという点を踏まえて秀でている、そういった製品にしたいと思っています。

Requirements: execution power like Codex (carry the request out; ask only when truly necessary); confirmation is
an opt-in Lua plugin, not a harness layer; the user can choose the model and the reasoning effort; token efficiency
and lightness are how hrns excels over other harnesses. The user asked for a fundamental re-plan.

Sequencing: step 1 of "Implementation and acceptance order" (a small default core with real execution
authority, checked on a real account) came first. The owner retired the plan
([replan-20261117.md](replan-20261117.md)) as a task list on 2026-11-22; its freeze on steps 2 to 4 ended with
it. Lasting rules are in [engineering-rules.md](engineering-rules.md).

## Current-thread requirements

- Remove Python from **product runtime**, including the parent. Evaluation, tests
  and build helpers may use Python. Calling only the Rust worker lightweight does
  not satisfy the requirement.
- Bundle Lua into the product; ideally require no separately installed runtime.
- hrns is also corpd's execution harness. Default to full access / auto approve:
  perform work autonomously and return results, failures and limits. `-p` must not
  create a human confirmation wait. Human interaction policy belongs in corpd or
  explicitly selected Lua plugins, not a mandatory harness-level approval layer.
  When execution cannot continue, return the outcome and reason to corpd; do not
  convert the failure into an implicit request for a human to approve continuation.
  Explicit parent capability/resource restrictions still define the invocation.
- Full is a human-facing coding agent with a **TUI on ordinary startup**, not an
  instruction to run `-p` or start a broker in another terminal. Conversation,
  editing/execution, interruption and resume must form one usable flow. Approval
  interaction is included only when an optional policy is explicitly installed.
- The earlier Claude messages explicitly requested UI but did not prescribe TUI
  in the messages cited above. TUI is explicit in this thread; it complements the
  earlier Web workflow requirement rather than removing it.
- Read user intent before implementing; do not present a running broker, CLI
  workaround, isolated primitive or offline fixture as a usable Full product.

## Human interaction is part of agent execution

Current-thread user direction: humans have limited attention, slow responses and
fatigue. The AI must strategically choose what to notify, when, how to explain it
and how to make the necessary action easy. Sending a notification is not success;
success requires the needed human action and the AI's ability to continue from it.
This is a contract for corpd or explicitly selected interaction plugins when they
choose to involve a human, not a required stage of hrns execution. Headless hrns
returns outcomes to its caller without introducing its own human-response wait.

- Keep an explicit lifecycle: needed action, presented, awaiting response,
  responded, applied, verified; track refusal, expiry and delivery failure.
- Show why attention is needed now, the concrete decision/action, relevant evidence,
  recommended choice and consequence. Make the action available at that location.
- Batch compatible decisions, prioritize genuine blockers, avoid repeating routine
  progress notifications and continue independent work while waiting.
- When an operator explicitly selects an approval policy, no response is not
  approval; reminders/escalation must not manufacture consent or hide consequences.
  Such a policy is optional: it is not hrns's default execution mode.
- Put interaction strategy in Lua and bounded delivery/input mechanisms in the UI
  and Rust host. Test whether the action actually unblocks the workflow, not merely
  whether a notification event was emitted.

## Incorrect assumptions to remove

The prior `tier-design.md` restrictions “No TUI in Rust” and a separate Web UI first
were assistant design choices, not the user's three-tier definition. They cannot
override the human-facing Full requirement. Python orchestration is an unfinished
prototype, not the architecture's destination. Existing measurements remain valid
only for the artifacts/configurations they actually tested.

## Implementation and acceptance order

1. Deliver ordinary Full startup into a functioning native TUI with integrated
   authentication/routing, persistent conversation, tools, optional policy interaction, cancellation
   and resume. Verify the actual terminal interaction end to end; no manual broker
   setup in the acceptance path. Retain headless modes for automation and lower tiers.
2. Connect the parent to generation, validation, measured revision, deployment,
   model/memory selection, bounded artifacts and observable results. Existing
   Rust/Lua primitives are candidate building blocks, not completion evidence.
3. Complete always-on/redundant coordination and the Web workflow GUI, with no
   Python runtime. Preserve credential isolation and lightweight children.
4. Exercise the original six-step v1 scenario and faults through this integrated
   product; preserve failed observations and compare with registered baselines.
   Measure the whole running product topology, including the parent and interface.

Keep the full scope above open until demonstrated. Do not trade away requirements
merely to obtain an easier passing test or a smaller deliverable.
