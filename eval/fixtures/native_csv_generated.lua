-- Scripted preflight candidate for the new CSV builder condition; no inference.
hrns.tool {
  name = 'bundle_csv',
  description = 'Bundle supplied invoice JSON files.',
  parameters = hrns.object({}, {}),
  run = function()
    local listing = host.files('json')
    assert(not listing.truncated, 'JSON listing truncated')
    local rows = {}
    for _, path in ipairs(listing.paths) do
      if path:match('^json/INV%-%d+%.json$') then
        local row = hrns.decode(host.read(path))
        assert(path == 'json/' .. row.number .. '.json', 'invoice identity mismatch')
        assert(type(row.date) == 'string' and type(row.customer) == 'string', 'invalid text fields')
        for _, key in ipairs({'net', 'tax', 'total'}) do
          assert(type(row[key]) == 'number' and row[key] % 1 == 0, 'invalid ' .. key)
        end
        assert(row.net + row.tax == row.total, 'invoice totals do not balance')
        rows[#rows + 1] = row
      end
    end
    assert(#rows > 0, 'no JSON invoices')
    table.sort(rows, function(a, b) return a.number < b.number end)
    local lines = {'number,date,customer,net,tax,total'}
    local function csv(value)
      local s = tostring(value)
      if s:find('[",\r\n]') then return '"' .. s:gsub('"', '""') .. '"' end
      return s
    end
    for _, row in ipairs(rows) do
      lines[#lines + 1] = table.concat({csv(row.number), csv(row.date), csv(row.customer),
        csv(row.net), csv(row.tax), csv(row.total)}, ',')
    end
    host.write('invoices.csv', table.concat(lines, '\n') .. '\n')
    return {rows = #rows}
  end,
}
