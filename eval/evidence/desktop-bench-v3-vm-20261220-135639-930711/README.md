# hrns desktop text v3 · background · offline · vm · 2026-12-20T04:59:15.184977+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d098eeff92415228facad62244685c54a1a0f24f
Binary SHA-256 `debd063321790e3ababa0204fd40e6af868455fcf2426c2a26867404f9bae53e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1069.059 | 1080.245 | 1243.208 | — | 10897.613 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1419.013 | 1424.591 | 1567.778 | — | 10986.998 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1108.351 | 1110.64 | 1241.567 | — | 4237.023 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1118.318 | 1120.459 | 1252.101 | — | 4326.26 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 643.045 | 648.728 | 778.357 | — | 4606.193 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 561.694 | 567.908 | 700.489 | — | 4287.521 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 512.237 | 521.333 | 665.575 | — | 6991.275 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 440.506 | 449.278 | 596.938 | — | 5834.681 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 678.06 | 684.65 | 815.998 | — | 2624.152 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 631.482 | 638.416 | 772.56 | — | 2613.093 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
