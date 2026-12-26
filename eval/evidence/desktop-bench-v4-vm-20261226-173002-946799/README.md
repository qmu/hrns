# hrns desktop text v4 · background + guide · offline · vm · 2026-12-26T08:30:42.578717+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0a0727729ffb2f38089095ebcaf2ea4c8c28f2b4
Binary SHA-256 `22b69abc5b9018131c632b3c13930bc08d53d8d804ec84b92bb0083be8bb968c`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 3300.156 | 3673.516 | 3980.774 | — | 6606.577 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 715.379 | 775.487 | 1011.248 | — | 3869.629 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 645.689 | 673.482 | 823.496 | — | 1780.849 | 2 | 0 | 0 | fail (native state or operation mismatch) | True | False |
| L6-2 (background) | ja-JP | — | 623.421 | 651.7 | 804.525 | — | 1621.896 | 2 | 0 | 0 | fail (native state or operation mismatch) | True | False |
| L6-3 (background) | en-US | — | 673.741 | 723.006 | 954.669 | — | 5719.396 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 534.753 | 578.087 | 814.247 | — | 4573.969 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 561.249 | 573.18 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 459.339 | 469.03 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 847.296 | — | — | — | 5168.219 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 700.026 | — | — | — | 4908.417 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | — | — |
| L6-2 | ja-JP | — | — |
| L6-5 | en-US | — | 312.112 |
| L6-5 | ja-JP | — | 268.642 |

- native state or operation mismatch
