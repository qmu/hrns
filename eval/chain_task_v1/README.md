# Step chain

Implement a stack interpreter in the dependency-free Rust 2024 library in
`src/lib.rs`. Keep the public entry point `pub fn run(input: &str) -> String`.
You may split the implementation into Rust modules beneath `src/`.

Implement Stage 1 below and run `./next` from this directory. A successful check
prints the next stage's specification. Implement it and repeat until `./next`
prints DONE. Failed checks leave you on the current stage. Keep using the same
source tree as rules accumulate, and apply revisions when their stage introduces
them. The progress file `.stage` is managed by the script. Do not edit `./next`,
`tests/`, `Cargo.toml`, or this README.

Stage 01/30: PUSH and the interpreter loop

Implement pub fn run(input: &str) -> String. Each call starts with an empty stack. Split input at literal LF, trim ASCII whitespace (space, tab, LF, CR, form feed) from each line, and ignore blank lines. Commands are uppercase and their arguments are separated by ASCII whitespace. PUSH takes one decimal integer with optional minus, no plus sign, and optional leading zeroes. Both endpoints of [-1000000000, 1000000000] are valid. A malformed integer or wrong argument count gives ARG, a syntactically valid integer outside the bounds gives RANGE, and an unknown command gives OP. For each error append ERR CODE and LF and leave state untouched, then continue. Finish with STACK followed by one space and a bracketed list of values from bottom to top, separated by comma-space, then LF. Empty input therefore returns "STACK []\n". All later commands share this loop, value range, and error reporting unless a later stage explicitly revises a rule.

Examples (quoted strings show the exact input and output):
  "PUSH 7\nPUSH -3" => "STACK [7, -3]\n"
  "  PUSH\t00012 \r\n\n PUSH -0" => "STACK [12, 0]\n"
  "PUSH +2\nPUSH 1000000001\npush 2\nPUSH 9" => "ERR ARG\nERR RANGE\nERR OP\nSTACK [9]\n"
