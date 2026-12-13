# Bounded reads of long UTF-8 lines

Full's `read_many` records the numbered prefix it has already returned for a
file in the current session. If the file's bounded SHA-256 receipt is unchanged,
a later overlapping request starts at the first unread line. A fully covered
range returns `already_read_through` and empty content. Use `"repeat":true` on
that range when the earlier text is no longer in context or needs another look.
Changing the file invalidates the remembered prefix. This only avoids repeated
output; it does not turn separate reads into an atomic snapshot or verify
unread bytes.

`read` keeps its numbered, one-based `start_line` / `end_line` interface for
ordinary lines. When the first requested line cannot fit the output allowance,
it returns a byte page instead of only a truncation message. This also supports
minified files with a single very long line.

```json
{"path":"bundle.js","start_line":1}
```

A byte page starts with `byte_offset`, `next_byte_offset`, `file_bytes` and `eof`.
Continue using the returned zero-based offset:

```json
{"path":"bundle.js","byte_offset":8064}
```

The example offset is illustrative; use the actual `next_byte_offset`. Do not
combine `byte_offset` with either line-range field. The reported next offset
preserves UTF-8 boundaries. A manually supplied offset inside a multi-byte
character advances past that character; the reported start identifies this skip.
An offset at EOF returns an empty page, while an offset beyond EOF is an error.

Output remains within `tool_output_bytes`, including metadata. These pages do
not allocate saved-result artifacts. Explicit `byte_offset` calls now seek and
read a bounded window through the descriptor-relative host API: at most the
requested payload allowance plus six UTF-8 boundary bytes. Payload allowance is
`min(65536, tool_output_bytes - 128)`. The file's reported size must still fit
`file_bytes`; page reads do not permit previously oversized files.

Line-mode reads now scan through a fixed 4 KiB input buffer, retaining only the
bounded selected-line prefix and output. They stop at `end_line` or output
truncation. Locating a later line still scans earlier bytes, but does not retain
those earlier lines. An oversized first selected line returns its byte offset;
the Lua tool obtains a bounded page with a second descriptor-relative read.
Standard search also uses 4 KiB reads, bounded excerpts and result retention. It
continues scanning each file to preserve whole-file UTF-8/NUL exclusion; it does
not retain the entire file or a long line. See the public `search_file` API in
[Lua API](lua.md).

Only returned complete lines or sampled page text are validated as UTF-8. Skipped
lines and unread suffixes are not certified; invalid bytes there can remain
unseen. This replaces line-mode's previous whole-file UTF-8 validation and must
not be treated as a certificate for the entire file. Line numbering, CR bytes,
trailing empty lines and continuation formatting are retained.

Detected size/link-count/mtime/ctime changes during either read reject the result.
These checks are not an atomic snapshot. The automatic page fallback reopens the
path, so another actor can change the file between scan and page acquisition.
Previously returned offsets can then refer to different contents. Normal
permission, path and file-type checks remain in the host API. No new dependency
or permission is introduced.
