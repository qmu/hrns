# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T01:09:34.198575+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4f9e044fd2450562b30f01b0c45822eefb0aadd7
Binary SHA-256 `0b7e1af7add09bb594a04800166963560f887c6527b9e27d368e2b7e69c5a88f`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1616.467 | 1624.126 | 2345.525 | — | 9887.334 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1029.815 | 1032.224 | 1211.179 | — | 9914.274 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 471.626 | 485.175 | 632.674 | 10278.943 | 10289.244 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 506.394 | 521.79 | 656.482 | 10295.311 | 10310.195 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9459.488 | 9469.787 | 9693.775 | — | 10456.28 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 7227.8 | 7236.686 | 7461.886 | — | 7930.447 | 8 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | — | — | — | — | 606.112 | 1 | 0 | 1 | fail (unsupported_pointer_target) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 527.151 | 1 | 0 | 1 | fail (unsupported_pointer_target) |
| L7-5 (drive) | en-US | — | 535.469 | — | — | — | 586.537 | 1 | 0 | 1 | fail (unsupported_pointer_target) |
| L7-5 (drive) | ja-JP | — | 472.076 | — | — | — | 529.618 | 1 | 0 | 1 | fail (unsupported_pointer_target) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2345.525 | 2905.023 | 857.585 | 911.532 | 9887.334 | — | — | — |
| L7-1 | ja-JP | 1211.179 | 1798.908 | 825.971 | 1113.957 | 9914.274 | — | — | — |
| L7-2 | en-US | -9396.092 | -8692.324 | 941.076 | 1138.988 | 10289.244 | 260.478 | — | — |
| L7-2 | ja-JP | -9396.603 | -8853.57 | 901.293 | 1127.707 | 10310.195 | 257.11 | — | — |
| L7-3 | en-US | 9693.775 | 10442.264 | 1095.984 | 1148.989 | 10456.28 | — | 590.756 | — |
| L7-3 | ja-JP | 7461.886 | 7919.562 | 1107.911 | 1160.557 | 7930.447 | — | 1342.474 | — |
| L7-4 | en-US | — | — | 224.581 | 224.581 | 606.112 | — | — | — |
| L7-4 | ja-JP | — | — | 197.99 | 197.99 | 527.151 | — | — | — |
| L7-5 | en-US | — | — | 239.15 | 239.15 | 586.537 | — | — | — |
| L7-5 | ja-JP | — | — | 252.24 | 252.24 | 529.618 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_pointer_target
