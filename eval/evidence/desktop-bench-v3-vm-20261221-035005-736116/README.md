# hrns desktop text v3 · background · live · vm · 2026-12-20T18:53:54.179528+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 58f1ef0691a07f35fcab8aab43622e2031cbf17a
Binary SHA-256 `240776441678ffdf26f81f81acbef725dd33460fe222549a0c4d9216c0a2b17f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 9142.087 | 11742.5 | 11904.975 | — | 66449.256 | 22 | 23 | 0 | fail |
| L5-1 | ja-JP | — | 6632.953 | 9148.141 | 9307.632 | — | 65501.358 | 22 | 23 | 0 | fail |
| L5-2 | en-US | — | 12112.177 | 15268.934 | 15408.497 | — | 15549.716 | 4 | 5 | 0 | fail |
| L5-2 | ja-JP | — | 9092.4 | 11902.745 | 12041.376 | — | 12227.466 | 4 | 5 | 0 | fail |
| L5-3 | en-US | — | 4700.644 | 7639.551 | 7777.122 | — | 31521.74 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 5585.946 | 9266.571 | 9399.214 | — | 32531.275 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2543.705 | 6847.86 | 7022.901 | — | 17722.121 | 3 | 4 | 0 | fail |
| L5-4 | ja-JP | — | 2772.864 | 5399.536 | 5575.053 | — | 11980.495 | 3 | 4 | 0 | fail |
| L5-5 | en-US | — | 8693.871 | 10737.603 | 10914.177 | — | 11125.61 | 3 | 5 | 0 | fail |
| L5-5 | ja-JP | — | 6303.803 | 8780.215 | 8943.214 | — | 9121.953 | 3 | 4 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- effect_not_observed

- not_all_requests_checked

- stopped_before_draft
