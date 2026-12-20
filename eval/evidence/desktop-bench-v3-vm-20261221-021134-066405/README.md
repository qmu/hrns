# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T17:15:31.409124+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision f10a3b16f87c6a1d5a5f529e7763a83fdbde21ea
Binary SHA-256 `6cfe1af43c268612dfc9420b52e7f56bb4e7a619614dca94bd817d74d8933b7c`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 11820.772 | 13898.296 | 14086.16 | — | 71097.75 | 19 | 21 | 0 | fail (confirmation_required) |
| L7-1 (background) | ja-JP | — | 12206.036 | 14565.18 | 14746.361 | — | 67230.097 | 19 | 21 | 0 | fail (confirmation_required) |
| L7-2 (background) | en-US | — | 1768.555 | 13870.937 | 14020.025 | — | 79004.66 | 24 | 21 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 2941.101 | 5917.859 | 6061.645 | — | 7287.745 | 3 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 1409.696 | 2070.286 | 2304.692 | — | 10537.623 | 4 | 1 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 1280.746 | 1936.877 | 2170.448 | — | 10438.671 | 4 | 2 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | — | — | — | — | 4269.09 | 1 | 1 | 1 | fail (actor_stopped) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 5970.732 | 1 | 1 | 1 | fail (actor_stopped) |
| L7-5 (drive) | en-US | — | 3223.153 | 5088.414 | 5261.34 | — | 18414.412 | 6 | 6 | 9 | fail (effect_not_observed) |
| L7-5 (drive) | ja-JP | — | 3553.497 | 6137.528 | 6295.883 | — | 21869.202 | 6 | 6 | 9 | fail (effect_not_observed) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 14086.16 | 15337.946 | 6188.862 | 7131.415 | 71097.75 | — | — | — |
| L7-1 | ja-JP | 14746.361 | 15949.137 | 5399.624 | 7006.705 | 67230.097 | — | — | — |
| L7-2 | en-US | 4002.835 | 4972.127 | 3429.608 | 4482.052 | 79004.66 | 68987.47 | — | — |
| L7-2 | ja-JP | — | — | 6585.635 | 6585.635 | 7287.745 | — | — | — |
| L7-3 | en-US | 2304.692 | 3605.055 | 2724.28 | 6849.747 | 10537.623 | — | -6808.44 | — |
| L7-3 | ja-JP | 2170.448 | — | 2547.508 | 7101.764 | 10438.671 | — | -3934.163 | — |
| L7-4 | en-US | — | — | 3494.653 | 3494.653 | 4269.09 | — | — | — |
| L7-4 | ja-JP | — | — | 4869.752 | 4869.752 | 5970.732 | — | — | — |
| L7-5 | en-US | 5261.34 | — | 5815.589 | 6387.301 | 18414.412 | — | — | — |
| L7-5 | ja-JP | 6295.883 | — | 7087.823 | 7266.788 | 21869.202 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_stopped

- confirmation_required

- early_on

- effect_not_observed

- step_limit

- unsupported_streaming_text
