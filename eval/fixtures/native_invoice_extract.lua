-- Fixed-response evaluation source, not a generated candidate.
if not host.allow_exec then return end
hrns.tool {
  name = 'extract_invoices',
  description = 'Extract the fixed invoice fixture PDFs with Poppler and save compact JSON.',
  parameters = hrns.object({pdfs = {type = 'array', items = {type = 'string'}}}, {'pdfs'}),
  run = function(args)
    local saved = {}
    for _, path in ipairs(args.pdfs) do
      assert(type(path) == 'string' and path:match('^pdfs/INV%-%d+%.pdf$'), 'invalid PDF path')
      local result = host.exec({'pdftotext', '-layout', path, '-'}, 30)
      assert(result.exit_code == 0 and not result.timed_out and not result.truncated
        and result.cleanup_confirmed == true, 'PDF extraction failed')
      local text = result.stdout
      local number = assert(text:match('Invoice no%. (INV%-%d+)'), 'missing invoice number')
      assert(path == 'pdfs/' .. number .. '.pdf', 'invoice filename mismatch')
      local date = assert(text:match('Date (%d%d%d%d%-%d%d%-%d%d)'), 'missing date')
      local customer = assert(text:match('Bill to ([^\n\r]+)'), 'missing customer')
      local function money(label)
        local amount = assert(text:match('\n' .. label .. ' ([%d,]+) JPY'), 'missing ' .. label)
        local value = assert(tonumber((amount:gsub(',', ''))), 'invalid ' .. label)
        assert(value >= 0 and value % 1 == 0, 'invalid ' .. label)
        return value
      end
      local net = money('Subtotal')
      local tax = money('Tax %(10%%%)')
      local total = money('Total')
      assert(net + tax == total, 'invoice totals do not balance')
      local output = 'json/' .. number .. '.json'
      host.write(output, hrns.encode({number = number, date = date, customer = customer,
        net = net, tax = tax, total = total}))
      saved[#saved + 1] = output
    end
    return {saved = saved}
  end,
}
