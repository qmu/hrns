-- hrns-plugin: policy
-- Parent opt-in; requires a registered native scoped broker and private IPC rights.
local h=hrns
assert(h.policy.full_delegation and h.tools.fan,'fan_scoped_broker requires a Full coding parent')
h.config.fan_scoped_broker=true
h.tools.fan.description=h.tools.fan.description..' The parent requires scoped inference: child calls use a private scope-bound endpoint; unsupported, unclosed or uncertain scope receipts retain the original grant. This is request/total-token accounting, not task or effect verification.'
