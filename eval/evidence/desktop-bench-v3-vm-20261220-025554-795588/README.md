# hrns desktop text v3 · background · live · vm · 2026-12-19T17:58:28.954353+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29cd2bc73f4cb713d33ec9d05dfd87f83e146440
Binary SHA-256 `443fc5d3e15f37e85117e5fe9692193e3bca36ff5fddc1db3c42dc4419c1f0ee`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 15409.92 | 25270.297 | 25419.985 | — | 69853.37 | 13 | 13 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 1091.867 | 1 | 1 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 1229.227 | 1 | 1 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 1151.864 | 1 | 1 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L5-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L5-4 | en-US | — | — | — | — | — | 759.627 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 644.947 | 1 | 0 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 838.711 | 1 | 1 | 0 | fail |
| L5-5 | ja-JP | — | — | — | — | — | 918.183 | 1 | 1 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait

- actor_failed

- not_all_requests_checked

- stopped_before_draft
