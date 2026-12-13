# Native comparison gateway

Current callers use Rust: `hrns control gateway` or standalone `hrns-control gateway`.
See [native HTTP gateway](../docs/native-http-gateway.md) for current profiles,
private capability/budget layout and explicit evaluation-only recovery hooks.
Python gateway CLI and its unused smoke helper were removed after caller migration;
no service implementation was relocated. Legacy transport/processor libraries
remain migration debt referenced by evaluation code.

## Historical Python transport

The following describes the retired CLI at revision `e1d1c52`, not current Full
setup instructions. Historical experiments require that original revision.

`http_gateway.py` implements a private loopback HTTP transport with Python's
standard library. The only application route is `POST /v1/responses`. A caller
supplies a short-lived bearer capability and an operator-owned request processor.
Neither HTTP headers nor client credentials are passed to that processor.

The transport checks the exact host, path, authorization and content type, rejects
ambiguous length/encoding headers and duplicate JSON keys/nonfinite numbers, and
limits input to 1 MiB plus 16 KiB framing overhead with a five-second total input
deadline. Connections close after one request. Logs and reflected client text are
disabled. A streaming processor can yield SSE bytes incrementally, up to 8 MiB;
a broken stream stays broken and never receives a synthetic completed event.
This is not a public server, TLS terminator or general forward proxy.

`gateway_processor.py` now connects this transport to the same `Broker` used by
the Unix worker path. It forwards parsed SSE events incrementally, commits usage
before delivering completion, and retains the conservative reservation after an
interrupted stream. It closes the upstream even if the client fails before the
first response byte. A broker permits one in-flight stream; overlapping requests
are rejected before spending again. Duplicate JSON keys, nonfinite values and
inconsistent completed envelopes are rejected. A valid completed envelope may
have `error: null`, but may not contain an actual error or lack its output array.

Historical command (requires the original revision):

```sh
uv run --project control --locked python control/gateway.py \
  --run-dir /private/run --model MODEL_ID --effort low \
  --max-requests 8 --max-tokens 8000
```

The default profile is `hrns-strict-v1`. `--request-profile opencode-mcp-v2`
explicitly admits OpenCode's observed fields, low verbosity and only the named
common MCP function tools. Fields, instructions, cache keys, tool schemas and
history are passed through without normalization or dropping values. Embedded
declarations, hosted tools and unknown fields are rejected. A native-profile
budget includes its profile identity; restarting under a different profile fails.
The CLI selects a loopback port and writes a mode-0600 `http-access.json` containing
the URL and short-lived capability. Inject that capability only into the intended
client. Never print it or mount it into a tool executor. Normal exit/SIGTERM removes
it; SIGKILL can leave a stale file, whose port/token are not a readiness guarantee.
Upstream OAuth tokens stay in the controller. The run directory lock prevents two
gateway processes from sharing mutable budget state concurrently.

Policy failures use HTTP 400, unavailable credentials preserve an authentication
status, concurrent inference uses 409, and exhausted local budgets use 402.
Pre-stream provider errors preserve their HTTP status with controlled error text.
Once streaming starts, failures emit a controlled error event and never synthesize
completion. Per-request private receipts record the fixed endpoint, model, effort,
profile, field/type counts and semantic payload digest, excluding prompt content
and provider credentials. The token limit is a pre-request threshold; a final
in-flight request can exceed it, and unknown usage remains conservatively charged.

Real checks succeeded for the strict HTTP route (one request, 26 tokens; a second
request rejected by the external budget) and native OpenCode's MCP read/answer
loop (two requests, 1,710 tokens). The latter used a fresh client environment and
only a gateway capability, with OAuth inference through the controller's fixed
public Responses route. See `eval/evidence/http-gateway-connectivity.json` and
`eval/evidence/opencode-gateway-mcp-connectivity.json`. These checks do not prove
coding parity, shared generation settings, OS isolation, egress containment or
full three-way comparability. Codex remains unsupported by the gateway profiles.

`eval/gateway_probe.py` starts this endpoint with a capture-only processor that
always rejects the request without contacting a provider. It runs a native client
with fresh HOME/CODEX_HOME/XDG directories, a synthetic gateway credential, and
no injected provider token. `--tool-binary /absolute/hrns` additionally registers
the common read-only MCP bridge. OpenCode then uses its authenticated private
server and bounded connection-settlement wait. Native processes still run on the
operator host: environment separation does not prove OS isolation or absence of
all possible external network requests.

Both native clients reached this endpoint. Captures with MCP registered showed:

| Client | Relevant observed request shape |
| --- | --- |
| OpenCode 2.1.1 | `instructions`, flat function tools, low verbosity, low effort |
| Codex CLI 0.163.0 | `additional_tools` inside input, custom/function namespaces, reasoning context, client metadata |

In this installation, Codex still declared orchestration/collaboration tools in
input despite the requested CLI feature restrictions. Turning off code_mode_host
in a separate capture did not remove them. Their runtime authority has not been
established. Do not treat the CLI flags, an empty top-level tools array, or the
earlier marker tests as proof of a shared tool allowlist. The Unix broker now
rejects embedded declarations and unsupported input item types as well as hosted
top-level tools, so this alternate path cannot bypass its current policy.

The standalone Codex binary was byte-identical (SHA-256) to the separately
installed official npm 0.163.0 platform binary. Its bundled gpt-6-luna entry uses
Responses Lite, code_mode_only and multi-agent v2 metadata. An explicitly labeled
compatibility catalog derived from that same entry moves declarations to the
top-level standard Responses tool list, but still declares built-in tools beyond
the common MCP set. Gateway profiles therefore still reject that request. The
compatibility capture performs no inference and must not be relabeled unchanged
native Codex. It preserves the model slug, instructions and context limits, records
all metadata changes and both catalog hashes, and fails if the requested model
is missing/duplicated or the expected catalog fields are absent. The edits follow
the shape of the official [Bedrock compatibility example](https://learn.chatgpt.com/docs/enterprise/bedrock-through-litellm);
that example does not establish public OAuth-route support or quality equivalence.
See `eval/codex_catalog.py`, the opt-in `--codex-catalog-compat` capture option,
and `eval/evidence/codex-catalog-compat-capture.json`.

Before live three-way trials, resolve Codex's request profile, align generation
settings and external permissions, audit tool-call/result/reasoning continuation,
and isolate native clients and candidate workers from evaluator/credentials.
Both runners can now pin low text verbosity: hrns uses `model_options.verbosity`,
and the broker/gateway uses `--text-verbosity low`. The broker rejects missing or
changed text verbosity before reserving budget, and persists this policy across
restarts. This alignment alone does not establish a frozen common profile. Do not
silently drop native behavior to make an incompatible request pass. Gateway
changes and their impact belong in the frozen comparison profile. Captures and
connectivity checks are integration diagnostics, not quality data.

References: [Codex gateway requirements](https://learn.chatgpt.com/docs/enterprise/gateway-compatibility),
[OpenCode providers](https://opencode.ai/v2/docs/providers/), and
[OAuth inference route](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference).


### Development recovery barrier

The optional `--evaluation-recovery-barrier` flag requires
`--request-profile opencode-mcp-v2` and a fresh private run directory.
`--evaluation-barrier-timeout` bounds waiting to 1..900 seconds (default 120).
Normal gateway startup does not install this mechanism. This is external
evaluation infrastructure, not a worker feature or an agent-visible tool.

After request-policy validation, the first paired write/edit call and string
result parks before broker invocation. `recovery-barrier.json` records the call
ID, an argument hash and status `waiting`. The trusted evaluator must verify the
completed tool in native state and the workspace mutation before applying a
fault. It atomically publishes `recovery-release.json` containing
`{"action":"discard"}` after killing the client/server. The parked request
returns a nonretryable 409 without inference or budget reservation. It is never
forwarded later. A new request from the restarted client uses the same ordinary
broker budget. The receipt becomes `discarded`; expiry becomes `expired` and
blocks later requests. Malformed release instructions fail closed. Existing
barrier/release state prevents starting another barrier in that run directory.

The detector alone is not evidence of successful mutation. Do not expose the
private run directory or the release file to evaluated code. Native fixtures and `eval/run_opencode.py` recovery orchestration now exercise
this protocol; model recovery quality remains a separate measurement.

Policy rejections now leave `last-policy-rejection.json` in the private run
store. It contains only a fixed diagnostic code, never the request, arbitrary
exception text or rejected values. Unknown failures become `request_policy`.
`native_tool_choice_none` remains available for reproducing the historical v1
rejection in offline fixtures; current v2 accepts this message-only choice. The
recovery barrier uses the same validator so it retains these diagnostics too.
The OpenCode development report copies this content-free diagnostic when present.


### OpenCode v2 closing requests and step budgets

`opencode-mcp-v2` admits `tool_choice: auto` and `none`, preserving their values.
The other model/history/tool restrictions remain intact. V1 accepted only auto
and rejected the pinned client's final none request at its step limit. Existing
v1 run budgets cannot restart under v2; use a fresh run directory. Historical
reports are not migrated or reinterpreted as v2 observations.

A message-only request still consumes the ordinary model request/token budget.
The development runner includes that final request in native agent steps rather
than granting one extra step. A recovery lifetime uses the durable remaining
request count, and exhausted request/token thresholds prevent starting resume.
The broker remains authoritative, including retries and conservative estimates.

For none requests, provider function/custom-call argument events and non-message/
reasoning output items are stopped before reaching the client. Violations produce
a fixed nonretryable stream error. Completed usage is accounted before rejecting
a forbidden completed output; interrupted streams retain their reservation.

OpenAI documents none as disabling function calls in the
[function-calling guide](https://developers.openai.com/api/docs/guides/function-calling).
OAuth preview support still has its separate
[route limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations).
Synthetic native-client tests validate this adapter contract, not model quality
or every OAuth account's capabilities.
