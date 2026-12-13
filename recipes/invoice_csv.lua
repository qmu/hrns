-- hrns-plugin: adds
-- Optional invoice JSON to CSV recipe. Lua only; no task image or interpreter.
local function safe(path, suffix)
  if type(path) ~= 'string' or #path == 0 or #path > 512
      or path:sub(1, 1) == '/' or path:find('\\', 1, true)
      or path:find('%c') or path:sub(-#suffix) ~= suffix
      or path:find('//', 1, true) then return false end
  for part in path:gmatch('[^/]+') do
    if part == '.' or part == '..' or part == '.hrns' or part == '.git' then return false end
  end
  return true
end

local function csv(value)
  local text = tostring(value)
  if text:find('[",\r\n]') then return '"' .. text:gsub('"', '""') .. '"' end
  return text
end

hrns.tool {
  name = 'make_invoice_csv',
  description = 'Validate declared six-field invoice JSON files and write sorted CSV. Supply record paths and a .csv output path; the output directory must exist.',
  parameters = hrns.object({records = {type = 'array', items = {type = 'string'}},
    output = {type = 'string'}}, {'records', 'output'}),
  run = function(args)
    assert(type(args.records) == 'table' and #args.records > 0 and #args.records <= 16,
      'expected 1 to 16 invoice JSON paths')
    assert(safe(args.output, '.csv'), 'invalid CSV output path')
    local records, seen = {}, {}
    for _, path in ipairs(args.records) do
      assert(safe(path, '.json') and path:match('^json/INV%-%d+%.json$'), 'invalid invoice JSON path')
      assert(not seen[path], 'duplicate invoice JSON path')
      seen[path] = true
      local row = hrns.decode(host.read(path))
      assert(type(row) == 'table' and type(row.number) == 'string'
        and path == 'json/' .. row.number .. '.json', 'invoice identity mismatch')
      assert(type(row.date) == 'string' and row.date:match('^%d%d%d%d%-%d%d%-%d%d$'), 'invalid date')
      assert(type(row.customer) == 'string' and #row.customer > 0 and #row.customer <= 512,
        'invalid customer')
      for _, key in ipairs({'net', 'tax', 'total'}) do
        assert(type(row[key]) == 'number' and row[key] >= 0 and row[key] % 1 == 0,
          'invalid ' .. key)
      end
      assert(row.net + row.tax == row.total, 'invoice totals do not balance')
      records[#records + 1] = row
    end
    table.sort(records, function(a, b) return a.number < b.number end)
    local lines = {'number,date,customer,net,tax,total'}
    for _, row in ipairs(records) do
      lines[#lines + 1] = table.concat({csv(row.number), csv(row.date), csv(row.customer),
        csv(row.net), csv(row.tax), csv(row.total)}, ',')
    end
    host.write(args.output, table.concat(lines, '\n') .. '\n')
    return {rows = #records, output = args.output}
  end,
}
