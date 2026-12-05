# Scoped named-consumer native transport

[ADR-149](adr/ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md) adds the internal consumer provision
credential context. It requires a project UUID and forbids generation,
scanner, analyzer and forge fields. It is not a plugin operation.
Delivery still uses the original exact generation and stream context.

Construct ConsumerTransport with the independently selected and verified
ADR-147 plan, expected protected storage identity, one-to-one exact
ProjectWork/StreamKey pairs for actual import candidates, fresh resolved
deployment loader, ConsumerEvidence.current (or equally trusted current
evidence checker), a substantive exact TransportRequest authorizer and
an explicitly injected live environment mapping. The authorizer checks
the entire immutable request, including actual dynamic native IDs,
fields, current registry/lifecycle, external controls and allowed
destination; it must never grant solely from the requested path or
returned candidate ID. No source network call, fallback or implicit
credential lookup. The plan and comparison records are not grants.

Use client_for as ProductProvisioner.client_for and submission_client
as ProductProvisioner.submission_client_for. The latter is called by
the existing native importer with the exact selected original artifact,
running checkpoint, and actual native occupancy/history baseline.
Each factory selects one exact method, relative path and canonical
typed fields. Actual invocation must match before credential resolution.
Each logical paginated GET owns only its exact base filters and bounded
internal pagination. Each scope is one-use even after errors. Fresh
scoped credentials are obtained from the exact independent reference
and explicit environment name and dropped after the logical call.
No client is cached, reused or exposed to untrusted callers.

Use verify_submission as ConsumerPhase's native receipt authenticator.
It correlates the actual returned acceptance object, unchanged guarded
payload, authorized request, durable running attempt, original artifact
bytes and actual prior history. It does not assert that the provider
completed the import, and does not replace the native semantic observers.
The composer is sequential; the call-local receipt witness retains a
weak reference, not raw persisted receipt or SARIF bytes. A lost,
substituted or altered receipt is not authenticated. Current external
protection, exact dynamic request authority, native association checks,
freshness and containment remain runtime prerequisites. No live
compatibility, measured fencing or zeroization claim.
