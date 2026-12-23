# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T03:51:09.576814+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | 73506.079 | 8 | 0 | 2 | fail (decision_failed) | False | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | 78229.504 | 7 | 0 | 3 | fail (decision_failed) | False | False |
| L7-2 (background) | en-US | — | 2990.659 | 21370.877 | 21513.691 | — | 29304.985 | 7 | 3 | 3 | fail (completion_unconfirmed) | False | False |
| L7-2 (background) | ja-JP | — | 2953.909 | 26801.331 | 26959.811 | — | 59163.791 | 11 | 5 | 4 | fail (invalid_actor_command) | False | False |
| L7-3 (background) | en-US | — | 12742.916 | 13145.914 | 13419.624 | — | 13855.752 | 2 | 0 | 0 | fail (late_on) | False | False |
| L7-3 (background) | ja-JP | — | 2896.559 | 3299.539 | 6231.801 | — | 6460.439 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | — | — | — | — | 35145.528 | 2 | 0 | 2 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 37934.183 | 2 | 0 | 2 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | — | — | — | — | 35479.355 | 2 | 0 | 2 | fail (decision_failed) | False | False |
| L7-5 (drive) | ja-JP | — | — | — | — | — | 34253.48 | 2 | 0 | 2 | fail (decision_failed) | False | False |

State success 1/10 measured. Verifier rejected 0/1 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 6501.229 | 37838.746 | 73506.079 | — | — | — |
| L7-1 | ja-JP | — | — | 8564.632 | 36032.688 | 78229.504 | — | — | — |
| L7-2 | en-US | 11512.511 | — | 5797.482 | 11489.381 | 29304.985 | 19303.805 | — | — |
| L7-2 | ja-JP | 16944.186 | — | 8030.983 | 16871.804 | 59163.791 | 49148.166 | — | — |
| L7-3 | en-US | 13419.624 | 13839.308 | 4605.374 | 8904.609 | 13855.752 | — | 4316.371 | — |
| L7-3 | ja-JP | 6231.801 | 6447.807 | 6159.981 | 6159.981 | 6460.439 | — | 126.967 | — |
| L7-4 | en-US | — | — | 34834.888 | 34834.888 | 35145.528 | — | — | — |
| L7-4 | ja-JP | — | — | 37556.966 | 37556.966 | 37934.183 | — | — | — |
| L7-5 | en-US | — | — | 35023.796 | 35023.796 | 35479.355 | — | — | — |
| L7-5 | ja-JP | — | — | 33940.013 | 33940.013 | 34253.48 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- decision_failed

- invalid_actor_command

- late_on
