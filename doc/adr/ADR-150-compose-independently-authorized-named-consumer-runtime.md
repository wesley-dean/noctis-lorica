# ADR-150: Compose Independently Authorized Named-Consumer Runtime

Date: 2026-12-05

## Status

Accepted

## Context

Task #399 integrates the independently protected plan (ADR-147),
current evidence (ADR-148), scoped credentials and actual receipts
(ADR-149) with the named consumer use case (ADR-146). The CLI is
separate #189. No ambient authority or live source request is allowed.

## Decision

Compose a single-use sequential ConsumerRuntime from an explicitly
selected plan and independent scope/digest, observed storage identity,
independent authority file/digest and issuer directory, fresh resolved
deployment loader, trusted clock and explicit environment mapping.
Select the protected original header and corroborate every independent
claim before any initialization or transport. Derive ordered expected
work and native parent/Test plans only from the independent plan,
with unique invocation request IDs. Load exact original scan
header/checkpoint/manifest by independently pinned digest; preserve
existing source selection, reservation, ordering and original artifact
checks. Recheck selected installation and current policy at governed
admission. Current source observations are the independently obtained
local records, never live forge requests.

Authorize actual work by existing registry/lifecycle/source policy,
exact original work and current scoped evidence. Retain original
checkpoint observations and permit only the exact prior or a single
appended current running attempt. Recheck actual durable checkpoint
and original source/artifact scope. Exact current provider settings,
credentials and dynamic native request fields remain constrained by
ADR-149. Parent/stream candidate reads require the planned current
native binding or the actual call-local authorized POST acceptance,
plus no conflicting native reservation. Capture parent receipt
provenance as a weak reference, analogous to stream receipts, and
validate exact returned identity and scope before permitting detail.
After parent binding publication require actual permanent confirmed
intent belonging to the selected runtime request. Native verifiers
still independently confirm semantic remote outcomes; a candidate
read is neither adoption nor completion. Use exact selected Type,
native parent, inventory, title and filter/creation policy. No
unrelated target, source access or alternate endpoint.

Observe the full original named checkpoint namespace against the
independent expected plan before creating anything. Only explicitly
selected and independently corroborated new checkpoint/order scope
may be initialized under existing project/stream/run-allocation
coordination and exact current guards. Do not repair missing history,
reset ordering or initialize from absence alone. Parent initialization
remains in SharedReadiness with distinct evidence and native checks.
A failed or partial local initialization requires independent
re-selection, not repetition of the same invocation. Preserve exact
prior history and governed failed retry selection; never repeat a
confirmed or unresolved delivery. Unknown shared integrity or
uncertain remote/parent/order effect stops later admission. Permit
continuation only for known contained incomplete work, independently
supervised and distinct project scope; conservatively stop for
unknown ordering or parent intent. No recovery, retry within an
invocation, source rediscovery, checkout, scanner or rollback.

Current authority checks and local storage observations do not
measure distributed fencing or prove actual external supervision.
The operator must establish and continuously enforce external
ownership, egress, deadline, retention and source observation
validity, and withdraw authority upon change. This composition
does not expand the qualified provider/parser surface or assert
live provider compatibility.

## Alternatives

- Inject unconditional guard callbacks or reuse preflight authority:
  rejected because neither establishes exact independent mutation scope.
- Infer new native scope from a response ID, missing file or name:
  rejected; actual authorized receipt provenance, current reservations,
  permanent intent and native semantic verification are required.
- Permit continuation after any different project failure:
  rejected because unresolved effects or shared protection can affect
  all work; conservative containment remains mandatory.

## Consequences

The application exposes one real independently authorized consumer
runtime for the CLI without exposing arbitrary mutation callbacks.
Explicitly selected evidence can expire or be withdrawn; missing or
contradictory state fails closed. Initialization and remote mutations
retain their existing independently inspectable durable evidence.
No production qualification or distributed fencing is established.

## Compatibility

No persisted schema or plugin protocol change. Existing adapter
factories remain compatible. The native operational runtime requires
the independent plan, evidence and new transport contract.

## Related Decisions

- [ADR-146](ADR-146-compose-independent-named-consumer-delivery.md)
- [ADR-147](ADR-147-establish-protected-named-consumer-operational-plan.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
- [ADR-149](ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md)
