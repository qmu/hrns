# Source footprint update — 2026-11-15

hrns has the smallest measured candidate-source interval among the four open
implementations at the declared boundaries below. This is a **source-footprint
indicator**, not an overall lightweightness rank, equal-feature result or radar
score change. Product/runtime code was not changed by this measurement.

| Frozen source | Token-bearing nonblank lines | Parsed / selected | Remaining uncertainty |
| --- | ---: | ---: | --- |
| hrns00b152f1 |46,507–54,853|129/153|24Lua files bounded above by raw nonblank lines|
| Pi1.3.0 |107,828–108,359|545/548|3native C/header files bounded above|
| OpenCode2.2.6 |289,707|1,999/1,999|Recognized generated headers separated; no semantic build-reachability proof|
| Codex0.167.1 |975,782–976,417|3,222/3,224|2embedded skill sample scripts bounded above|
| Claude Code | unavailable | authored source unavailable | Installed bytes/RSS remain measurable separately |

The hrns upper bound remains below the other three lower bounds even after
adding all optional recipe/example source: at most57,331lines. Inline tests are
retained in this primary metric for all products; dedicated tests and recognized
generated/vendor files are separate. External dependency bodies, other asset
extensions and expanded macros are outside the selected scopes. Physical lines
remain formatting-sensitive. Different feature sets/package boundaries limit
interpretation; this does not establish semantic maintained production SLOC.

The attempt to use one cloc version across languages failed independent literal
examples: comment-shaped text inside Lua/Rust/TS multiline strings was undercounted.
Those exploratory results are retained and excluded from the interval calculation.
Qualified Rust/TS syntax counts plus conservative unknown-language bounds avoid
treating missing coverage as zero or claiming false precision.

[Full evidence, exact commits, file hashes and derivation](../../../eval/evidence/source-footprint-same-convention-20261115/README.md).
Fifteen source/closure tests and one bounds test pass; no model calls, dependency
installation, research checkout changes or product edits. The next lightweightness
gate is accepted-work and whole-topology dependency/startup/RSS evidence; source
count alone does not close the nine-axis goal.
