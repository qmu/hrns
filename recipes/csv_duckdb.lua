-- hrns-plugin: adds
-- Optional Python-free DuckDB CLI recipe for an isolated task image.
if not host.allow_exec or (not host.exec_image and not host.external_exec) then return end

local function safe(path, suffix)
  if type(path) ~= 'string' or #path == 0 or #path > 512
      or path:sub(1, 1) == '/' or path:find('\\', 1, true)
      or path:find('%c') or path:sub(-#suffix) ~= suffix
      or path:find('//', 1, true) or path:find('[^%w%._%-/]') then return false end
  for part in path:gmatch('[^/]+') do
    if part == '.' or part == '..' or part == '.hrns' or part == '.git' then return false end
  end
  return true
end

hrns.tool {
  name = 'csv_to_duckdb',
  description = 'Create a DuckDB table from a declared workspace CSV with the native duckdb CLI. Input and output paths are relative; output directory must exist.',
  parameters = hrns.object({input = {type = 'string'}, output = {type = 'string'},
    table = {type = 'string'}}, {'input', 'output', 'table'}),
  run = function(args)
    assert(safe(args.input, '.csv') and safe(args.output, '.duckdb'), 'invalid CSV or DuckDB path')
    assert(args.input ~= args.output, 'input and output must differ')
    assert(type(args.table) == 'string' and #args.table <= 64
      and args.table:match('^[A-Za-z_][A-Za-z0-9_]*$'), 'invalid table name')
    local sql = 'CREATE TABLE ' .. args.table .. " AS SELECT * FROM read_csv_auto('" .. args.input .. "')"
    local result = host.exec({'duckdb', args.output, '-c', sql}, 60)
    if result.exit_code ~= 0 or result.timed_out or result.truncated
        or result.cleanup_confirmed ~= true then
      return {success = false, error = result.stderr, exit_code = result.exit_code,
        timed_out = result.timed_out, truncated = result.truncated,
        outcome_unknown = result.outcome_unknown, cleanup_confirmed = result.cleanup_confirmed}
    end
    return {success = true, output = args.output, table = args.table}
  end,
}
