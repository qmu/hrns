"""Authoring source for the disclosures and stage-specific input families."""

import json
import random

SPECS = [
    ("PUSH and the interpreter loop",
     "Implement pub fn run(input: &str) -> String. Each call starts with an empty stack. "
     "Split input at literal LF, trim ASCII whitespace (space, tab, LF, CR, form feed) "
     "from each line, and ignore blank lines. Commands are uppercase and their arguments "
     "are separated by ASCII whitespace. PUSH takes one decimal integer with optional "
     "minus, no plus sign, and optional leading zeroes. Both endpoints of "
     "[-1000000000, 1000000000] are valid. A malformed integer or wrong argument count "
     "gives ARG, a syntactically valid integer outside the bounds gives RANGE, and an "
     "unknown command gives OP. For each error append ERR CODE and LF and leave state "
     "untouched, then continue. Finish with STACK followed by one space and a bracketed "
     "list of values from bottom to top, separated by comma-space, then LF. Empty input "
     "therefore returns \"STACK []\\n\". All later commands share this loop, value range, "
     "and error reporting unless a later stage explicitly revises a rule.",
     ("PUSH 7|PUSH -3", "  PUSH\t00012 \r|| PUSH -0", "PUSH +2|PUSH 1000000001|push 2|PUSH 9")),
    ("DUP",
     "Add DUP with zero arguments. Copy the current top of the stack and append the copy. "
     "Both the original and the new copy remain available to subsequent commands. The "
     "previous top may be zero, negative, or at either numeric bound. If the stack is "
     "empty, return EMPTY. The common zero-argument check takes precedence over EMPTY "
     "when there are unexpected words on the line.",
     ("PUSH -4|DUP", "PUSH 2|PUSH 3|DUP|DUP", "DUP|PUSH 8|DUP extra")),
    ("SWAP",
     "Add SWAP with zero arguments. Exchange the top two entries of the stack while "
     "keeping all earlier entries in their original positions. The stack length stays "
     "the same even when the two entries have equal values. Fewer than two entries "
     "gives EMPTY without removing an available entry. Repeated swaps reverse each "
     "other and interact with DUP using the new top.",
     ("PUSH 3|PUSH -1|SWAP", "PUSH 10|PUSH 11|PUSH 12|SWAP|DUP", "PUSH 9|SWAP")),
    ("DROP",
     "Add DROP with zero arguments. Discard the top entry without emitting a line of "
     "output for the removed value. Each DROP removes exactly one entry, even if "
     "several adjacent entries are equal. With an empty stack it gives EMPTY. After "
     "a successful DROP, subsequent commands address the new top, if any.",
     ("PUSH 10|DUP|DROP", "PUSH -1|PUSH 0|DROP|DUP", "PUSH 7|DROP|DROP")),
    ("ADD",
     "Add ADD with zero arguments. Replace the top two entries with their sum. Use "
     "the same bounded integers as PUSH, including both endpoints. A sum beyond the "
     "range gives RANGE and preserves both operands in order. A stack with fewer than "
     "two entries gives EMPTY. Perform the range check before committing the change, "
     "so a subsequent command can still use both operands after an error.",
     ("PUSH 11|PUSH -3|ADD", "PUSH 8|PUSH 999999999|PUSH 1|ADD", "PUSH 1000000000|PUSH 1|ADD|DROP")),
    ("SUB",
     "Add SUB with zero arguments. The penultimate entry is the left operand and the "
     "top entry is the right operand. Replace the pair with left minus right, leaving "
     "any prefix of the stack in place. As with ADD, fewer than two entries gives EMPTY "
     "and a result outside the inclusive range gives RANGE without mutation.",
     ("PUSH 4|PUSH 10|SUB", "PUSH 99|PUSH -6|PUSH -8|SUB", "PUSH -1000000000|PUSH 1|SUB")),
    ("MUL",
     "Add MUL with zero arguments. Replace the top two entries with their product. "
     "Compute the product in a type wide enough to hold intermediate values before "
     "checking the stack's numeric range. A product exactly at either endpoint is "
     "valid. RANGE and EMPTY follow the same validation and state rules as ADD.",
     ("PUSH -12|PUSH 5|MUL", "PUSH -500000000|PUSH 2|MUL", "PUSH 1000000000|DUP|MUL")),
    ("DIV",
     "Add DIV with zero arguments. Divide the penultimate entry by the top entry, "
     "replacing the pair with the integer quotient rounded toward zero. The same "
     "operand order as SUB applies. With two operands and a zero divisor give ZERO, "
     "preserving both operands. With fewer than two operands give EMPTY, even when "
     "the one available entry is zero.",
     ("PUSH 7|PUSH 3|DIV", "PUSH -7|PUSH 3|DIV", "PUSH 21|PUSH 0|DIV|DROP")),
    ("REM",
     "Add REM with zero arguments. Replace the top pair with the remainder of "
     "dividing the penultimate by the top. Compute it as dividend minus divisor "
     "times the quotient truncated toward zero. Thus a nonzero remainder has the "
     "sign of the dividend, independently of the sign of the divisor. ZERO and EMPTY "
     "have the same conditions and effects as in DIV.",
     ("PUSH -7|PUSH 3|REM", "PUSH 7|PUSH -3|REM", "PUSH 9|PUSH 0|REM|SWAP")),
    ("NEG",
     "Add NEG with zero arguments. Replace the top with its additive inverse, "
     "preserving all other entries. The value zero remains zero, and the symmetric "
     "range makes both endpoints safe to negate. EMPTY applies when there is no "
     "value. Applying NEG twice restores the original stack.",
     ("PUSH 1000000000|NEG", "PUSH 13|PUSH 0|NEG", "NEG|PUSH -4|NEG|DUP")),
    ("ABS",
     "Add ABS with zero arguments. Replace the top with its absolute value without "
     "changing the depth. Negative entries become positive, while zero and positive "
     "entries retain their value. Since the stack has a symmetric value range, ABS "
     "never gives RANGE. It gives EMPTY when no top entry exists.",
     ("PUSH -1000000000|ABS", "PUSH -7|PUSH 5|ABS", "ABS|PUSH 0|ABS")),
    ("MIN",
     "Add MIN with zero arguments. Choose the smaller of the two top entries by "
     "signed numeric comparison and replace both with one copy of that value. Equal "
     "operands still collapse to a single entry. The prefix below the operands "
     "stays in order, and EMPTY applies to fewer than two entries.",
     ("PUSH -7|PUSH 3|MIN", "PUSH 9|PUSH 12|PUSH 12|MIN", "PUSH 8|MIN|DUP")),
    ("MAX",
     "Add MAX with zero arguments. Replace the top two entries with their greater "
     "value under signed numeric comparison. Equal operands collapse to one entry. "
     "The prefix stays in order. Treat a pair of negative operands using their "
     "signed order, so the value closer to zero is the larger one. Fewer than two "
     "entries gives EMPTY.",
     ("PUSH -7|PUSH -3|MAX", "PUSH 5|PUSH -8|MAX|DUP", "PUSH 5|PUSH 5|MAX")),
    ("OVER",
     "Add OVER with zero arguments. Copy the penultimate entry and append it as the "
     "new top, retaining both source entries in their original order. This command "
     "requires two entries even though it copies only one. After an OVER the next "
     "OVER addresses the penultimate of the updated stack, which was the old top.",
     ("PUSH 7|PUSH 3|OVER", "PUSH 1|PUSH 2|PUSH 3|OVER|OVER", "PUSH -8|OVER|DUP")),
    ("ROT",
     "Add ROT with zero arguments. Rotate the top three entries from [a, b, c] to "
     "[b, c, a], where c was the top. Preserve the prefix below those three and "
     "preserve the stack length. Three consecutive rotations restore the same "
     "order. Fewer than three entries gives EMPTY.",
     ("PUSH 7|PUSH 3|PUSH 9|ROT", "PUSH 1|PUSH 2|PUSH 3|PUSH 4|ROT|SWAP", "PUSH 2|DUP|ROT")),
    ("DEPTH",
     "Add DEPTH with zero arguments. Count the entries before this command, then "
     "push that count as a new integer. Do not consume any entries. An empty stack "
     "has depth zero, and consecutive DEPTH commands see the entries added by "
     "previous ones. If the count ever exceeds the stack value range give RANGE.",
     ("DEPTH|DEPTH|DEPTH", "PUSH 7|DUP|DEPTH", "PUSH 1|PUSH 2|DROP|DEPTH")),
    ("CLEAR",
     "Add CLEAR with zero arguments. Remove all stack entries at once. It succeeds "
     "on an empty stack too. The next command sees an empty stack, and any response "
     "lines already emitted by this call to run remain in the output. Like other "
     "commands, CLEAR rejects unexpected arguments before changing state.",
     ("PUSH 3|PUSH 5|CLEAR|DEPTH", "CLEAR|CLEAR|PUSH -9", "PUSH 4|CLEAR now|DUP")),
    ("SAVE",
     "Introduce a per-run mapping from names to integer values and add SAVE name. "
     "A name contains 1 through 16 ASCII characters, starts with a lowercase letter "
     "and thereafter contains only lowercase letters or digits. A malformed name "
     "gives ARG before any stack check. SAVE pops the top value and assigns it to the "
     "name, replacing any previous value. An empty stack gives EMPTY and leaves the "
     "mapping unchanged. CLEAR only clears the stack.",
     ("PUSH 3|PUSH 5|SAVE x", "PUSH 4|SAVE a1|PUSH 7|SAVE a1|DEPTH", "SAVE x|PUSH 8|SAVE Bad")),
    ("LOAD",
     "Add LOAD name. Apply the name grammar from SAVE. A valid name present in the "
     "mapping pushes a copy of the saved integer. Loading does not delete the entry "
     "or change earlier stack values, and several loads of one name may succeed. "
     "A valid absent name gives MISSING. A name saved before CLEAR remains loadable.",
     ("PUSH 9|SAVE x|LOAD x|LOAD x", "PUSH -2|SAVE x|PUSH 5|CLEAR|LOAD x", "LOAD a|LOAD A")),
    ("FORGET",
     "Add FORGET name. Delete the named entry from the mapping, leaving the stack "
     "intact, including any values loaded or otherwise copied from that entry. A "
     "valid absent name gives MISSING, and malformed names give ARG as in SAVE. "
     "A later SAVE may reuse a name that has been forgotten.",
     ("PUSH 5|SAVE x|LOAD x|FORGET x", "PUSH 3|SAVE x|FORGET x|LOAD x", "PUSH 1|SAVE x|FORGET x|PUSH 7|SAVE x|LOAD x")),
    ("HAS",
     "Add HAS name. Push the integer 1 if the given valid name is present in the "
     "mapping, or 0 if absent. HAS never consumes a value or mutates the mapping. "
     "A valid absent name is ordinary data for HAS, while a malformed name still "
     "gives ARG. A present entry whose saved value is zero still produces 1.",
     ("HAS x|PUSH 0|SAVE x|HAS x", "PUSH -9|SAVE a1|HAS a1|FORGET a1|HAS a1", "PUSH 6|HAS Upper")),
    ("TOTAL",
     "Add TOTAL with zero arguments. Sum all current stack entries and push the "
     "sum, preserving every original entry and its order. The sum of an empty "
     "stack is zero. Check the range on the final sum, after all positive and "
     "negative terms have been included, so an intermediate partial sum may exceed "
     "the range. An out-of-range final sum gives RANGE without changing the stack.",
     ("TOTAL|TOTAL", "PUSH 1000000000|DUP|PUSH -1000000000|TOTAL", "PUSH 1000000000|DUP|TOTAL")),
    ("COUNT",
     "Add COUNT value with one bounded integer argument using the PUSH grammar. "
     "Count all current stack entries equal to the parsed integer and append the "
     "count, preserving the original entries. The count does not include itself or "
     "look in the saved mapping. A target with no matches produces zero. As with "
     "DEPTH, a count outside the value range would give RANGE.",
     ("COUNT 7", "PUSH 5|PUSH 8|DUP|COUNT 008", "PUSH -1|SAVE a|PUSH 4|COUNT -1")),
    ("CLAMP",
     "Add CLAMP low high with two bounded integer arguments. Parse low first, then "
     "high. If low exceeds high, give ARG before checking the stack. Otherwise "
     "replace the top with low when it is smaller than low, with high when it is "
     "larger than high, or keep it when it falls within the inclusive interval. "
     "Equal bounds are allowed. An empty stack with valid bounds gives EMPTY.",
     ("PUSH -9|CLAMP -4 8", "PUSH 25|PUSH 19|CLAMP -1 10", "CLAMP 9 2|PUSH 8|CLAMP 7 7")),
    ("SAY",
     "Add SAY with a text payload, which may be empty. After normal per-line "
     "trimming, discard all separator whitespace between SAY and the payload. "
     "Preserve spaces and tabs inside the payload. Emit SAY followed by a space, "
     "the payload verbatim, and LF. SAY does not use normal argument counting "
     "and leaves both stack and mapping untouched. Its output goes in the same "
     "stream as errors, in execution order before the final STACK line.",
     ("SAY hello   world|PUSH 9", "SAY\t日本語  café|SAY", r"SAY one\ttwo|SAY done")),
    ("DIV rounds down",
     "Revise DIV alone. The quotient is now rounded down to the nearest integer "
     "toward negative infinity. If the exact quotient is negative and fractional, "
     "subtract one from the quotient truncated toward zero; exact quotients and "
     "nonnegative quotients are unchanged. Preserve operand order and the ZERO "
     "and EMPTY errors. REM still uses its original truncating quotient and may "
     "therefore differ from dividend minus divisor times the new DIV result.",
     ("PUSH -7|PUSH 3|DIV", "PUSH 7|PUSH -3|DIV|PUSH 7|PUSH -3|REM", "PUSH -6|PUSH 3|DIV")),
    ("SAY escape sequences",
     r"Revise the SAY payload. Decode a backslash followed by n to LF, a backslash "
     r"followed by t to tab, and a pair of backslashes to one backslash. Process "
     r"left to right in a single pass. Any other escaped character or a trailing "
     r"unpaired backslash gives ARG and emits no partial SAY response. Escape "
     r"decoding happens after separator and line trimming. Keep the terminating "
     r"LF on every successful SAY response, even if the decoded payload already ends in LF.",
     (r"SAY left\nright\tend", r"SAY \\n|SAY café", "SAY good\\q|SAY tail\\|SAY ok")),
    ("Physical line numbers in errors",
     "Revise every error response to ERR followed by a space, the one-based "
     "physical input line number, a space, the existing error code, and LF. Count "
     "lines by LF separators from the original input, including blank lines and "
     "lines that succeed silently. A CR trimmed from the end of a line does not "
     "add a line. Newlines emitted by SAY do not affect input numbering. Preserve "
     "the error codes, atomicity, and continuation behavior.",
     ("|PUSH x|PUSH 2|DROP|DROP", "PUSH 8\r||LOAD ghost|SAY ok", r"SAY a\nb|CLAMP 3 2|push 9")),
    ("Whole-line comments",
     "Skip any physical line that begins with # after the usual ASCII trimming. "
     "Treat it like a blank line: no output or state change, but count it for error "
     "line numbers. This change only applies when # is the first non-whitespace "
     "character. The # inside SAY data is literal, and an extra word beginning "
     "with # still counts as an argument on other commands.",
     ("  # PUSH 90|PUSH 8|# end", r"# first|SAY # data|PUSH 9 # extra", "PUSH 7|\t# skip\r||ROT")),
    ("ROLL",
     "Add ROLL index with one bounded integer argument. Interpret index as a "
     "zero-based distance from the top. Move that existing entry to the top and "
     "leave the relative order of all other entries unchanged. In particular, "
     "ROLL 0 requires a top but leaves a nonempty stack unchanged. A negative index "
     "gives ARG after numeric parsing. An index at least as large as the stack "
     "length gives EMPTY. A syntactically valid integer beyond the numeric range "
     "still gives RANGE before the index check.",
     ("PUSH 4|PUSH 8|PUSH 12|ROLL 2", "PUSH 7|PUSH 8|PUSH 9|ROLL 1|ROLL 0", "ROLL 0|PUSH 5|ROLL -1|ROLL 1")),
]


def disclosure(stage, run):
    title, rules, examples = SPECS[stage - 1]
    lines = [f"Stage {stage:02d}/30: {title}", "", rules, "",
             "Examples (quoted strings show the exact input and output):"]
    for example in examples:
        source = example.replace("|", "\n")
        quote = lambda text: json.dumps(text, ensure_ascii=False)
        lines.append(f"  {quote(source)} => {quote(run(source, revision=stage))}")
    return "\n".join(lines) + "\n"


def inputs(stage, *, public):
    # Distinct populations also make the public transcripts independent of the hidden grade.
    rng = random.Random((10_000 if public else 20_000) + stage)
    for index in range(16 if public else 12):
        a, b, c, d = rng.sample(range(101, 9999), 4)
        a *= -1 if index % 2 else 1
        b *= -1 if index % 3 else 1
        value = a if index % 2 else b
        key = f"slot{c}"
        prefix = f"PUSH {a}|PUSH {b}|PUSH {c}|PUSH {d}"
        bodies = [
            f"  PUSH\t-000{d} \r||PUSH {'-' if index % 2 else ''}1000000000",
            "DUP|DUP",
            "SWAP|DUP",
            "SWAP|DROP|DUP",
            "ADD|DUP",
            "SUB|SWAP",
            f"PUSH {index - 8}|MUL",
            f"PUSH {b * (index - 8)}|PUSH {b}|DIV|ADD",
            f"PUSH {-c if index % 2 else c}|PUSH {-7 if index % 3 else 7}|REM|DUP",
            "SWAP|NEG|DUP",
            "DROP|DROP|PUSH -" + str(c) + "|ABS|DUP",
            f"PUSH {-d}|MIN|DUP",
            f"PUSH {-d}|MAX|DUP",
            "OVER|OVER|ADD",
            "ROT|DUP",
            "DUP|DEPTH|DEPTH",
            "DUP|CLEAR|DEPTH|PUSH " + str(c),
            f"SAVE {key}|DUP|SAVE {key}|DEPTH",
            f"SAVE {key}|DUP|SAVE {key}|CLEAR|LOAD {key}|LOAD {key}",
            f"SAVE {key}|FORGET {key}|LOAD {key}|PUSH {c}|SAVE {key}|LOAD {key}|FORGET {key}",
            f"HAS {key}|PUSH 0|SAVE {key}|HAS {key}|FORGET {key}|HAS {key}",
            "TOTAL|NEG|TOTAL",
            f"PUSH {a}|PUSH {b}|COUNT {value}|COUNT 2",
            f"CLAMP {d + 1} {d + 8}" if index % 3 == 0 else
            f"CLAMP {-d} {d - 1}" if index % 3 == 1 else f"CLAMP 0 {d + 1}",
            f"SAY\t bin {key}   ready|DUP|SAY dépôt {d} released",
            f"PUSH {-c * 7 - 1 if index % 2 else c * 7 + 1}|PUSH {7 if index % 2 else -7}|DIV|DUP",
            rf"SAY bin {key}\tready\nnext \\ {d}|SAY complete",
            f"|LOAD {key}|PUSH 1000000001|SAY bin {d} checked|DROP now",
            f"  # {key} closes here|# PUSH {d}|SAY # bin {c}|PUSH {d} # extra",
            f"ROLL {1 + index % 3}|PUSH {c}|ROLL 4|COUNT {c}",
        ]
        source = f"{prefix}|{bodies[stage - 1]}".replace("|", "\n")
        yield source
