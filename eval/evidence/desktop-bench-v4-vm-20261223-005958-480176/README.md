# hrns desktop text v4 · background + guide · offline · vm · 2026-12-22T16:00:50.401740+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 87ab89da8f7e3d2ae3a5319809204947dc45874d
Binary SHA-256 `c8245a48d269ae6d29cd1011aefe60008b53edc050d50407ad4d4500a34c2a0e`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1790.122 | 2053.239 | 2399.194 | — | 6193.002 | 7 | 0 | 6 | fail (native state or operation mismatch) | True | False |
| L6-1 (background) | ja-JP | — | 852.165 | 1134.104 | 2299.578 | — | 5164.247 | 8 | 0 | 6 | fail (native state or operation mismatch) | True | False |
| L6-2 (background) | en-US | — | 933.382 | 963.172 | 1197.627 | — | 2283.581 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 852.892 | 882.086 | 1057.91 | — | 2381.274 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 2756.755 | 2862.564 | 3259.664 | — | 21736.473 | 11 | 0 | 4 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1185.317 | 1312.856 | 1540.198 | — | 7472.7 | 9 | 0 | 4 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 1171.833 | 1259.869 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 1201.425 | 1284.385 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 1541.898 | — | — | — | 6949.264 | 3 | 0 | 0 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 1925.172 | — | — | — | 6509.471 | 3 | 0 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 81.793 | — |
| L6-2 | ja-JP | 182.307 | — |
| L6-5 | en-US | — | 594.029 |
| L6-5 | ja-JP | — | 447.507 |

- native state or operation mismatch
