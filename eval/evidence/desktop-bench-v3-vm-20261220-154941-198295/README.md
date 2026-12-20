# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T06:52:52.454948+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d07a4eaea58ec1c164c26d1656502a5d9b0dc21c
Binary SHA-256 `c183b85622e51242c07d4e2ffb4fe49936ec4151aa5d2aa89040cec99692bc45`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 23719.312 | 2 | 2 | 0 | fail (actor_failed) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 26123.282 | 2 | 2 | 0 | fail (actor_failed) |
| L7-2 (background) | en-US | — | 1515.428 | 4660.739 | 4816.717 | — | 5875.556 | 3 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 6635.587 | 16523.533 | 16679.253 | — | 22388.131 | 7 | 5 | 0 | fail (unsupported_in_background) |
| L7-3 (background) | en-US | — | 1000.649 | — | — | — | 1034.275 | 1 | 0 | 0 | fail (confirmation_required) |
| L7-3 (background) | ja-JP | — | 1107.027 | — | — | — | 1142.428 | 1 | 0 | 0 | fail (confirmation_required) |
| L7-4 (drive) | en-US | — | — | — | — | — | 26730.229 | 1 | 1 | 1 | fail (actor_failed) |
| L7-4 (drive) | ja-JP | — | 9353.503 | — | — | — | 17899.469 | 1 | 2 | 1 | fail (confirmation_required) |
| L7-5 (drive) | en-US | — | — | — | — | — | 15976.909 | 1 | 1 | 1 | fail (actor_failed) |
| L7-5 (drive) | ja-JP | — | 11713.745 | 14244.125 | 14471.323 | — | 15453.835 | 1 | 2 | 1 | fail (unexpected_game_input) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 3940.883 | 19040.219 | 23719.312 | — | — | — |
| L7-1 | ja-JP | — | — | 7618.777 | 17937.463 | 26123.282 | — | — | — |
| L7-2 | en-US | — | — | 5287.128 | 5287.128 | 5875.556 | — | — | — |
| L7-2 | ja-JP | 6675.083 | 7663.505 | 7734.177 | 9256.225 | 22388.131 | 12383.961 | — | — |
| L7-3 | en-US | — | — | 469.777 | 469.777 | 1034.275 | — | — | — |
| L7-3 | ja-JP | — | — | 555.777 | 555.777 | 1142.428 | — | — | — |
| L7-4 | en-US | — | — | 26161.13 | 26161.13 | 26730.229 | — | — | — |
| L7-4 | ja-JP | — | — | 17296.406 | 17296.406 | 17899.469 | — | — | — |
| L7-5 | en-US | — | — | 15467.742 | 15467.742 | 15976.909 | — | — | — |
| L7-5 | ja-JP | 14471.323 | — | 14716.039 | 14716.039 | 15453.835 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_failed

- confirmation_required

- unexpected_game_input

- unsupported_in_background

- unsupported_streaming_text
