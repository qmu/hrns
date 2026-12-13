-- hrns-plugin: policy
-- Expose the existing bounded file reader's continuation for oversized UTF-8 lines.
local read = hrns.tools.read
read.parameters.properties.byte_offset = {type = 'integer', minimum = 0}
read.description = 'Read a UTF-8 workspace file by 1-based lines. For an oversized line, continue at next_byte_offset until eof. Use byte_offset without line ranges. Each page reads the current file.'
