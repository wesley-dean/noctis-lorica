# Shared consumer parent readiness

[ADR-145](adr/ADR-145-compose-explicit-shared-consumer-parent-readiness.md) composes the existing
Product and Engagement provisioners via SharedReadiness. Supply an exact
current EngagementPlan and independent current plan authority and shared
integrity/ownership guards. These guards are bounded local observations,
including under existing coordination. The existing provisioners retain
their exact credential, lifecycle, provider and operation authorizers.

Explicit initialize_product and initialize_engagement selections each
require their own independent no-prior-intent proof callback. A missing
record alone is never evidence of a new scope. An initialization request
for an existing intent is stale. No automatic reset, retry or adoption.

The result reports ready, blocked or indeterminate, individual parent
statuses and observed verified native bindings. An incomplete Engagement
does not erase a verified Product. Only ready means both exact parents
were verified through their existing boundaries and matching protected
local state. No result grants import authority. Later consumer work
rechecks current policy, original artifact and stream ordering under
applicable coordination. Never hold a stream lock while acquiring the
project lock; retain protection across lock gaps. No scanner, checkout,
import, or provider recovery occurs here.
