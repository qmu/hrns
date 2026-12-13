# Local topology memory comparison

This is evaluation infrastructure, not product runtime. The sampler collects only
PID, parent PID, process group, RSS, state and ps birth stamp; no process arguments
or environment. RSS is a sum of resident pages per process, not unique physical
memory or a memory cap. Birth stamps have one-second resolution. Register every
required server/broker root in a private process group. Retain observed descendants
after reparenting, exclude terminal zombies and flag unanchored reused groups.
A process escaping before its first sample or shorter than the sampling interval
can be missed; this observer is not a confinement or exhaustive-allocation proof.

The [trusted controls](../evidence/topology-memory-controls-20261113/README.md)
qualify child allocation, parent exit, unrelated exclusion and separate service
roots. They do not measure a harness. Do not relabel their RSS as product memory.

## Product measurement contract

A first bounded qualification covers hrns, Pi, OpenCode, Codex and Claude Code,
one attempt each,25 seconds each, at most4 local synthetic provider requests.
Fresh private HOME/XDG/temp, no parent credentials, local fixture endpoint only.
Freeze exact release binaries, selected external runtimes, profile, native API
route and source hashes before this run. Existing installed payload profiles are
starting points, not proof that an agent can start. The Mac Codex managed-preference
startup failure remains recorded; an unavailable readiness sample is not zero RSS.
Do not weaken managed policy or silently switch it to another OS for a score.

A `--version` exit is not readiness. Require a protocol-valid provider request,
then hold its response for a fixed2 seconds to collect request-wait samples.
This is configured request readiness, not a human UI idle state. A matched native
read/write tool roundtrip and independently checked artifact is a separate work
phase; do not treat response-wait memory as general coding/build peak memory.
Unsupported transport/tool combinations remain explicit. Synthetic model labels
select native behavior and do not establish same-model reasoning parity.

Sample every100ms. Record actual timestamps, gaps, every owned process's role and
identity, first valid request latency, whole-client-group RSS, required-service RSS,
and their deduplicated sum. List controller/fixture/observer overhead separately;
these are common evaluation support, not a hidden product worker. The OpenCode
server must be included and startup must start when it starts, not when its attached
CLI starts. A required hrns broker must be counted for a broker route; a direct
synthetic route cannot stand in for the ordinary authenticated product topology.
Do not run concurrent benchmarks. Record warm-cache status; no cold-start claim.

Publish no ranking from this first qualification. After all supported cells pass,
freeze a repeated rotated-order measurement with the same phase/authority/host.
Use medians/ranges and separate installation, configured readiness, request wait,
actual task work and ordinary UI. Include failed samples and cleanup. Every process
group and fixture endpoint must be closed, or mark the measurement inconclusive.
No real-model budget is authorized by this memory protocol.
