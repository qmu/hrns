# hrns desktop text v4 · background + guide · offline · vm · 2026-12-24T08:36:59.449907+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 2499.543 | 2639.137 | 2885.209 | — | 5181.215 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 530.842 | 595.45 | 841.128 | — | 3299.364 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 659.98 | 680.876 | 842.624 | — | 1730.29 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 637.576 | 657.07 | 796.256 | — | 1599.896 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 808.445 | 906.44 | 1140.473 | — | 6019.241 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 590.464 | 770.507 | 1000.924 | — | 4777.798 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 500.126 | 511.566 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 488.575 | 503.955 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 860.007 | — | — | — | 5241.492 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 760.702 | — | — | — | 5093.557 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 89.798 | — |
| L6-2 | ja-JP | 66.226 | — |
| L6-5 | en-US | — | 298.826 |
| L6-5 | ja-JP | — | 312.335 |
