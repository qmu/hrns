-- hrns-plugin: adds
-- Optional Python-free PDF text extraction in a parent-configured Docker image.
-- The image must provide pdftotext (Poppler); no network or credentials enter it.
if not host.allow_exec or (not host.exec_image and not host.external_exec) then return end

local function relative_file(path, suffix)
  if type(path) ~= 'string' or #path == 0 or #path > 512
      or path:sub(1, 1) == '/' or path:find('\\', 1, true)
      or path:find('%c') or path:sub(-#suffix) ~= suffix then
    return false
  end
  for part in path:gmatch('[^/]+') do
    if part == '.' or part == '..' or part == '.hrns' or part == '.git' then return false end
  end
  return not path:find('//', 1, true) and path:sub(-1) ~= '/'
end

hrns.tool {
  name = 'pdf_text',
  description = 'Extract text from one workspace PDF with pdftotext -layout in the configured offline task image. Saves a UTF-8 .txt workspace file for later read or Lua parsing. The output directory must exist. This makes no model or network request.',
  parameters = hrns.object({input = {type = 'string'}, output = {type = 'string'}}, {'input', 'output'}),
  run = function(a)
    if not relative_file(a.input, '.pdf') or not relative_file(a.output, '.txt') then
      return {success = false, error = 'expected safe relative .pdf input and .txt output paths'}
    end
    local result = host.exec({'pdftotext', '-layout', a.input, a.output}, 60)
    if result.exit_code ~= 0 or result.timed_out or result.cleanup_confirmed ~= true then
      return {success = false, error = result.stderr, exit_code = result.exit_code,
        timed_out = result.timed_out, outcome_unknown = result.outcome_unknown,
        cleanup_confirmed = result.cleanup_confirmed}
    end
    return {success = true, output = a.output}
  end,
}
