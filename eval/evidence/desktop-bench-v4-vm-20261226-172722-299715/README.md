# hrns desktop text v4 · background · offline · vm · 2026-12-26T08:28:10.476402+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0a0727729ffb2f38089095ebcaf2ea4c8c28f2b4
Binary SHA-256 `22b69abc5b9018131c632b3c13930bc08d53d8d804ec84b92bb0083be8bb968c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3743.109 | 3754.85 | 4581.352 | — | 17261.663 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1040.26 | 1040.809 | 1238.817 | — | 12728.344 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1225.286 | 1227.42 | 1406.898 | — | 5593.561 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1695.359 | 1698.002 | 1852.391 | — | 5888.634 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 971.73 | 972.559 | 1112.648 | — | 5577.348 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 979.692 | 985.111 | 1126.421 | — | 5382.29 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 746.972 | 813.024 | 962.91 | — | 8637.684 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 692.021 | 723.289 | 879.509 | — | 7057.784 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 1009.53 | 1014.831 | 1159.643 | — | 2731.255 | 4 | 1 | 1 | fail | True | False |
| L5-5 | ja-JP | — | 897.005 | 901.98 | 1044.728 | — | 2851.645 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_background
