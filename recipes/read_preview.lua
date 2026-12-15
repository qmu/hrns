-- hrns-plugin: adds
-- Keep unqualified reads small while leaving explicit line and byte reads available.
local h = hrns
assert(h.policy.coding_search and not host.task_mode, 'read_preview needs a Standard or Full parent')
h.config.read_preview_bytes = 8192
local read = h.tools.read
read.description = read.description .. ' A path-only read can return an 8 KiB preview. Use search to locate relevant lines, then use an explicit line range or continue at next_line.'
