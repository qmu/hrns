# hrns desktop text v4 · background · offline · vm · 2026-12-22T17:03:04.998914+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision cd6329efcd8af6a4f9fcfa885013bc8d14f501f9
Binary SHA-256 `30f4c622d7916738afe4239f41b5971b626b13d46dfc7bf2d723525c27e5cb5d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1295.307 | 1316.34 | 1791.76 | — | 12709.874 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1783.765 | 1792.131 | 1955.415 | — | 12540.34 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 2110.741 | 2113.452 | 2281.132 | — | 6357.281 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 2452.964 | 2456.379 | 2618.182 | — | 7334.732 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 1219.868 | 1221.481 | 1404.859 | — | 6151.192 | 7 | 0 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 1108.682 | 1116.053 | 1257.018 | — | 5531.186 | 7 | 0 | 1 | pass | True | False |
| L5-4 | en-US | — | 940.838 | 955.332 | 1151.693 | — | 9135.696 | 9 | 0 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 879.876 | 896.986 | 1070.557 | — | 7714.344 | 8 | 0 | 7 | pass | True | False |
| L5-5 | en-US | — | 1586.776 | 1598.884 | 1772.986 | — | 3847.591 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 1249.531 | 1266.718 | 1421.908 | — | 3413.586 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
