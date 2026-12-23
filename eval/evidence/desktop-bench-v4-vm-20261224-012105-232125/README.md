# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T16:21:34.302734+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1305.251 | 1313.065 | 1486.182 | — | 6096.057 | 9 | 0 | 2 | fail (no unique visible target app) | False | False |
| L7-1 (background) | ja-JP | — | 1982.532 | 1984.833 | 2162.331 | — | 10565.324 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 547.788 | 588.433 | 732.848 | 10384.803 | 10397.135 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 548.907 | 591.36 | 733.898 | 10368.368 | 10388.807 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9246.344 | 9259.317 | 9559.138 | — | 10186.343 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6216.426 | 6230.225 | 6541.618 | — | 7004.539 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 710.048 | 775.24 | 979.137 | — | 4203.093 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 529.458 | 613.575 | 819.059 | — | 3801.359 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 527.059 | 558.728 | 793.5 | — | 5224.177 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 553.099 | 600.848 | 759.694 | — | 5431.764 | 7 | 0 | 6 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1486.182 | 2042.953 | 907.949 | 977.71 | 6096.057 | — | — | — |
| L7-1 | ja-JP | 2162.331 | 2693.175 | 873.311 | 1040.017 | 10565.324 | — | — | — |
| L7-2 | en-US | -9296.542 | -6785.771 | 2954.412 | 3910.72 | 10397.135 | 367.745 | — | — |
| L7-2 | ja-JP | -9296.313 | -6874.504 | 2863.531 | 3954.805 | 10388.807 | 358.596 | — | — |
| L7-3 | en-US | 9559.138 | 10172.618 | 995.837 | 8877.665 | 10186.343 | — | 449.617 | — |
| L7-3 | ja-JP | 6541.618 | 6991.089 | 856.21 | 5802.28 | 7004.539 | — | 434.541 | — |
| L7-4 | en-US | 979.137 | 1907.726 | 1348.722 | 1541.16 | 4203.093 | — | — | — |
| L7-4 | ja-JP | 819.059 | 1731.401 | 1131.346 | 1450.858 | 3801.359 | — | — | — |
| L7-5 | en-US | 793.5 | 1326.237 | 780.005 | 1033.537 | 5224.177 | — | — | 70.606 |
| L7-5 | ja-JP | 759.694 | 1271.193 | 937.549 | 973.815 | 5431.764 | — | — | 70.219 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- no unique visible target app
