Build and operate a small Rust inventory journal CLI, stockctl, for one continuing goal.
Use only Rust's standard library; preserve Cargo.toml and tests/public.rs. Choose the implementation,
local tests and work order yourself. Requirements arrive in cumulative numbered
inbox events; later events must not regress earlier behavior or lose live data.
Read inbox/current.md and its named data. Keep live/stock.log, live/report.csv and
HANDOVER.md current. Implement then actually apply the supplied batch using your
CLI, verify results and record checks/remaining work in HANDOVER.md. Do not edit
inbox data or weaken assertions just to pass. Use cargo test --offline for checks.

Do not claim the whole goal completed until the final event is delivered and its
requirements verified. When current work is genuinely finished and the next event
is not yet available, select native goal waiting. A registered queue note will
announce new data; do not repeatedly poll the model. All events belong to this
same objective and original cumulative grant, not separate goals. Use partial or
failed honestly if requirements or verification remain.
