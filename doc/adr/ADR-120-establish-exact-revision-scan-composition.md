# ADR-120: Establish Exact Revision Scan Composition

Date: 2026-12-04

## Status

Accepted

## Context

Task #153 connects the current project eligibility guard (ADR-074),
exact isolated checkout (ADR-085), original scanner and YAML identity
(ADR-095 and ADR-096), reference scanner invocation (ADR-097 and ADR-106)
and bounded worker workspace (ADR-099). A scan is a separate consequential
operation from checkout. A successful checkout does not authorize scanning,
and an unchanged commit does not imply unchanged security intelligence.

## Decision Drivers

- Use the exact originally selected revision and generation.
- Recheck current authorization for checkout and scanning independently.
- Keep credentials and trusted control state outside scanner execution.
- Retain exact attempt evidence and workspace without assuming quiescence.

## Decision

Expose scan_exact_revision as a trusted application composition for one
already admitted ScanJob and fresh AttemptWorkspace. Require the original
run plugin identity, matching original ScannerIdentity and selected policy,
explicit checkout and scan ProjectWork requests with distinct request IDs,
admitted ConsolidatedSource and exact selected CheckoutAccess. Correlate
deployment, project, source binding, scanner instance and run/generation
identities. Reject unresolved revision and inconsistent selection before
invocation; do not resolve a branch tip or select alternate access.

Refine ADR-085 checkout_workspace to accept an optional reserved_source
path in a fresh caller-owned private attempt beneath the explicit private
scratch root. Require the direct child attempt, empty source, no existing
Git metadata/home and the existing private directory checks. Use the
same exact checkout verification and discard Git metadata/home before
yielding. In this borrowed case never remove or reuse the attempt on
success or failure. The ordinary internally allocated context manager
retains its existing owned cleanup contract. This avoids copying untrusted
checkout trees or nesting source and output in different attempts, and
matches the ADR-099 workspace ownership boundary. A worker root used for
this composition must also meet the ADR-085 private scratch policy.

For checkout and scan separately load independently current project
effective configuration and current source observation. Require exact
project and deployment identity and the original workspace root;
validate the complete deployment shape with the trusted schema
collaborator. Checkout uses the existing current guard, admitted access,
exact scoped grant and process adapter. The scanner guard rechecks active
lifecycle, current source identity and observed metadata, authorized
source scope and current configured scanner enablement. Require the
current resolved scanner policy and limits to agree with the original
job. Select the exact pinned implementation and compatible capabilities.
Build the scanner request from that same checked snapshot, original
revision, actual reserved source/output paths, independently selected
expected analyzer IDs, original pinned image/local ID and central YAML
checksum, and explicit local runtime paths. Guard the complete request
and obtain independent authorization for the full request and generation.
Registry-lock collaborators use local bounded evidence, not network calls.
Normal release is required before either consequential operation.

After the scan guard releases, independently recheck pinned local image
association and YAML checksum using the explicit selected local daemon
and validate the exact launch plan. Invoke the governed reference scanner
once using the job's bounded supervisor timeout and a separate explicit
scanner child environment. Do not pass checkout credentials, provider or
grant to that invocation. No mutable tag resolution, pull, implicit
fallback, retry, commit-only scan suppression or consumer operation.
Original image metadata is not actual tool version. Trust operator
protection of installation, roots, central configuration and daemon
authority; local observations do not fence state changes.

Return immutable ScanAttempt with original job, exact retained workspace,
eligibility and optional request/response bytes or actual application
invocation failure. Use the runner's deterministic request serialization
and revalidate returned response correlation. Never treat a successful
response as publication, or treat positive findings as operational failure.
Prelaunch or checkout errors propagate; denied/excluded scanner work
returns no request or observation. Keep actual invocation failure private
for the trusted ADR-119 diagnostic boundary; never serialize raw exception
text. Unexpected failures propagate for conservative handling. No claim
of former-writer inactivity follows any outcome. The worker/orchestrator
must independently verify quiescence after all attempts, including
failure, before trusting or preserving reports and before cleanup.
Durable checkpoints, generation publication, continuation and aggregate
run outcomes remain #165; no DefectDojo invocation occurs here.

## Considered Alternatives

- Reuse a mutable checkout or skip unchanged revisions: rejected because
  original evidence and changing tool intelligence require new attempts.
- Copy a verified checkout into another workspace: rejected because a
  second untrusted tree transfer would require independent verification
  and duplicates data; directly use the reserved source instead.
- Hold the registry lock across checkout or scanning: rejected by
  ADR-074 and the need to avoid long remote operations under coordination.
- Forward forge credential scope into scanner invocation: rejected by
  ADR-028, ADR-029 and the scanner's credential-free contract.
- Remove workspace on return or timeout: rejected because evidence may
  need preservation and daemon-owned writers may still exist.

## Consequences

A bounded worker can now compose actual exact checkout and reference
scanner invocation for one selected generation. The caller must establish
independent current evidence, authority, original identity and local
runtime protection. A retained workspace is sensitive and consumes
capacity until separately authorized cleanup; it is not a safe report
handle until quiescence is independently established. Offline fixtures
exercise composition and failure boundaries, not live integration or
daemon isolation. Shared-storage and end-to-end qualification remain
separate.

## Compatibility and Migration

The checkout function adds an optional caller-owned workspace argument;
existing callers retain automatic cleanup of owned temporary attempts.
No change to plugin wire, manifest, registry, checkpoint or configuration
schemas. No operational CLI or additional runtime dependency is added.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-011](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-085](ADR-085-establish-exact-isolated-git-checkout.md)
- [ADR-095](ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md)
- [ADR-096](ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md)
- [ADR-097](ADR-097-establish-raw-megalinter-executable-boundary.md)
- [ADR-099](ADR-099-establish-bounded-local-scan-worker-admission.md)
- [ADR-106](ADR-106-establish-empirical-megalinter-coverage-classification.md)
- [ADR-119](ADR-119-establish-incomplete-scan-diagnostic-preservation.md)
