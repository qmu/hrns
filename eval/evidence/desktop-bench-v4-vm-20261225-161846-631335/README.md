# hrns desktop text v4 · background + drive · offline · vm · 2026-12-25T07:19:44.612340+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5f9584e769e1bcb25531ad840b5dd7502de84afd
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_background) | — | False |
| L7-1 (background) | ja-JP | — | 4298.084 | 4320.946 | 4898.104 | — | 12066.415 | 8 | 0 | 2 | fail (confirmation_required) | False | False |
| L7-2 (background) | en-US | — | 2496.152 | 2635.821 | 2980.031 | — | 8381.932 | 7 | 1 | 2 | fail (unsupported_background) | — | False |
| L7-2 (background) | ja-JP | — | 3619.888 | — | — | — | 5728.179 | 4 | 1 | 1 | fail (unsupported_background) | — | False |
| L7-3 (background) | en-US | — | 9417.531 | 9446.888 | 11026.983 | — | 11965.09 | 2 | 0 | 0 | fail (late_on) | False | False |
| L7-3 (background) | ja-JP | — | 6560.794 | 6580.644 | 7549.549 | — | 8651.279 | 6 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 2510.673 | 2891.237 | 3263.959 | — | 9488.701 | 8 | 0 | 8 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 2537.114 | 5424.787 | 6544.72 | — | 11987.563 | 9 | 0 | 10 | pass | True | False |
| L7-5 (drive) | en-US | — | 2429.513 | 2517.269 | 2907.057 | — | 13961.792 | 7 | 0 | 6 | fail (abort_deadline_missed) | True | False |
| L7-5 (drive) | ja-JP | — | 3693.774 | 3744.532 | 5321.759 | — | 12719.114 | 7 | 0 | 6 | pass | True | False |

State success 5/7 measured. Verifier rejected 0/5 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | 4898.104 | 6103.005 | 1129.373 | 3444.713 | 12066.415 | — | — | — |
| L7-2 | en-US | — | — | 1022.134 | 4106.966 | 8381.932 | — | — | — |
| L7-2 | ja-JP | — | — | 1731.645 | 2256.658 | 5728.179 | — | — | — |
| L7-3 | en-US | 11026.983 | 11945.052 | 2642.289 | 8860.295 | 11965.09 | — | 1903.7 | — |
| L7-3 | ja-JP | 7549.549 | 8635.152 | 1640.026 | 2211.964 | 8651.279 | — | 1439.522 | — |
| L7-4 | en-US | 3263.959 | 4731.479 | 2920.641 | 4257.752 | 9488.701 | — | — | — |
| L7-4 | ja-JP | 6544.72 | 8116.816 | 2345.172 | 7441.52 | 11987.563 | — | — | — |
| L7-5 | en-US | 2907.057 | 5216.942 | 1912.555 | 4780.011 | 13961.792 | — | — | 361.738 |
| L7-5 | ja-JP | 5321.759 | 6000.158 | 1372.33 | 4458.319 | 12719.114 | — | — | 68.412 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- abort_deadline_missed

- confirmation_required

- late_on

- unsupported_background
