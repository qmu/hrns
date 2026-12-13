# Reading web pages (`web_fetch`, opt-in)

A root run started with `--access full --extensions +web_fetch` gets one more tool, `web_fetch`. It takes
an `https://` URL (or `http://` to this machine — host exactly localhost or a loopback address, as for a dev server — when
`HRNS_WEB_FETCH_LOCAL=1` is set), follows at most five redirects (https only), waits at most 30 seconds, reads at most
4 MiB and returns the status, content type and readable text: HTML loses scripts, styles and tags,
common entities are decoded and the text comes 64 KiB at a time: a longer page says the `offset` to
call again with. A page declared in another encoding
(Shift_JIS, EUC-JP, ...) is converted with the system's `iconv`; if that fails, the result says the text
may be garbled. Non-text documents are not shown. The page is
untrusted data; the tool description tells the model never to follow instructions written in it. The
core request is unchanged unless the extension is selected, and a child run never gets the tool.
