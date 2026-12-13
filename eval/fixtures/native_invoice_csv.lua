-- Fixed-response evaluation source, not a generated candidate.
hrns.tool {
  name = 'make_invoice_csv',
  description = 'Convert fixed invoice JSON receipts into an exact CSV for DuckDB.',
  parameters = hrns.object({records = {type = 'array', items = {type = 'string'}}}, {'records'}),
  run = function(args)
    local records = {}
    for _, path in ipairs(args.records) do
      assert(type(path) == 'string' and path:match('^json/INV%-%d+%.json$'), 'invalid JSON path')
      local row = hrns.decode(host.read(path))
      assert(row.number and path == 'json/' .. row.number .. '.json', 'invoice identity mismatch')
      assert(type(row.date) == 'string' and row.date:match('^%d%d%d%d%-%d%d%-%d%d$'), 'invalid date')
      assert(type(row.customer) == 'string' and row.customer:match('^[%w ]+$'), 'invalid customer')
      for _, key in ipairs({'net', 'tax'}) do
        assert(type(row[key]) == 'number' and row[key] >= 0 and row[key] % 1 == 0, 'invalid ' .. key)
      end
      assert(type(row.total) == 'number' and row.total >= 0 and row.total % 1 == 0, 'invalid total')
      assert(row.net + row.tax == row.total, 'invoice totals do not balance')
      records[#records + 1] = row
    end
    table.sort(records, function(a, b) return a.number < b.number end)
    local lines = {'number,date,customer,net,tax,total'}
    for _, row in ipairs(records) do
      lines[#lines + 1] = row.number .. ',' .. row.date .. ',' .. row.customer .. ','
        .. tostring(row.net) .. ',' .. tostring(row.tax) .. ',' .. tostring(row.total)
    end
    host.write('invoices.csv', table.concat(lines, '\n') .. '\n')
    return {rows = #records}
  end,
}
