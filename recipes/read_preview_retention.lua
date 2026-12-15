-- hrns-plugin: adds
-- Load after read_preview.lua. Retain exact preview bytes in the result store.
local h = hrns
assert(h.policy.coding_search and h.config.read_preview_bytes, 'load read_preview.lua first')
h.config.archive_read_previews = true
local read = h.tools.read
read.description = read.description .. ' Older previews may move to result_read (open toolset scope=full if needed).'
