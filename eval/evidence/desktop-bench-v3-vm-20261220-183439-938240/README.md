# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T09:38:00.054101+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1f65253b232666cf736278616e66dcfc854ce2a0
Binary SHA-256 `5bd3e77620fb2af64fa5f7adaf2cfbab100ee9f98678f8a06e0f75cad1c757f8`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 2857.313 | 1 | 1 | 0 | fail (app_not_bound) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 2271.853 | 1 | 1 | 0 | fail (target_denied) |
| L7-2 (background) | en-US | — | 1005.378 | 2261.332 | 2416.171 | — | 3540.654 | 2 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 2990.504 | 4587.274 | 4715.409 | — | 6200.855 | 3 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 828.691 | 1483.336 | 1705.803 | — | 11407.506 | 6 | 3 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 1070.572 | 1724.558 | 1959.828 | — | 8957.912 | 6 | 3 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | 3138.169 | 4097.217 | 4328.258 | — | 5327.855 | 1 | 2 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 4673.862 | 1 | 1 | 1 | fail (invalid_actor_command) |
| L7-5 (drive) | en-US | — | 2969.804 | 3639.09 | 3797.821 | — | 10772.142 | 4 | 5 | 5 | fail (invalid_canvas_input) |
| L7-5 (drive) | ja-JP | — | — | — | — | — | 2111.431 | 1 | 1 | 1 | fail (invalid_actor_command) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 2231.507 | 2231.507 | 2857.313 | — | — | — |
| L7-1 | ja-JP | — | — | 1485.704 | 1485.704 | 2271.853 | — | — | — |
| L7-2 | en-US | — | — | 2955.457 | 2955.457 | 3540.654 | — | — | — |
| L7-2 | ja-JP | — | — | 5082.096 | 5082.096 | 6200.855 | — | — | — |
| L7-3 | en-US | 1705.803 | 2645.16 | 2576.651 | 2989.617 | 11407.506 | — | -7397.062 | — |
| L7-3 | ja-JP | 1959.828 | — | 1939.782 | 2309.398 | 8957.912 | — | -4152.253 | — |
| L7-4 | en-US | 4328.258 | — | 4953.438 | 4953.438 | 5327.855 | — | — | — |
| L7-4 | ja-JP | — | — | 4124.523 | 4124.523 | 4673.862 | — | — | — |
| L7-5 | en-US | 3797.821 | — | 4160.735 | 4476.485 | 10772.142 | — | — | — |
| L7-5 | ja-JP | — | — | 1626.46 | 1626.46 | 2111.431 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- app_not_bound

- early_on

- invalid_actor_command

- invalid_canvas_input

- outside_or_unobserved_canvas_input

- target_denied

- unsupported_streaming_text
