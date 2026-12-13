# Evaluation-only source footprint counter

Build/test offline with a separate target directory, never the product target:

```sh
CARGO_BUILD_JOBS=2 cargo test --offline --manifest-path eval/source_footprint/Cargo.toml --target-dir "$HOME/Library/Caches/agent-worktrees/hrns/source-footprint/target"
CARGO_BUILD_JOBS=2 cargo build --offline --manifest-path eval/source_footprint/Cargo.toml --target-dir "$HOME/Library/Caches/agent-worktrees/hrns/source-footprint/target"
python3 eval/source_footprint/measure.py --counter "$HOME/Library/Caches/agent-worktrees/hrns/source-footprint/target/debug/hrns-source-footprint" --output /tmp/new-source-footprint.json
```

The output path must be new. Product src/lua/build.rs must match HEAD. The tool
parses Rust with pinned syn/proc-macro2; it never executes counted source. It counts
nonblank lines touched by lexical tokens, omitting ordinary comments and source
doc comments. String/data literals count as maintained code/data, including their
nonblank interior lines. Group delimiters count without treating the entire group
span as code, so comment-only lines inside blocks stay excluded.

Parsed items with #[test] or cfg certainly false when test=false are excluded from
the retained-token count. Unknown cfg stays included. Macros are not expanded;
test-only impl members/fields or generated code outside a recognized item are not
fully classified. Thus this is a conservative syntactic inventory, not exact
semantic production SLOC. Four dedicated test files have explicit parent-declaration
proofs; adding another tests.rs aborts until classification is reviewed. Build helper
files are separate; zero currently tracked build.rs files were in this inventory.

Lua physical/nonblank lines are reported separately, without pretending Rust token
lines and Lua nonblank lines are equivalent. No aggregate cross-language score.
Dependencies, generated code and feature configurations need separate inventories
before cross-harness comparisons. Evaluation dependencies live in this isolated
workspace and do not change hrns's Cargo dependencies or product runtime.

`monorepo.py` inventories a declared package closure from committed Git bytes,
without installing or executing the counted code. It follows runtime, optional
and peer workspace dependencies and reports external declarations separately.
Filename/path classifications and raw physical lines are scope preparation,
not a TypeScript/JavaScript counterpart of the Rust token counter. See the
[frozen Pi/OpenCode inventory](../evidence/declared-source-inventory-20261113/README.md)
for source/build version mismatches and remaining normalization gates.

```sh
python3 -m unittest eval.source_footprint.test_monorepo
python3 -m eval.source_footprint.monorepo --repo SOURCE_CHECKOUT --entry PACKAGE_NAME --output NEW_JSON
```


`monorepo.py --commit FULL_SHA` selects a fixed source commit without checking it
out. Manifests, tracked names and archive bytes all use that commit; omitting the
option retains HEAD behavior. Release labels alone do not prove build equivalence.
See the [version-aligned inventories](../evidence/matched-source-inventory-20261113/README.md)
for embedded-source correspondence and explicit remaining normalization gates.


`typescript.cjs` uses a pinned TypeScript5.9.3 parser supplied through
`HRNS_TS_PARSER`; it parses stdin JSONL text without importing source packages.
`typescript_inventory.py` verifies frozen inventory hashes against Git archive
bytes and reports partial coverage separately. Comments/JSDoc are excluded;
string/data interiors and inline tests remain. This aligns the all-token-line
convention, not Rust's separate non-test metric or semantic production SLOC.
See [qualification and source results](../evidence/typescript-source-counter-20261113/README.md).

`rust_inventory.py` follows internal runtime Cargo dependency paths from a fixed
Git revision without invoking Cargo; optional/platform edges are retained and
dev/build-only dependency bodies are excluded. `rust_archive_count.py` applies
the immutable syntax counter to hash-verified extracts, retains failed batches
and bounds unknown files by nonblank lines. Both clean their owned cache extracts.

`cloc_inventory.py` is an exploratory same-version lexical inventory, **not the
normalization oracle**: the [November15 qualification](../evidence/source-footprint-same-convention-20261115/README.md)
found comment-shaped multiline literal data undercounted by cloc1.96. Those failed
controls and raw counts remain. The report instead combines qualified Rust/TS
syntax counts with explicit lower/upper bounds for unknown Lua/C/JS files. A small
source footprint at these declared boundaries does not establish feature parity,
whole dependency size or a whole-product lightweightness ranking.
