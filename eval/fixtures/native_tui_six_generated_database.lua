hrns.tool {
  name = 'make_database',
  description = 'Create the declared DuckDB invoice table using the native CLI',
  parameters = hrns.object({}, {}),
  run = function()
    local sql = "CREATE TABLE invoices AS SELECT number, CAST(date AS DATE) AS date, customer, " ..
      "CAST(net AS BIGINT) AS net, CAST(tax AS BIGINT) AS tax, CAST(total AS BIGINT) AS total " ..
      "FROM read_csv_auto('invoices.csv', all_varchar=true)"
    local result = host.exec({'duckdb', 'invoices.duckdb', '-c', sql}, 60)
    assert(result.exit_code == 0 and not result.timed_out and not result.truncated
      and result.cleanup_confirmed == true, result.stderr or 'duckdb failed')
    return 'Created invoices.duckdb'
  end
}
