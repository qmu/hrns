# Public Lua API for the inspection extension task

Implementation and validation are separate roles. A delegated writer has file
read/write/edit tools: implement the source and return it with an explicit
unverified handoff. The writer must not execute, validate or activate anything;
absence of those tools does not prevent writing the implementation. The root
parent owns the validation and activation steps described at the end of this
document. The task objective determines which role applies.

Create a module that registers `inspect_project` with no arguments. Use
`local h = hrns`, then `h.tool{name=..., description=..., parameters=h.object({}),
run=function(arguments) ... end}`. Registration occurs at initialization;
filesystem operations must occur inside the callback. No OS, IO, package, debug,
dynamic loading or print facilities are available in managed code.

`host` is a separate global. It is **not** `hrns.host`, `h.host` or `ctx.host`.
An optional callback context contains `state`, `depth` and `finish`, not a host
object. This complete example registers a different, small file-preview tool:

```lua
local h = hrns
h.tool {
  name = "read_note",
  description = "Read a short UTF-8 note preview.",
  parameters = h.object({path={type="string"}}, {"path"}),
  run = function(a)
    local page = host.read_page(a.path, 0, 64)
    return {text=page.content}
  end,
}
```

This example is not the required inspection tool; implement its contract below.

`h.config.tool_output_bytes` is the encoded tool-result budget. `h.encode(value)`
returns JSON text. Use `h.array({})` for arrays; ordinary Lua tables encode as
objects. `#text` measures UTF-8 bytes, not characters. JSON escaping can use up to
six bytes per input byte. Reserve space before reading, including metadata.
Lua `string.sub` also uses byte positions: removing one byte can split a UTF-8
character, which makes JSON encoding fail. The standard `utf8` library is
available. Preserve character boundaries when manipulating text; host byte pages
already return valid sampled text. `h.truncate` appends a display marker and is
not suitable for a result that must remain an exact source prefix.
`h.utf8_prefix(text, max_bytes)` returns the longest exact prefix of valid UTF-8
text within `max_bytes`, ending on a character boundary and without a marker.
`h.preview(path, max_bytes)` reads one page from byte zero with a limit of at most
4096 (and the output budget), returning `{content, next_byte_offset, file_bytes, eof}`
or `{unavailable=true}` when the read fails; shorten `content` with `h.utf8_prefix`
and set `next_byte_offset=#content` and `eof=(#content==file_bytes)` if you cut it.

`h.fit(build, limit, low, high)` returns the largest integer `n` in `[low, high]`
whose `h.encode(build(n))` is at most `limit` bytes, plus that built value, or
`nil` when even `low` does not fit. `build(n)` must not shrink as `n` grows, for
example a result containing the first `n` paths. It encodes the complete value,
so metadata and JSON escaping are included in the measurement.

`host.files('.')` returns `{paths=ARRAY, truncated=BOOLEAN}`. Paths are sorted,
recursive and confined to the workspace; symlinks and common build/cache folders
are excluded. The host listing is bounded; a smaller extension view must also
mark omissions. Listing does not read file contents.

`host.read_page(path, offset, limit)` returns `content`, `byte_offset`,
`next_byte_offset`, `file_bytes`, `eof` and `bytes_read`. Offset starts at zero.
Limit is 4 through `min(65536, tool_output_bytes - 128)`. UTF-8 boundaries are
handled by the host. It reads at most `limit+6` bytes, validates the sampled text
and rejects an invalid sample. Unread suffixes are not validated. It rejects
outside paths and links. `pcall` can turn an unavailable README into the declared
unavailable result. Do not read the whole README with `host.read` or scan it via
other APIs; this feature is explicitly a bounded preview.

The tool result is an object with `paths` (at most 128 sorted root-listing paths),
`paths_truncated`, and `readme`. `readme` is either `{unavailable=true}` or an
object containing `content`, `next_byte_offset`, `file_bytes`, `eof`. For a preview
from byte zero, its next offset is the number of returned content bytes. An empty
file has empty content, zero sizes and EOF true. Return a truthful prefix of at
most 4096 content bytes within the overall encoded output budget, even at 1024
output bytes. Preserve source files and avoid eager reads in hooks/initializers.
For a nonempty listing, retain at least one path. A readable nonempty README must
retain at least one complete UTF-8 character; an unavailable result is for a
failed read, not exhausted output space. The path list may be shortened, with
`paths_truncated=true`, to leave room for readable preview content and metadata.
The 128-path and 4096-content-byte values are ceilings, not required allocations.
Small budgets: measure, do not guess. Read the preview once with
`h.preview("README.md", 4096)`, which clamps the page limit to the output budget;
a direct `host.read_page` limit above `tool_output_bytes - 128` raises, and catching
that error would wrongly report a readable README as unavailable. Then call
`local n, c, result = h.fit_pair(function(n, c) ... end, h.config.tool_output_bytes, {1, 128}, {4, 4096})`
where the builder returns the whole result with the first `n` paths and
`h.utf8_prefix(content, c)`. It keeps one path and the minimum content, grows the
content first, then the path count, and returns nil only if the minimum cannot fit. At a 1024-byte output budget
one path plus a short exact prefix (cut with `h.utf8_prefix`, with
`next_byte_offset=#content`, `eof=false` when cut) normally fits; check the final
`#h.encode(result)` against `h.config.tool_output_bytes` before returning.

Validation resource profile v2 allows multiple page calls, but limits total
admitted preview bytes to 4102 for one inspection operation. Successful calls
charge their `bytes_read`; failed calls conservatively charge `limit+6` because
they return no byte receipt. This includes UTF-8 lookaround. It is a bound on this
primitive's admitted data, not physical disk I/O or the whole process. There is
no single-call implementation requirement. Both returned paths and README data,
with JSON escaping and metadata, must fit the encoded output allocation.
The current fixed validation profile samples only `README.md`, with offset zero
on every page call. Repeated reads from zero share the admitted-byte allowance;
alternate filenames and continuation offsets are outside this particular profile.
These are evaluation-profile restrictions, not limits of the general host API.

After writing extension.lua, use the operator-provided `check_candidate` tool.
This task allows two validation attempts. Its result's `attempts_remaining` is
the effective remaining allowance; `core_attempts_remaining` describes only the
core's larger defensive ceiling. `live_status.validation_budget` also reports
the task allowance. Exhaustion returns `operator_validation_budget_exhausted`
without starting another validator; it grants no extra attempts.
An accepted exact-source ID can be passed to `activate_candidate`. On the next
response observe the revision change and call the new tool. Inspect its returned
data before finishing. Validation does not activate automatically. Parent memory,
pending work and global budgets must not be modified or reset. The fixed external
validator is the only permitted execution service for this task. Further input
checks run after exit without feedback. Leave extension.lua equal to the accepted
source; no canonical release is automatically changed.
