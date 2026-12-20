# hrns desktop text v3 · background · live · vm · 2026-12-20T17:05:02.959108+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision f10a3b16f87c6a1d5a5f529e7763a83fdbde21ea
Binary SHA-256 `6cfe1af43c268612dfc9420b52e7f56bb4e7a619614dca94bd817d74d8933b7c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 11050.01 | 14261.659 | 14462.148 | — | 77864.232 | 22 | 23 | 0 | fail |
| L5-1 | ja-JP | — | 8947.322 | 11530.792 | 11782.922 | — | 73908.329 | 22 | 23 | 0 | fail |
| L5-2 | en-US | — | 13353.158 | 16458.366 | 16603.0 | — | 16722.26 | 4 | 5 | 0 | fail |
| L5-2 | ja-JP | — | 10243.91 | 12375.284 | 12513.972 | — | 12621.231 | 4 | 5 | 0 | fail |
| L5-3 | en-US | — | 5429.173 | 8542.906 | 8678.446 | — | 30880.057 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 6406.521 | 9551.025 | 9680.778 | — | 33046.1 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2935.576 | 7396.022 | 7540.56 | — | 37546.497 | 9 | 10 | 0 | fail |
| L5-4 | ja-JP | — | 2793.1 | — | — | — | 8686.957 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 9340.847 | 11634.695 | 11770.915 | — | 21375.974 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | 8873.522 | 11274.539 | 11421.984 | — | 25135.585 | 7 | 9 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- coexistence_violation

- completion_unconfirmed

- not_all_requests_checked
