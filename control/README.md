# Native controller and remaining legacy code

Current Full uses Rust's native controller and embedded Lua; it does not start a
Python controller service. Authenticate and inspect local state with:

```sh
cargo build --release --locked --features full --bin hrns
target/release/hrns control status
target/release/hrns control login
```

Ordinary Full TUI, Web, headless and daemon startup automatically route inference
through that controller when no explicit provider route is configured. Credentials
stay in the parent. See [current product requirements](../docs/product-requirements.md)
and [migration inventory](../docs/history/native-product-migration.md).

A [native strict HTTP gateway](../docs/native-http-gateway.md) now exists as an
explicit integration endpoint, with buffered completed events and explicitly
selected OpenCode/Codex request validation profiles. Actual OpenCode file work and
one narrow Codex tool roundtrip have been observed; coding-quality parity remains
unfinished. A [native tool-only stdio MCP server](../docs/native-mcp.md)
also completes an OpenCode 2.1.1 task through the real native model gateway. The
old Python MCP implementation and its callers have been migrated/removed; remaining
Python HTTP/gateway/executor code lives under `eval/legacy_control/` for
historical evaluation conditions.

Python auth/login and Unix broker server entry points, plus the unused inference
and worker smoke scripts, are also retired. Use native `hrns control` or standalone
`hrns-control`. The auth/broker/smoke examples below describe revision `1f02826`; those
commands are no longer current entry points. Remaining auth/Broker libraries
live under `eval/legacy_control/` for old evaluation conditions, not product runtime.

The replaced Python gateway CLI and unused gateway smoke helper are now deleted;
current gateway callers start native Rust. Legacy HTTP/processor/auth/executor
libraries now live under `eval/legacy_control/` for old evaluation dependencies
and remain an unfinished removal.

The old Python isolated/bounded-workspace launchers have been removed; see
[replacement and remaining quota gap](ISOLATED_WORKER.md). Other Python implementations
under `eval/legacy_control/` still serve legacy gateway/executor/evaluation
callers and remain an unfinished removal. The following older controller notes describe that historical migration;
they are not instructions to install Python for the current Full product.

# Historical controller migration notes

This optional controller runs outside the small Rust/Lua worker and outside
untrusted command-execution environments. Python and its dependencies are not
added to the worker Docker image. Its memory and distribution footprint must be
measured separately as infrastructure overhead.

The optional native foundation is built with:

```sh
cargo build --release --locked --no-default-features --features native-control --bin hrns-control
target/release/hrns-control status
```

It implements local `status` and explicit operator `resume-usage`, sharing the
Python controller's private file format and flock. Status prints only five flags,
does not refresh tokens, and does not establish current server-side eligibility.
The native store pins its directory, rejects unsafe files, bounds records to
1 MiB, and fsyncs atomic replacements. With this minimal feature, OAuth operations
and inference remain unavailable; this binary is not yet a replacement for the complete
controller. No new package dependency is required for this foundation. The
workspace Cargo package still builds its shared dependencies, including Lua;
the native state CLI does not invoke a Lua runtime.
The future token port must retain OpenAI's [identity signature and claim
checks](https://developers.openai.com/siwc/token-sharing-open-source/sign-in)
and [serialized refresh-token rotation](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions).
The optional native refresh feature below implements those refresh checks.

`eval/python_runtime_probe.py` records an inventory lower bound without reading
credentials or making network requests. On the macOS ARM64 development host,
loaded Python native files totalled 21,948,576 bytes, excluding Python sources,
additional dependent libraries and the worker. The native local-state CLI was
415,360 bytes on that host; its smaller feature scope prevents treating those
figures as an equivalent full-controller comparison. Linux ARM64 and complete
deployment measurements remain outstanding.

Build session refresh with `--no-default-features --features native-oauth --bin
hrns-control`, then run `hrns-control refresh [--auth-dir PATH]`. It rotates only
near expiry, using the existing protected account and the same Python-compatible
flock. A successful update commits the access token, replacement refresh token,
granted scopes and expiry together. A new ID token, when returned, is verified
against fixed-issuer HTTPS discovery/JWKS, RS256, client audience and saved subject.
The JWT verifier also supports a nonce check for future sign-in integration;
refresh does not invent a new authorization nonce. Confirmed terminal refresh
codes clear the token set while preserving registration/identity; transport,
server and unrelated policy errors preserve it and are not automatically retried.
Requests disable environment proxies and redirects. HTTP/state JSON rejects
duplicate keys and is bounded to 1 MiB; identity tokens are bounded to 16 KiB.

This feature adds optional jsonwebtoken, serde and AWS-LC dependencies while
reusing ureq. Default worker profiles retain their four/three direct dependencies.
AWS-LC is built for the target and can require additional build tools; the tested
macOS environment had CMake available. The macOS ARM64 release refresh binary was
2,883,280 bytes. Live refresh succeeded against the existing session, and Python
could read the updated state. No inference was requested by that check. Initial
Live native OAuth login and Linux ARM64/resource validation remain pending.

The same `native-oauth` build now includes a bounded Unix inference broker:

```sh
target/release/hrns-control serve --run-dir /private/run-directory --model gpt-6-luna --effort low --verbosity low --max-requests 3 --max-tokens 6000
```

Use a separate private auth directory (the existing default is supported), and
set the worker's `broker_socket` to the absolute `inference.sock` path inside the
run directory. The worker requires no credentials or Python inference proxy.
Native login is also implemented as described below. Policy and reservations persist across restarts;
an interrupted or authentication-failed request retains its conservative reservation.
Only a completed response authorizes tools. Normal SIGINT/SIGTERM removes the
owned socket. SIGKILL can leave a socket; restart with the explicit
`--recover-stale-socket` option to recover it. Recovery holds the run lock, requires
an owner-private socket, accepts only a nonblocking ECONNREFUSED probe, and
rechecks device/inode before deletion. Live or ambiguous endpoints, regular files
and symlinks are preserved. The existing usage budget is retained. Automatic
stale-socket deletion is disabled. Input/output frames are limited to
1 MiB, and clients have five-second framing deadlines. Provider calls have the
configured bounded timeout; shutdown during a call can wait for that timeout.

The development live probe in `eval/evidence/native-broker-development.json`
completed an actual read and exact public-marker response using two requests and
1,283 provider-reported tokens, with socket cleanup. This verifies the native
inference path, not coding quality, general leak prevention, or Pi resource limits.
`eval/test_native_broker.py` checks malformed-frame rejection, no spending for
invalid policy, durable authentication-failure reservations, restart policy,
SIGKILL recovery, live/unsafe endpoint preservation and cancellation during a partial frame.
Enable it with `HRNS_NATIVE_OAUTH_BINARY` pointing to the built binary.

```sh
uv sync --project control --locked
uv run --project control --locked python control/auth.py login
uv run --project control --locked python control/auth.py status
uv run --project control --locked python control/auth.py models
```

Login prints a first-registration authorization URL. Open it in the browser on
the same computer within ten minutes. Do not paste tokens or callback URLs into
chat. The callback listener binds only to loopback. JWT signatures, issuer,
audience, nonce, expiration and account identity are verified before credentials
are committed. Reauthorization opens the browser without printing its token hint.

Refresh failures are interpreted by exact machine-readable code. A terminal
unusable-token response removes access, refresh and ID tokens, retaining only
the issued client ID and subject for reauthorization. `status` then reports
`reauthentication_required: true`; another inference attempt does not retry the
invalid grant. Temporary infrastructure failures, unknown codes and
`invalid_client` preserve credentials. HTTP error bodies are bounded and never
echoed to the worker or terminal. This follows the official
[errors and recovery guidance](https://developers.openai.com/siwc/token-sharing-open-source/errors-and-recovery).

Credentials live by default in `~/.local/share/hrns-control/auth`, mode 0700,
with mode 0600 credential files. The model and Lua do not receive these values.
This does not isolate secrets from arbitrary processes running as the same user:
place untrusted code in a separate execution boundary.

An optional Docker executor and Unix service are implemented with live boundary
and Rust integration tests; see [native executor service](../docs/native-executor-service.md)
for the Rust Full service and [EXECUTOR.md](EXECUTOR.md) for the legacy Python
service. Select either explicitly using `executor_socket` and `--allow-exec`;
there is no automatic local fallback.

The optional [isolated worker launcher](ISOLATED_WORKER.md) runs the Rust/Lua
worker with network disabled and proxies inference over bounded stdio; OAuth and
budgets remain in the trusted host controller. Production isolation and resource
gates remain incomplete as detailed there.

A credential-free stdio tool bridge reuses the same Rust implementation for
comparison clients. [MCP.md](MCP.md) describes the verified native client marker
reads and the remaining comparison controls.
The private HTTP [gateway](GATEWAY.md) now shares OAuth inference and durable
budgets with the Unix broker. Live strict-profile and native OpenCode/MCP checks
pass; a Codex profile and full comparison controls remain pending.

## Organization policy rejects sign-in

For “your organization does not allow this application”, a global administrator
reviews [Admin Console → External access](https://admin.openai.com/external-access).
Select the relevant organization, open the application, then its **Access** tab.
Review its Sign in with ChatGPT permission and the **Organization defaults**.
Prefer a specific application permission over unnecessarily broad changes.
Workspace owner/admin and global admin are separate roles.
[Official administration guide](https://help.openai.com/en/articles/12289294-managing-your-tenant-in-admin-console)

The exact `3p_delegated_access_policy_denied` setting mapping is not established
by public documentation. A personal-access-token creation permission is a separate
control; enabling it has not been shown to authorize this OAuth flow. The current
[plan-usage guide](https://developers.openai.com/siwc/quickstart) names eligible
Plus and Pro users. Do not assume Business eligibility or that an organization
setting can enable it. Confirm eligibility with OpenAI if this route is rejected.

After a confirmed policy resolution, start a new login attempt. Do not repeatedly retry a policy denial.
Sign-in permission does not itself establish eligibility for ChatGPT plan
inference; validate the granted inference scopes and the actual account catalog.
Do not copy another application's tokens or change routes to evade the policy.

## Per-run inference broker

Once signed in and after selecting a model actually available to the account:

```sh
uv run --project control --locked python control/broker.py \
  --run-dir /absolute/protected/run-directory \
  --model MODEL_ID --effort medium --max-requests 60 --max-tokens 100000
```

Configure the Rust worker with an explicit JSON configuration:

```json
{
  "broker_socket": "/absolute/protected/run-directory/inference.sock",
  "model": "MODEL_ID",
  "model_options": {"reasoning_effort": "medium"}
}
```

The broker fixes the upstream endpoint, model and effort, stores its budget outside
the worker, and sends only Responses result data over a private Unix socket.
Requests have a four-byte big-endian length followed by UTF-8 JSON; responses use
the same framing. Frame size is limited to 1 MiB.

The socket is a spending capability, not public infrastructure. Do not expose it
to untrusted tools. Run one broker per evaluated run; restarting it with the same
protected run directory cannot reset the saved request/token budget.
The final in-flight request may exceed a token threshold; accounting reports that
fact rather than promising a hard provider-side token cap.

The exact `subscription_sharing_usage_limit_exceeded` code pauses new inference
across brokers sharing the auth directory, including after restart. The broker
recognizes both HTTP error responses and failed SSE events. It keeps credentials
and budgets intact and does not guess a reset time or change billing paths.
Already in-flight requests cannot be recalled. After reviewing
[ChatGPT Usage](https://chatgpt.com/#settings/Usage), an operator can explicitly
clear the local pause with `python3 control/auth.py resume-usage`; this does not
override provider limits. `status` includes `usage_paused`.

Other documented subscription-sharing codes determine whether bounded retry is
appropriate. An unreadable error body does not justify retry. Error bodies are
limited to 64 KiB. Only fixed messages and recognized codes cross the worker
socket; private `provider-error.json` retains HTTP status, body shape, bounded
code/parameter and request ID for diagnosis, excluding the upstream message.

## Current verification and remaining work

Local unit tests validate forged callbacks, JWT/claims rejection, protected storage,
refresh rotation/failure, fixed broker policy, bounded SSE parsing, and incomplete
stream rejection. Rust tests validate history/tool/reasoning conversion.

Real authorization and account model-catalog retrieval have succeeded locally
with a Pro account. Live single-request checks now pass both directly through
the broker and through the headless Rust/Lua minimum worker over its Unix socket,
using `gpt-6-luna` with low reasoning. The worker check used 296 tokens and returned
the exact expected marker. The transport sent finalized output items followed by
a completed envelope with an empty output array; the broker now reconstructs that
array from indexed finalized items, never from unfinalized deltas. This is not
evidence of coding quality. A local Rust
integration test covers completed broker responses with `error: null`.
The complete
isolated tool executor, evaluation runner and quality gates remain in progress.
Do not interpret these components as a completed secure deployment.

```sh
uv run --project eval/legacy_control --locked python -m unittest discover -s eval/legacy_control -p 'test_*.py'
```

For a single live request without tools, using a model from the account catalog:

```sh
uv run --project control --locked python control/smoke.py --model MODEL_ID
```

Each invocation has one request, a 4096-token pre-request threshold and a 60-second
network timeout. As with the broker, the final in-flight request can exceed the
token threshold. No automatic retry is made. The command requires a completed
event and the exact output marker; HTTP 200 or an empty completion is insufficient.
It writes a protected report and durable budget under the printed run directory.

The complete minimum-worker path can be checked with:

```sh
cargo build --locked
uv run --project control --locked python control/worker_smoke.py \
  --binary target/debug/hrns --model MODEL_ID
```

This creates a private temporary run/workspace, exposes no command tools, uses
read-only minimum mode, and strips provider environment variables from the worker.
It is a connectivity check, not proof of OS isolation or a coding evaluation.

`broker.py` と `gateway.py` の `--text-verbosity low|medium|high` は応答の
verbosity を実行ポリシーに固定します。指定時はリクエストの `text.verbosity` が
一致しなければ予算予約前に拒否し、再起動時にも同じ設定を要求します。
hrns 側は `model_options.verbosity` で指定します。OpenCode MCP プロファイルは
現在 low のみ対応します。未指定の従来プロファイルに text を暗黙追加しません。


Native login (`native-oauth` build): run `hrns-control login [--auth-dir PATH]`
only when a new authorization is needed, and open its printed authorization URL
in a browser on the same machine. The callback binds only to 127.0.0.1 with a
fresh port, a ten-minute attempt deadline, three-second per-client header
read/write deadlines, and 16 KiB total headers / 8 KiB request-target limits.
No authorization code, verifier, ID token or token response is logged. State and
nonce are fresh random values; PKCE uses AWS-LC SHA-256 and a tested base64url
encoder. State is compared in constant time, callback fields must be unique,
and only the issued client ID can be exchanged. Signature/issuer/audience/nonce
and granted inference scopes are checked before atomic credential replacement.
Returning registrations retain client/host IDs and require the same verified
subject; cancellation or denied consent preserves the existing account.

The terminal URL intentionally omits ID-token/account hints, including during
reauthorization, so no retained ID token enters terminal output or browser-launch
arguments. Users must select the original account in the browser; another account
is rejected before replacement. This differs from the documented hinted returning
sign-in experience. Browser launching is manual; no desktop dependency is added.
For a confirmed `invalid_grant`, native login retains the issued client in memory
and starts a fresh authorization with new state, nonce, PKCE and loopback port.
It allows at most three authorization attempts within the original ten-minute
deadline, never retries an already used code, and aborts other exchange failures.
If the process exits, an unvalidated registration is not persisted. The loopback/denial tests and
synthetic signed-token tests pass; a complete native live sign-in has not yet
been run. The existing user's valid session was not reauthorized for these tests.

Official protocol reference: [Registration and sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in).

The native broker's supplemental credential-reflection guard snapshots saved
access/refresh/ID tokens immediately before and after serialized access-token
refresh. It rejects literal matches in request JSON strings/keys before upstream
inference. Completed output is checked for the saved tokens, concatenated assistant
text/refusal parts, and decoded JSON function arguments before worker delivery.
Usage is committed even when a completion is rejected; the diagnostic contains
only a fixed reflection kind. Synthetic tests cover all six pre/post-rotation
tokens across literal, split-text and Unicode-escaped argument output, plus
request rejection and benign opaque-reasoning preservation. This is a bounded
known-string safeguard, not general DLP: arbitrary encodings, transformations,
partial fragments and credentials not present in the snapshots are not covered.
It does not replace worker isolation or secret-free tool environments.


The Python broker writes `completion-N.json` after committing completed-response
usage and before releasing that completed event. `model_observation` distinguishes
`match`, `different`, `missing` and `unusable`; `matches_requested_model` is null
when unknown. Only an exact requested ID is copied as `reported_model`. Other
provider strings are withheld, not normalized or silently treated as aliases.
This is provider-reported metadata, not independently attested model identity.
It neither changes inference success nor relaxes accounting. Existing native
Rust-controller observations are separate; this receipt is Python-broker-only.


Python Broker now retains the bounded SSE sequence until verified completion and
known-credential checks finish. Encoded buffered events retain the existing 8 MiB
stream cap; finalized response size remains bounded separately. The gateway still
returns SSE in original event order, but no upstream progress is relayed early.
This deliberately changes first-event timing and disconnect behavior: a client
that disconnects while collection is running may only be noticed at completion
or the upstream timeout. Reservations remain conservative for interrupted work;
completed upstream usage is committed even when output is refused.

The guard checks access/refresh/ID token values known before and after credential
refresh, rejects reflected request content before upstream inference, and rejects
response strings/keys, rendered assistant text/refusal fragments, and JSON-decoded
function arguments (including collected argument deltas). It never relays a
partial event prefix while checking. No guard opt-out was introduced. This is
known-value reflection defense, not generic DLP, arbitrary encoding detection or
proof that unknown secrets cannot leak. Buffer size is not a Python heap bound.
Default native Rust-controller behavior is unchanged; previous Python streaming
performance observations predate this change.
