# One-use external credential provider

[ADR-168](adr/ADR-168-establish-one-use-external-credential-provider-boundary.md) implements the in-memory boundary from
[ADR-165](adr/ADR-165-establish-scheduler-neutral-per-operation-credential-delivery.md).
The existing [environment provider](scoped-credentials.md) is unchanged.

Construct ExternalCredentialFactory with an independently selected
InvocationBinding, DeliverySession, trusted DeliveryClient,
session_current guard and explicit timeout_seconds. The factory owns
one session, including every reserved request and correlation identity;
never recreate it for an existing session. It performs no network or
environment lookup at construction. A session must be independently
provisioned and current; IDs alone are not peer authentication.

After actual operation authorization, construct AttemptBinding with
schema_version 1, that invocation and session, the exact CredentialGrant,
CredentialRoute, typed ForgeDeliveryRequest or NativeDeliveryRequest,
and a fresh canonical correlation UUID. Use canonical immutable JSON
bytes for actual effective settings, forge envelopes and native fields.
Select actual running header/intent and original evidence independently.
Discovery requires actual running discovery intent; checkout additionally
selects the exact original inventory and project/generation. Native
provision is project-scoped; stream operations select the exact original
artifact. A native POST binds the actual durable attempt UUID and intent;
logical reads do not invent mutation evidence.

Call factory.create(grant=grant, binding=binding, current=guard) only
after independently authorizing the complete actual request. The guard
must reobserve that exact request, configuration, authority and durable
intent, not merely compare the supplied digest. The returned provider
implements the existing resolve port. A matching resolution consumes
its single attempt before checks or lookup. Mismatches do not resolve
anything. An attempted denial cannot be retried with the same factory
identity. No automatic retry or alternate provider exists.

DeliveryClient.exchange receives the complete typed binding, absolute
monotonic deadline and cancellation predicate. A concrete implementation
must authenticate peers, establish independent current admission,
enforce bounded I/O and cancellation and prevent service-side replay.
Its private DeliveryResponse must match schema version, session,
request, correlation and binding.digest(), with delivered status and
the exact valid credential. Return None for unavailable delivery.
Never log or serialize the response; explicit extraction of its value
can disclose the credential. No concrete channel is implemented here.

The application checks session and current attempt both before and
after exchange. A late result is denied; cancellation cannot forcibly
interrupt an arbitrary synchronous client. Cancel an individual provider
or close its factory to invalidate all outstanding attempts. Closing
does not establish remote revocation, quiescence or absence of effects.
Runtime last-mile authorization, externally enforced supervision and
reconciliation remain necessary.

The canonical offline suite includes synthetic delivery tests. These
do not establish concrete transport security, real provider permission,
Jenkins compatibility, live isolation or service restart protection.
