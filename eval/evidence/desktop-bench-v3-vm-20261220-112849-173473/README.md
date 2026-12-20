# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T02:31:26.953076+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 8411b3811a85be6fe10f62ba24393f3b9a9419c1
Binary SHA-256 `d4697cf18706e63e6b2fe87e67f5e6564f3f3c883d9326240bab943b50533a2a`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1640.995 | 1647.784 | 2336.585 | — | 9843.636 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1874.991 | 1876.975 | 2020.693 | — | 9245.042 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 581.72 | 596.935 | 738.095 | 10290.648 | 10304.054 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 489.449 | 505.402 | 639.873 | 10283.73 | 10296.852 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9401.165 | 9410.237 | 9635.266 | — | 10393.454 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 7149.747 | 7158.695 | 7383.407 | — | 7851.475 | 8 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_drive) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_drive) |
| L7-5 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_drive) |
| L7-5 (drive) | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_drive) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2336.585 | 2941.146 | 831.885 | 912.466 | 9843.636 | — | — | — |
| L7-1 | ja-JP | 2020.693 | 2553.085 | 809.835 | 886.97 | 9245.042 | — | — | — |
| L7-2 | en-US | -9271.89 | -8719.118 | 965.058 | 1157.614 | 10304.054 | 294.069 | — | — |
| L7-2 | ja-JP | -9406.098 | -8872.03 | 875.834 | 1124.585 | 10296.852 | 250.881 | — | — |
| L7-3 | en-US | 9635.266 | 10382.997 | 1094.388 | 1168.966 | 10393.454 | — | 528.847 | — |
| L7-3 | ja-JP | 7383.407 | 7840.825 | 1097.949 | 1165.746 | 7851.475 | — | 1279.916 | — |
| L7-4 | en-US | — | — | — | — | — | — | — | — |
| L7-4 | ja-JP | — | — | — | — | — | — | — | — |
| L7-5 | en-US | — | — | — | — | — | — | — | — |
| L7-5 | ja-JP | — | — | — | — | — | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_drive
