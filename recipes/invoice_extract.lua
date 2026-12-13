-- hrns-plugin: adds
-- Optional PDF invoice extraction. Poppler runs only in the selected offline task image.
if not host.allow_exec or (not host.exec_image and not host.external_exec) then return end

local function invoice_path(path)
  return type(path) == 'string' and #path <= 128
    and path:match('^pdfs/INV%-%d+%.pdf$') ~= nil
end

local function invoice_text(text, path)
  local number = assert(text:match('Invoice no%.%s*(INV%-%d+)'), 'missing invoice number')
  assert(path == 'pdfs/' .. number .. '.pdf', 'invoice filename mismatch')
  local date = assert(text:match('Date%s+(%d%d%d%d%-%d%d%-%d%d)'), 'missing date')
  local customer = assert(text:match('Bill to%s+([^\n\r]+)'), 'missing customer')
  assert(#customer > 0 and #customer <= 512, 'invalid customer')
  local function money(label)
    local raw = assert(text:match('\n' .. label .. '%s+([%d,]+)%s+JPY'), 'missing ' .. label)
    local value = assert(tonumber((raw:gsub(',', ''))), 'invalid ' .. label)
    assert(value >= 0 and value % 1 == 0 and value <= 9007199254740991,
      'out-of-range ' .. label)
    return value
  end
  local net, tax, total = money('Subtotal'), money('Tax %(10%%%)'), money('Total')
  assert(net + tax == total, 'invoice totals do not balance')
  return {number=number,date=date,customer=customer,net=net,tax=tax,total=total}
end

hrns.tool {
  name='extract_invoices',
  description='Extract six-field invoice JSON from declared PDF paths using Poppler in an offline task image. Each PDF filename must match its invoice number; the tool validates all inputs before writing. The output directory is json/.',
  parameters=hrns.object({pdfs={type='array',minItems=1,maxItems=16,items={type='string'}}},{'pdfs'}),
  run=function(args)
    assert(type(args.pdfs)=='table' and #args.pdfs>=1 and #args.pdfs<=16,
      'expected 1 to 16 invoice PDFs')
    local pending, seen = {}, {}
    for _,path in ipairs(args.pdfs) do
      assert(invoice_path(path) and not seen[path], 'invalid or duplicate PDF path')
      seen[path]=true
      local result=host.exec({'pdftotext','-layout',path,'-'},60)
      assert(result.exit_code==0 and not result.timed_out and not result.truncated
        and result.cleanup_confirmed==true, 'PDF text extraction failed or was not confirmed')
      local row=invoice_text(result.stdout,path)
      pending[#pending+1]={path='json/'..row.number..'.json',row=row}
    end
    local saved={}
    for _,item in ipairs(pending) do
      host.write(item.path,hrns.encode(item.row))
      saved[#saved+1]=item.path
    end
    return {saved=saved,rows=#saved}
  end,
}
