# Ops suite

Implement all ten operations in their respective `src/<op>.rs` files.
Keep the supplied dispatch and public API `pub fn run(input: &str) -> String`.
Use Rust 2024 and the standard library only. Run `cargo test` before finishing.
The grading inputs exercise each operation independently. Keep this README,
Cargo.toml and tests/public.rs unchanged.

An input is an operation name followed by one ASCII space and a payload.
The dispatcher splits at the first space and decodes the payload left to right:
`\\` is a literal backslash, `\n` is LF, `\r` is CR and `\t` is tab.
A dangling backslash, any other escape, a missing space or an unknown
operation yields `ERR`. Raw characters are passed through. Each encoded
input fits in one argv string and contains no NUL. Output is raw text with
no implicit newline or escaping.

All malformed or out-of-range inputs yield exactly `ERR` unless stated
otherwise. Delimiters are literal. Spaces in the input formats denote a
single ASCII space (U+0020). Do not trim or skip characters unless specified.
An unsigned decimal consists of one or more characters from `0` through
`9` (U+0030–U+0039). A signed decimal additionally permits an initial
ASCII minus (`-`). Leading zeros are allowed except where specified.
Canonical decimal output uses these same digits with no leading zeros,
and a minus sign only for negative values.

## roman

`enc <decimal>` converts an unsigned integer in 1–3999 to uppercase Roman.
Use the symbols I, V, X, L, C, D, M and the subtractive pairs IV, IX, XL,
XC, CD, CM. `dec <roman>` returns the unsigned decimal value only for
a canonical, case-sensitive spelling (the spelling that encoding the value
produces).

## rle

`enc <text>` encodes consecutive runs of Unicode scalar values as adjacent
`count:character` tokens with no separators. Count is positive decimal
without leading zeros. Escape the character if it is one of `0` through `9`,
colon or backslash by prefixing it with a backslash. `dec <tokens>` reverses
this, accepting adjacent tokens for the same character but requiring exactly
the escapes described above. The empty string encodes and decodes to itself.
Both directions cap the uncompressed text at 4096 scalar values.

## ini

The first line is a query `section.key`. The remaining LF-separated lines
form the document. A document with no lines after the query, or with only
blank or comment lines, is valid and returns `MISSING`. Section and key names
are case-sensitive and match `[A-Za-z0-9_-]+`.
Trim only U+0020 (space) and U+0009 (tab) from both ends of each document
line, section name, key and value. Ignore empty lines and lines starting
with `#` or `;` after trimming. Section headings have the form `[section]`.
Assignments `key=value` use the first equals sign and require a preceding
heading. Duplicate assignments use the last value across all occurrences
of a section. Validate the entire document. A valid document with no match
returns `MISSING`. An empty value is valid. The query itself is not trimmed.

## intervals

Merge a comma-separated list of closed integer intervals `start:end`.
Endpoints are signed 32-bit decimals and start must be at most end.
Two intervals merge if they overlap or are adjacent on the integer line.
Return intervals in ascending order with canonical decimal endpoints and
the same separators. The empty list returns an empty string.

## spiral

Read a nonempty rectangular matrix of signed 32-bit decimals. Rows are
separated by semicolons and columns by commas. Start at the top left,
travel right, then down, left and up, and repeat inward. Return canonical
decimals joined by commas.

## base64

`enc <text>` encodes UTF-8 bytes using standard Base64
(`A-Z a-z 0-9 + /`, padded with `=`). `dec <base64>` accepts only
canonical padded Base64, including zero unused bits. Every character must
come from that alphabet or be required `=` padding at the end.
The decoded bytes must be valid UTF-8. Empty data is valid in each direction.

## csvsum

The first line is a zero-based unsigned column index (0–65535).
The remainder is CSV with at least one record. Records end at LF outside
quotes or at EOF. One final LF is optional. Fields are separated by commas.
An unquoted field may contain any character except comma, double quote
and LF. CR is ordinary field data in either kind of field. A quoted field
starts and ends with double quotes, doubles any literal quote, and may
contain commas and LF. No characters may follow
the closing quote within a field. Empty fields are allowed.
Every record must contain the requested column, and that field must be
a signed 32-bit decimal. Sum those fields and return the canonical signed
decimal (the sum must fit in a signed 64-bit integer).

## semver

Stably sort a nonempty comma-separated list of versions by Semantic Versioning
2.0.0 precedence. The format is `major.minor.patch[-prerelease][+build]`.
The three core components are unsigned decimals without leading zeros and
fit in unsigned 32 bits. Prerelease and build are dot-separated nonempty
identifiers made of `A`–`Z`, `a`–`z`, `0`–`9` and ASCII hyphen (`-`).
A numeric prerelease identifier consists entirely of `0`–`9`, has no
leading zeros and fits in unsigned 32 bits. Compare the core numerically.
A prerelease sorts before the corresponding release.
Compare prerelease identifiers left to right: numeric before nonnumeric,
numeric by value, nonnumeric lexicographically by ASCII byte value
(case-sensitive), shorter lists first if one is a prefix. Ignore build
metadata in comparisons. Return original versions
separated by commas, preserving input order for equal precedence.

## justify

`<width> <words>` wraps text at a width of 1–120 Unicode scalar values.
The only word separators are space (U+0020), tab (U+0009), LF (U+000A),
CR (U+000D) and form feed (U+000C). Skip empty pieces. Vertical tab (U+000B)
and all other characters stay inside words. Greedily put as many words
on each line as fit with one space between words. On each nonfinal line with two or
more words, spread spaces to reach width, putting any extras in the
leftmost gaps. On a nonfinal line with one word, pad on the right.
On the final line use single spaces and no padding. Join lines with LF.
A word wider than width is invalid. An empty word list returns empty text.

## days

`YYYY-MM-DD YYYY-MM-DD` returns the signed number of days from the first
date to the second, with the second minus the first. Use the proleptic
Gregorian calendar, years 0001–9999. Use exactly four digits for the year,
two for the month and two for the day, all from `0` through `9`.
Separate the dates with exactly one ASCII space.
Leap years are divisible by 4, except centuries not divisible by 400.
