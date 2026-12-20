# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T16:01:34.877396+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 88c72956e9009a5f5c160bac6a52b51beb26dc29
Binary SHA-256 `090d3fbd6f23825eb38693721419b7c6a0b5cb313f856263f17d245cb6531f4d`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 14867.649 | — | — | — | 15390.935 | 4 | 5 | 0 | fail (confirmation_required) |
| L7-1 (background) | ja-JP | — | 19181.234 | — | — | — | 19526.11 | 4 | 5 | 0 | fail (confirmation_required) |
| L7-2 (background) | en-US | — | 1070.588 | — | — | — | 1417.994 | 1 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 2221.764 | — | — | — | 2565.338 | 1 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 1169.348 | 1829.235 | 2057.538 | — | 5716.163 | 3 | 2 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 1061.855 | 1743.429 | 1969.596 | — | 5936.223 | 3 | 2 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | — | — | — | — | 5446.865 | 1 | 1 | 1 | fail (actor_stopped) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 6973.377 | 1 | 1 | 1 | fail (actor_stopped) |
| L7-5 (drive) | en-US | — | 5267.02 | — | — | — | 5574.705 | 1 | 2 | 1 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 5962.656 | — | — | — | 6363.741 | 1 | 2 | 1 | fail (confirmation_required) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 3142.885 | 4505.959 | 15390.935 | — | — | — |
| L7-1 | ja-JP | — | — | 3855.198 | 7231.62 | 19526.11 | — | — | — |
| L7-2 | en-US | — | — | 935.709 | 935.709 | 1417.994 | — | — | — |
| L7-2 | ja-JP | — | — | 2015.138 | 2015.138 | 2565.338 | — | — | — |
| L7-3 | en-US | 2057.538 | 2998.907 | 2295.724 | 2629.063 | 5716.163 | — | — | — |
| L7-3 | ja-JP | 1969.596 | — | 2377.146 | 2973.972 | 5936.223 | — | -4148.772 | — |
| L7-4 | en-US | — | — | 4964.05 | 4964.05 | 5446.865 | — | — | — |
| L7-4 | ja-JP | — | — | 6408.947 | 6408.947 | 6973.377 | — | — | — |
| L7-5 | en-US | — | — | 4976.984 | 4976.984 | 5574.705 | — | — | — |
| L7-5 | ja-JP | — | — | 5337.552 | 5337.552 | 6363.741 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_stopped

- confirmation_required

- early_on

- unsupported_streaming_text
