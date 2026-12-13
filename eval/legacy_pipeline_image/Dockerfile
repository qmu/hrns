# Historical evaluation tool image for pipeline steps. Runs model commands only;
# no credentials are baked in. Browser automation, PDF text extraction and DuckDB.
# The isolated executor starts every command through /bin/busybox (timeout), so it is included.
FROM python:3.12-slim-bookworm
ENV PIP_NO_CACHE_DIR=1 PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-compile playwright==1.48.0 pdfplumber==0.11.4 duckdb==1.1.3 \
 && playwright install --with-deps chromium \
 && apt-get install -y --no-install-recommends busybox-static \
 && ln -sf /bin/busybox /usr/local/bin/busybox-timeout-check \
 && rm -rf /var/lib/apt/lists/* /root/.cache
RUN useradd -u 65532 -m agent
USER 65532:65532
WORKDIR /workspace
