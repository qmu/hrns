# Python-free optional pipeline tools

Build with `docker build -t hrns-native-tools fleet/images/native-tools`, then pin
the resulting image digest in the parent `docker.images` policy. This image
provides Chromium, `pdftotext`, `pdfinfo`, DuckDB CLI and BusyBox. It does not
contain Python, Playwright or a credential store. The parent supplies network and
secret actions through its existing native broker.

The DuckDB 1.4.5 CLI downloads for Linux amd64/arm64 are pinned by SHA-256 from
the [official installation page](https://duckdb.org/docs/installation?environment=cli&version=1.4.5).
The CLI runs SQL directly, including CSV import/export. `pdftotext -layout`
extracts text from input PDFs. [pdf_text.lua](../../../recipes/pdf_text.lua) is an
optional Lua tool for a child assigned this image; a task-specific Lua tool can
parse the resulting text.

This is an optional task image, separate from the single-binary Full bundle.
Generated six-stage sources still using `pdfplumber` and the old Python image
must be migrated and independently graded before the old image is retired.
