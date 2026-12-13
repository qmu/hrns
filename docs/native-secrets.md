# Native parent credentialed HTTPS actions

Full can handle `recipes/broker_http.lua` calls in Rust, without a Python broker
or a separately installed HTTP client. This is connected to both ordinary parent
execution and delegated native children; the child's `hrns-broker` request returns
to the parent before any Docker command is considered.

When ordinary Full starts with a configured secret broker and execution capability,
the bundled Lua registers `broker_actions`, `broker_authenticate` and `broker_http`
automatically. No `--plugin` path is needed. Explicitly loading the same recipe
remains supported; it does not register duplicate tools. `--extensions` can omit
`broker` to opt out. A Full parent without a configured broker does not advertise
these tools. Minimum/Standard defaults remain unchanged.

[Native browser workflows](native-browser.md) reuse this parent policy for real
Chromium DOM operations. Certificates, secret expansion and cookies stay here;
the networkless browser receives redacted responses. No human approval is added.

The native `hrns-broker` operation `read_back` accepts only action, URL, optional
headers/client_cert, and either `save_as` or `expected_sha256`. With a lowercase
64-character expected digest it reads up to 16 MiB in a bounded 64 KiB buffer,
checks credential values across read boundaries, and returns HTTP status, byte
count, actual digest and `verified` without saving or returning the response body.
An over-limit or credential-containing body produces no digest. Other broker
responses retain the 1 MiB bound. It always uses GET and never performs
automatic login or retries. Ordinary Full exposes this as the
conditional built-in `verify_remote_sha256` tool when the parent has a configured
secret broker and execution is enabled. A received non-2xx status returns
`verified=false`; transport errors remain unknown. OAuth actions need explicit
`broker_authenticate` first. Builder remote-output grading uses `read_back` to
check absence before a trial and fetch the actual stored bytes afterward. The
same HTTPS, origin, secret-isolation and command-budget limits apply; `save_as`
keeps its existing download bound. Read-back does not add
cloud-specific operations or claim that arbitrary servers make GET side-effect-free.
An action configured for S3 below also signs read-back GET requests.

## S3 signed uploads and read-back

`recipes/s3_upload.lua` uploads a declared file with PUT. The native parent applies
[AWS S3 Signature Version 4](https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sig-v4-header-based-auth.html)
to the actual request and payload. No AWS SDK, CLI, Python process, credential
environment discovery or human confirmation is involved. Existing Full crypto
dependencies provide SHA-256/HMAC; no new runtime dependency is added.

Configure the private parent policy with secret **names** bound to signing fields:

```json
{
  "version": 1,
  "secrets": {
    "aws_access": {"file": "/absolute/operator/aws-access-key"},
    "aws_secret": {"file": "/absolute/operator/aws-secret-key"},
    "aws_session": {"file": "/absolute/operator/aws-session-token"}
  },
  "actions": {
    "s3": {
      "origins": ["https://example-bucket.s3.ap-northeast-1.amazonaws.com"],
      "secrets": [],
      "s3": {"region": "ap-northeast-1", "access_key": "aws_access",
             "secret_key": "aws_secret", "session_token": "aws_session"}
    }
  }
}
```

Omit `session_token` and its secret entry for long-lived credentials. Signing
credentials must not also appear in that action's `secrets` placeholder grants:
they are used by the signer, not expanded into caller-controlled headers/bodies.
The action catalog exposes `authentication=s3_sigv4` and region, never key values
or their private paths. Optional CA/mTLS policy works with configured S3-compatible
HTTPS endpoints, including explicit ports. Supply the correct regional endpoint;
redirects are not followed and region changes are not guessed.

With the recipe loaded, call `s3_upload`:

```json
{"action":"s3","url":"https://example-bucket.s3.ap-northeast-1.amazonaws.com/reports/2026-09.duckdb",
 "path":"invoices.duckdb","content_type":"application/octet-stream"}
```

It requires a signed action (`operation=s3_request` at the native broker boundary)
and returns HTTP 200, ETag/version ID when present, and `independently_verified=false`.
ETag is not assumed to be an MD5 digest. The object may overwrite an existing key.
Use `broker_http` GET/save_as or builder `readback` on the same signed action to
retrieve and independently inspect bytes. The current single-file workspace limit
still applies; multipart S3 uploads, streaming signatures, SigV4a and presigned URLs
are not implemented. Credentials are loaded at broker startup; role assumption,
metadata-service discovery and automatic rotation/STS refresh remain open.

The signer owns Authorization, Host, date, payload hash and session-token headers.
It signs supplied stable headers, escapes key/query bytes, preserves duplicate
slashes/dot segments, sorts encoded query pairs and rejects competing presigned
authentication parameters. Upload bytes are hashed, never `UNSIGNED-PAYLOAD`.
The parent UTC clock supplies signing time. Credential/authorization/signature
echoes are redacted using bounded sensitive-state tracking. Exhausting that bound
fails before the next request; no unbounded signature history is retained.
Failed or ambiguous PUTs are not automatically replayed. Caller policy decides
how to reconcile remote state and continue; there is no implicit approval wait.
`s3_reconcile_upload` takes the configured action, exact object URL and the
original local file path. It issues one signed parent-broker GET and compares
the remote SHA-256 and byte count with the current local bytes. Only an exact
200 match returns `verified=true`. A 404 or mismatch remains unverified; the
tool never repeats the PUT. A matching object proves its observed bytes at
read time, not that no other external effect occurred.

For explicit new-object creation, `s3_create` uses a file-only signed PUT with
broker-owned `If-None-Match: *` and `x-amz-meta-hrns-operation` headers. The operation
ID is the journal identity plus the actual request sequence. The private intent
records target-URL hash, payload hash and byte count before sending. Callers cannot
supply the reserved metadata; conditional precondition overrides, copy headers,
root paths and query subresources are refused. Ordinary `s3_upload` retains its
existing overwrite behavior.

Retain the returned `operation_id`, including on response loss, then call
`s3_reconcile_create` with the same action, exact URL and original local file.
Its signed, GET-only native `s3_read_back` requires a matching retained
private conditional-create intent: operation ID, action, target hash and payload
hash must agree before sending. No missing legacy intent is inferred. A 200 with
matching bytes and operation metadata yields `observed_applied`; conflicting
metadata yields `conflict`. Missing or unavailable evidence remains `unknown` and
never permits write replay. It does not clear the private unknown journal, resolve
all earlier effects or automatically resume an unknown pipeline step. Typed `write_intents` are now checkpointed before HTTP send, independently of
`current` and `last_unknown`, so later reads or failures do not replace them. Each
immutable entry retains sequence, action, target/payload fingerprints, byte count
and optional delegation identity. Startup migrates still-present legacy typed
current/last-unknown entries, deduplicates equal entries and refuses conflicts.
Already-lost legacy data cannot be reconstructed.

The retained list is capped at 32 entries and shares the unchanged 8 KiB journal
ceiling; whichever limit is reached first refuses a new write before HTTP send.
Existing entries are not evicted. This currently includes known/failed attempts;
resolved-intent archival/reclamation and integrated acceptance remain open.

Native conditional-create read-back now records its latest observation per
operation in private `.hrns/native-action-observations.record` before returning
`verified=true`. Rust determines the state from the retained intent, actual GET
bytes and operation metadata; callers cannot submit verification flags. The file
is linked to the journal identity and intent sequence, includes the observer's
sequence and policy fingerprint, and rejects stale or malformed observations.
New conflict/404 evidence replaces an older success for that operation. Original
transport unknowns remain intact; this does not settle all historical effects.

`s3_operation_status` retrieves that stored observation without network traffic.
It always returns `fresh=false`, plus `policy_matches`, and never grants replay
or substitutes for a fresh read-back before continuation. Delegated lookups and
read-back are restricted to their recorded task/invocation context; the parent
can inspect its configured action's retained operations.

The observation file has its own 8 KiB/32-entry ceiling, with no eviction on a
capacity error. This adds one parent-owned file, not per-child state; these two
files' ceilings are not a whole-workspace quota. A failed private commit does not
return verification success. A crash between the GET and commit leaves original
unknowns and, at most, older explicitly historical evidence. Full observation
archival, reclamation and pipeline continuation integration remain open.

This relies on the configured service implementing
[AWS conditional-write semantics](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)
and [REST object metadata](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html).
Conditions concern the current object version; deletion/versioning or other
writers prevent a universal historical exactly-once claim. Read-back here observes
the current object under the configured trust/permissions, not a complete remote
transaction ledger. No 409/412 or transport failure triggers an automatic PUT retry.

Validation includes AWS's published GET/PUT signature vectors and a separate
Python-stdlib verifier receiving real TLS requests from the native binary. It
checks parent and scoped-child upload/read-back, temporary credentials, encoded
keys/query pairs, rejection of altered payloads, response redaction and invalid
configuration/header overrides. These offline checks do not prove acceptance by
a real AWS account or every S3-compatible service.

## Google Drive uploads

`recipes/drive_upload.lua` implements Drive v3 file creation with a folder ID,
file name and binary input. Rust assembles `multipart/related`; Lua never reads
the access token or serializes PDF bytes. This follows Google's
[multipart upload protocol](https://developers.google.com/workspace/drive/api/guides/manage-uploads#multipart).
It uses the existing parent HTTPS transport, with no Google SDK or Python service.

For unattended use, configure a refresh action using already-provisioned OAuth
credentials. Names below reference private secret files, not literal credentials:

```json
{
  "version": 1,
  "secrets": {
    "drive_client": {"file": "/absolute/operator/drive-client-id"},
    "drive_client_secret": {"file": "/absolute/operator/drive-client-secret"},
    "drive_refresh": {"file": "/absolute/operator/drive-refresh-token"}
  },
  "actions": {
    "drive": {
      "origins": ["https://www.googleapis.com"], "secrets": [],
      "oauth": {"client_id": "drive_client", "client_secret": "drive_client_secret",
                "refresh_token": "drive_refresh",
                "refresh_store": "/absolute/operator/private-drive-refresh-store"}
    }
  }
}
```

Omit `token` from the `drive_upload` tool call to require this refresh-capable
action. The native parent obtains a Bearer token before the first valid resource
request and refreshes before expiry, following Google's
[refresh-token protocol](https://developers.google.com/identity/protocols/oauth2/web-server#offline).
The cache is shared by that parent's children and lasts only for that process.
`refresh_store` is optional. Pre-create its directory outside the workspace,
owned by the parent user with mode 0700, and give each OAuth action a separate
directory. The parent holds its lock for the broker lifetime. The initial
refresh secret seeds a private `refresh.json`; after the token endpoint rotates
it, the parent atomically saves the new value with mode 0600 before sending the
resource request. A later process resumes from that value. Changing the
configured seed secret intentionally resets the stored token after reauthorization.
If persistence fails, the resource request is withheld. Without a store,
rotation stops that action. The private action journal keeps that block across
process restarts while the configured seed is unchanged, so the old refresh
token is not resent. Replacing the seed after operator repair clears the block.
The parent also records a pending refresh before sending the token request and
clears it only after a usable response and rotated credential are saved. An
interrupted or ambiguous refresh requires operator repair before that seed can
be sent again, including across process restarts.
`client_secret` is optional for clients whose token endpoint does not require it.
Initial OAuth authorization/consent and refresh-token provisioning are not performed
by this tool; absent/revoked credentials produce an error, not a confirmation wait.

`oauth.token_url` defaults to `https://oauth2.googleapis.com/token`. A private policy
may override it with an HTTPS endpoint. This fixed endpoint has a separate agent
and is not implicitly added to the resource origin grants. It uses the action's
CA/client-certificate configuration and never follows redirects or keeps cookies.
Refresh credentials cannot also be action placeholders. S3 signing, automatic
form login and OAuth refresh cannot be combined on one action; caller-supplied
Authorization on a refresh action fails before authentication or resource traffic.

Each refresh is one bounded POST charged to the shared command budget and journal,
within the original call deadline. Token responses are capped at 32 KiB, never
forwarded to Lua, and require a Bearer token and integer `expires_in` from 1 to
604800 seconds. Expiry uses a monotonic clock with an early-refresh margin.
Issued tokens join bounded response redaction state. Refresh failures do not send
the resource request. A resource 401 invalidates the cache but is returned as-is:
there is no automatic resource replay, including for POST uploads. A later explicit
request can refresh again. Rotating tokens require the optional persistent store;
the original operator secret file is not overwritten. Store locking is local to
one filesystem and does not establish cross-host credential coordination.

GET-only builder `readback` never triggers an authentication POST. Before grading,
call `broker_authenticate {action="drive"}` from `recipes/broker_http.lua` (native
`operation=authenticate`) to prepare the cache when needed. It returns only an
authentication receipt, not the token. A missing/expired token during read-back
fails without sending a request; it does not silently widen the grading contract.

Alternatively, for an externally managed static **access token**, add its name to
the private parent policy and grant the Google API origin:

```json
{
  "version": 1,
  "secrets": {"drive_token": {"file": "/absolute/operator/drive-access-token"}},
  "actions": {
    "drive": {"origins": ["https://www.googleapis.com"], "secrets": ["drive_token"]}
  }
}
```

Load the recipe as a parent or generated child's selected plugin. The tool call is:

```json
{"action":"drive","token":"drive_token","folder_id":"DRIVE_FOLDER_ID",
 "path":"pdfs/invoice.pdf","name":"invoice.pdf","content_type":"application/pdf"}
```

The default URL is `/upload/drive/v3/files?uploadType=multipart` on
`https://www.googleapis.com`, with `supportsAllDrives=true` and selected response
fields. Success requires HTTP 200/201 and a nonempty returned file ID. The optional
`upload_url` allows an explicitly configured compatible endpoint; parent origin
checks still apply. Folder permissions and OAuth scopes must permit creation.
Static tokens are loaded when the broker starts and are not automatically renewed.
Resumable upload is not implemented. A 401 is returned without login or POST replay.
An ambiguous response must be reconciled by the caller: Drive names are not unique,
and blindly issuing another create can duplicate a file. This tool does not add a
confirmation wait or claim independently verified storage from an HTTP receipt.

To establish a known destination before upload, call `drive_generate_ids` with
`{action="drive",count=5}`. This uses Drive's
[pre-generated file IDs](https://developers.google.com/workspace/drive/api/guides/create-file#generate_ids_to_use_with_your_files)
and accepts 1–32 IDs per tool call. Persist the returned `ids` in the job and pass
one as the optional `file_id` argument to `drive_upload`. This supports ordinary
binary files such as PDFs, not conversion to Google Workspace documents.
`api_url` can override the query-free generateIds endpoint under the parent origin
policy. Responses must contain the requested number of unique IDs in Drive space.

When `file_id` is supplied, upload metadata includes it and the returned ID must
match. A mismatch is reported as an unknown outcome. A repeated create of the same
ID returns 409; the recipe returns that conflict without treating it as success.
Reconcile by reading the known ID's bytes and metadata:
`GET /drive/v3/files/ID?alt=media` and
`GET /drive/v3/files/ID?fields=id,name,parents`. Builder grading can freeze these
destinations before candidate execution. No automatic retry or confirmation is added.

`drive_reconcile_upload` performs those two GETs through the parent broker for
one pre-generated `file_id`. Supply `action`, `file_id`, the original local
`path`, expected `name` and `folder_id`. It compares the remote media SHA-256
and byte count with the current local file, then requires the returned ID, name
and sole parent folder to match. `verified=true` applies only to that observed
object at read time; it does not establish that other external effects did not
occur. A missing object, changed local source, invalid response or failed read
returns unverified and does not trigger another upload. The OAuth token must
already be cached; this read-back does not refresh it. The tool can be called
from the same recipe as `drive_upload`; optional `api_url` selects a
parent-authorized Drive files base path for a local test endpoint.

Generic `broker_http` also accepts `multipart={metadata,content_type}` alongside
`body_file`. Metadata is a literal JSON object (at most 8192 serialized bytes),
never secret-expanded. Media types are validated and the broker owns the outer
Content-Type and collision-checked boundary. Binary bytes must pass the same
confined-path, file-size and credential-leak checks as ordinary uploads. The
assembled request is capped at 5 MB (5,000,000 bytes), and the existing `file_bytes` limit (at most
4 MiB, normally smaller) still applies. Other body sources cannot be combined.

Offline controls exercise actual TLS/mTLS with a protocol-parsing test endpoint,
including Unicode metadata, exact binary bytes, parent-only authorization,
invalid input rejection and unsuccessful/ambiguous response handling. They do
not establish acceptance by a real Google account.

The six-step cloud-protocol control reuses four unchanged model-generated Lua
sources (browser acquisition, extraction, CSV and DuckDB) with prepared S3/Drive
storage wrappers. A native parent allocates fixture-generated IDs, hands them to a
scoped child, sends SigV4 PUT and OAuth multipart creation, then reads stored
DuckDB/PDF bytes and Drive metadata back through the native broker. Independent
SQL/schema/digest checks still apply. Evidence:
`eval/evidence/native-cloud-pipeline-offline-1/`. The local server implements a
protocol subset; this is neither fresh all-six generation nor real-account proof.

## Configuration

The worker config selects an operator-owned policy file:

```json
{"secret_broker":"/absolute/operator/actions.json"}
```

The policy and all referenced files must be outside the parent's workspace,
regular files with one link, owned by the current user and private (0600).
Paths are absolute; `~` is not expanded. CA files use the same private-file rule.
The policy is versioned and rejects unknown fields:

```json
{
  "version": 1,
  "secrets": {
    "site_password": {"file":"/absolute/operator/password"},
    "certificate": {"file":"/absolute/operator/client-bundle.pem", "kind":"client_cert"},
    "upload_token": {"file":"/absolute/operator/upload-token"}
  },
  "actions": {
    "portal": {
      "description":"Download invoice PDFs from the certificate-authenticated portal",
      "origins":["https://portal.example.test:443"],
      "secrets":["site_password","certificate"],
      "client_cert":"certificate",
      "ca":"/absolute/operator/ca.pem",
      "login": {
        "url":"https://portal.example.test:443/login",
        "method":"POST",
        "form":{"password":"{{site_password}}"}
      },
      "reauth_retry_posts":["https://portal.example.test:443/reports"]
    },
    "upload": {
      "origins":["https://storage.example.test"],
      "secrets":["upload_token"]
    }
  }
}
```

Client PEM bundles contain a certificate chain and one private key. Without `ca`,
the native TLS implementation uses its WebPKI roots. Verification is always on.
Origins include scheme, host and optional port, without a trailing slash. Request
origins must match exactly; an explicitly written `:443` differs from an omitted
port. URL userinfo, fragments and secret placeholders are rejected. No automatic
redirects or environment proxies are used.

Ordinary Full starts its TUI with the broker tools when configured:

```sh
hrns --preset full --root /project --config /operator/worker.json
```

For a delegated child, explicitly include `recipes/broker_http.lua` among its
declared plugins. A headless Full parent can use the same built-in tools with `-p`.

The TUI and native Web automatic-broker paths preserve the private policy path in
their operator-side worker configuration. `host.config` and serialized child
configuration do not contain it. They contain neither credential values nor PEM
material. The recipe's `broker_actions` tool discovers action names, optional
operator descriptions (at most 512 bytes), exact origins, value-placeholder names,
client-certificate names and whether automatic login is configured. It returns no
policy/secret/CA paths, login forms, cookie state or credential values. Descriptions
use the same known-value redaction as responses and are context, not instructions.
Discovery uses the existing parent delegation channel, including for scoped children,
without network requests or consuming the HTTP command allowance. It requires the
same execution capability as the recipe. The native wire request is
`{"operation":"list_actions"}`; legacy Python brokers do not implement this operation.

## Secrets from a command

Use `command` in place of `file` in the private parent policy. With the
1Password CLI desktop app integration enabled, 1Password can show an approval
prompt (for example, Touch ID) on the first use of an action that grants the
secret. The prompt comes from 1Password. The parent waits within the action
deadline and caches each successful fetch in memory for its process lifetime.

```json
{
  "version": 1,
  "secrets": {
    "portal_user": {"command": ["/opt/homebrew/bin/op", "read", "op://Private/Portal/username"]},
    "portal_password": {"command": ["/opt/homebrew/bin/op", "read", "op://Private/Portal/password"],
                        "timeout_secs": 90, "env": ["OP_ACCOUNT"]}
  },
  "actions": {
    "portal": {"origins": ["https://portal.example"], "secrets": ["portal_user", "portal_password"]}
  }
}
```

- Specify 1–16 argv strings of at most 1024 bytes each. The parent starts the
  program directly. Its absolute path must resolve outside the workspace to
  a regular file owned by the current user or root, with group and other write
  permissions disabled.
- `timeout_secs` accepts 1–300 seconds and defaults to 60. The HTTP or browser
  call's remaining deadline also applies to every fetch. Timeout or cancellation
  kills the process group.
- The working directory is `/`, stdin is closed and stderr is discarded. The
  command receives `HOME`, `USER`, `LOGNAME` and `TMPDIR` when set, plus
  `PATH=/usr/bin:/bin`. Use `env` to pass through up to eight additional names.
  The fixed PATH and existing protection for hrns and OTLP credentials apply.
- Stdout is capped at 16 KiB before trailing CR/LF is trimmed. `kind` defaults
  to a UTF-8 `value`. Use `client_cert` for a PEM bundle with the client
  certificate chain and private key. S3 signing and OAuth refresh credential
  bindings continue to use file secrets.
- The parent fetches every command secret in the action's grant list before
  sending its first request, including browser navigation before a form
  submission. An empty or invalid output, unsuccessful exit, timeout or
  cancellation fails the action with the secret name and a fixed reason. A later
  use retries the failed fetch. Discovery only lists secret names. The
  command's argv, stdout and stderr stay out of tool results and records.

## Requests and behavior

`broker_http` accepts `action`, `url`, `method` (GET/POST/PUT), `headers`, `form`,
`client_cert`, `save_as` and `body_file`. The native transport also accepts a text
`body` when called through `host.exec`; the stock recipe exposes form/file bodies.
A client-certificate name, when supplied, must equal the action's configured
certificate. Select at most one body source. GET has no request body.

Secret placeholders are expanded only in headers, text bodies and form values,
and only from the action's granted names. Forms are percent encoded. The parent
owns Host, Cookie, Content-Length and connection/framing headers. Cookie handling
uses the existing HTTP library's RFC cookie store, separately per action and
origin, in parent memory only. Cookies are not persisted across worker restarts.

- A successful `save_as` writes bounded binary bytes into the current workspace
  and returns length and SHA-256. HTTP error bodies are not saved as artifacts.
  Known credential/cookie bytes in a download cause refusal before publication.
- `body_file` reads a confined file from the current step's workspace, including a
  declared input or a file produced by that step. Known credential bytes cause
  refusal. Absolute paths, traversal, links and `.hrns` state are not accessible.
- Text responses redact known secret/cookie values, percent-encoded variants and
  JSON-escaped variants. Only Content-Type, Content-Length, Location, Retry-After
  and ETag are returned, with redacted values. Set-Cookie is never returned.
  This is not a claim to detect arbitrary encodings invented by a remote server.
- An explicit login policy permits one authentication attempt and one GET retry
  after 401, or a 302/303 response identifying a login/sign-in page. The configured
  login must have the same origin as the request. `reauth_retry_posts` may list at
  most eight exact same-origin HTTPS URLs that the operator has established are
  read-only POST forms. For these URLs only, a known authentication response may
  trigger the same login and one replay of the original POST body. Login URLs
  cannot be listed. Redirects are not followed. Other POST/PUT requests and
  transport failures are never automatically repeated. A returned
  `reauthentication_attempted` flag describes the attempt, not proof of success.
- Each actual HTTP request, including login and retry, consumes the shared command
  budget. All requests for one tool call share its deadline. Timeouts and uncertain
  remote effects are identified; truncated output is explicitly marked by the recipe.

The operator's configured actions are available to exec-enabled delegated children;
per-step action grant narrowing is still open. All invocation read-only/no-exec
restrictions are enforced. Declared-file children still require a selected Docker
image to receive exec capability. A credentialed request itself runs in the parent;
ordinary child commands still use the configured isolated executor. This is not
an OS network sandbox claim for the native inference subprocess.

## Recovery and bounds

Before network I/O, a private, atomically replaced and fsynced
`.hrns/native-actions.record` records action name, origin, method, sequence and
unknown outcome. It contains no query, form, header, body, credential or key.
After a complete HTTP response it records status and `http_response_received`;
that does not assert that the business operation succeeded. A killed/interrupted
parent preserves uncertainty. The next configured worker injects the last unknown
operation into the model context and emits `secret_recovery`, without replay or
human confirmation. Lua state storage cannot replace this `.record` file.

The journal retains up to 32 unresolved operation summaries, plus the current and
last unknown operation. Stable references join the journal identity and sequence;
the policy fingerprint and sequence range accompany parent action observations.
This is not a complete historical audit log or a remote transaction/idempotency
system. Later operations may proceed while the caller investigates an older
unknown effect. Startup without the secret policy does not load this notice;
this is still an integration limitation.

Delegated broker and browser results retain a bounded projection of that parent-generated
observation in `executor_receipts[].action_receipt`. It includes operation IDs,
policy fingerprint, sequence range, last transport outcome and HTTP status, and
always declares `automatic_replay=false`. Response bodies, headers and child
claims are not copied into it. Malformed references are omitted. A response
receipt does not prove application or business success. A browser receipt spans
all parent HTTP intents within that delegated call; its last transport outcome
does not establish the outcomes of every earlier intent in the range.

If a delegated executor reports an unknown outcome, the native pipeline records
the step as unknown even if the child claims completion and publishes artifacts.
It leaves later steps pending; restart/resume cannot replay that step.
Reconciliation applies the same barrier to historical reports whose step or
whole-report status claims completion despite an unknown execution receipt.
It blocks continuation without rewriting the original report. Existing
read-back gates for known completed external effects still apply. Resolving an
unknown write requires capability-specific remote evidence; a matching file or
local receipt alone cannot establish exactly-once execution.

Before pipeline delegation starts, the parent persists a workspace-local invocation
ID derived from the run path, step ID and resumption number. Delegated broker
requests bind the validated task and invocation IDs to `current.delegation` before
the private HTTP intent is checkpointed, including OAuth refresh. If the parent
is killed while waiting for the response, the current/last-unknown recovery
notice therefore retains that identity even without a child result. The scope is
cleared after the synchronous dispatch so unrelated parent requests cannot inherit
it. These are correlation labels, not authority to replay or proof of remote
application. Legacy reports have no backfilled identity. Delegated browser fetches
use the same invocation scope, including all parent HTTP requests within the call.

New unresolved delegated operations also retain a bounded `unknown_delegations`
list alongside the compact `unknown_operations` history. Each entry contains the
operation sequence, task ID and invocation ID; join it to the journal ID to locate
the operation reference. Recovery exposes all retained entries, so a later unknown
or successful request does not replace an older invocation identity. Entries must
match a retained unknown sequence; duplicates, conflicting identities and invalid
IDs refuse. The list holds at most 32 entries, within the unchanged 8 KiB total
journal bound. Capacity errors preserve existing entries and refuse continuation;
no unresolved identity is evicted. The current intent remains separately recorded
if a crash occurs before it is summarized. Legacy rows without retained context
remain explicitly unmapped. Other executor surfaces, a complete effect archive,
remote operation-ledger verification and automatic reconciliation remain open.

Bounds: policy 64 KiB, 32 secrets (16 KiB each), 16 actions, four origins per action,
eight certificates per chain/CA set, 32 retained cookies per agent, 256 sensitive
representations / 1 MiB of redaction state, request JSON 32 KiB, expanded headers
16 KiB, text/form body 1 MiB, response 1 MiB. Uploads also obey the workspace file
limit, capped at 16 MiB. Output is capped by the caller at at most 64 KiB. The durable
record is capped at 8 KiB. New runtime dependencies are compiled Rust cookie/URL
libraries in Full; there is no new installed interpreter requirement.

## Evidence and remaining scope

`eval/test_native_secret_broker.py` uses a real local TLS server requiring a client
certificate, synthetic secrets and scripted model responses. It checks parent-side
login/cookies, binary download/upload, actual scoped child handoff, credential-free
workspace/session artifacts, origin/header/secret restrictions, refusal to save a
credential echo, no redirect following, no POST retry, timeout and real parent
SIGKILL recovery. Certificate generation uses OpenSSL and the test driver uses
Python; neither is invoked by the product path, which runs with an empty PATH.
The scoped broker control does not launch a Docker container; native Docker command
controls are separate and must not be inferred from that test.

The superseded Python fleet broker and its six-step runner have been removed. Native generated/cloud pipeline evaluations use this Rust parent broker. Remaining Python controller code under `control/` is tracked separately.
The registered prepared six-step live integration passed once (27 requests / 61,876
tokens), including independent remote-data checks. Its canary scan covers retained
outputs rather than every transient child model input. This does not establish
fault-injected acceptance, a browser/RPA implementation, cloud secret-store integration
or AWS request signing. See `eval/evidence/native-pipeline-interpretation-1.json`.
