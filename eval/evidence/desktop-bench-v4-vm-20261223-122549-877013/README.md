# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T03:26:20.240518+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1335.649 | 1343.639 | 1525.52 | — | 9560.586 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1166.936 | 1167.564 | 1333.241 | — | 10221.418 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 589.265 | 627.785 | 828.46 | 10357.307 | 10369.888 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 517.226 | 557.301 | 703.055 | 10315.33 | 10326.962 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9290.001 | 9311.684 | 9646.16 | — | 10286.315 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6225.864 | 6246.984 | 6643.598 | — | 7264.02 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 770.974 | 854.234 | 1071.261 | — | 4481.397 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 804.405 | 885.93 | 1104.917 | — | 4599.148 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 594.21 | 627.221 | 824.115 | — | 5485.444 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 551.751 | 604.019 | 771.748 | — | 5735.83 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1525.52 | 2100.921 | 908.404 | 958.485 | 9560.586 | — | — | — |
| L7-1 | ja-JP | 1333.241 | 1888.445 | 948.292 | 1080.853 | 10221.418 | — | — | — |
| L7-2 | en-US | -9194.267 | -6852.865 | 2884.497 | 3981.715 | 10369.888 | 347.161 | — | — |
| L7-2 | ja-JP | -9305.165 | -6870.786 | 2866.164 | 3974.767 | 10326.962 | 318.742 | — | — |
| L7-3 | en-US | 9646.16 | 10271.019 | 1087.855 | 8888.09 | 10286.315 | — | 537.091 | — |
| L7-3 | ja-JP | 6643.598 | 7247.114 | 1110.286 | 5784.695 | 7264.02 | — | 534.734 | — |
| L7-4 | en-US | 1071.261 | 1892.074 | 1298.284 | 1472.404 | 4481.397 | — | — | — |
| L7-4 | ja-JP | 1104.917 | 1927.376 | 1445.427 | 1484.667 | 4599.148 | — | — | — |
| L7-5 | en-US | 824.115 | 1340.084 | 955.271 | 979.507 | 5485.444 | — | — | 52.332 |
| L7-5 | ja-JP | 771.748 | 1301.513 | 973.847 | 1071.814 | 5735.83 | — | — | 74.441 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
