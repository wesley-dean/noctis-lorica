# ADR-163: Compose Independently Authorized Cross-Run Rescan

## Status

Accepted

## Date

2026-12-06

## Context

ADR-161 establishes immutable derived-run preparation; ADR-154 composes
independently authorized scanning against same-run discovery. Task #423
must execute a deliberate new scan of an exact historical revision with
currently selected configuration and installation. A prepared header
does not authorize work, and a retained discovery result is neither a
new discovery attempt nor a grant to checkout a source.

## Decision

Provide separate RescanAuthority and RescanRuntime application entry
points. Factor the original header and inventory-selection hooks while
retaining ordinary PhaseAuthority and ScanRuntime version-one behavior.
Require the independently reserved version-two scan-only header and
exact scope, one required selected original eligible project, current
target scanner, fresh generation UUID, absent new checkpoint and
report-run parent, explicit initialization audits, and no retry audit.
Existing ordering initialization rules still govern the selected scanner.

Pin the canonical version-one rescan selection projection consisting of
mode rescan, scope without header_sha256, and the complete phase
authority selection. This contains exact scanner, project, generation,
original access reference, original discovery checkpoint/inventory,
configuration and installation digests, image and YAML identities,
expected analyzers, resources, environment references and initialization
audits. The independent controller selects and authorizes the projection
before header publication, then supplies the existing independently
issued phase evidence scoped to the actual header digest. No digest or
header alone grants authorization.

Reverify original evidence via ADR-142: retain original scan header,
exact current terminal source checkpoint, reservation, manifest and
published report tree, and selected original discovery header and
inventory attempt/digest. A source run selecting discovery requires
its exact current terminal discovery; a scan-only source may pin a
historical inventory attempt. Require the independently selected full
discovery checkpoint digest in either case. Correlate exact original
project/source identity, branch and revision. Verify current effective
project configuration and deployment snapshot against preparation pins,
using the actual independently selected loader base directory and
current configured installation. Existing source eligibility, scoped
reference and actual checkout verification remain mandatory.

Use the existing scan authority and bounded portfolio, exact revision
checkout, current scanner admission, pinned image inspection, protected
workspace, generation reservation, publication and terminal evidence
verification. No historical scanner installation or configuration is
implicitly reused. The new scan's manifest records the actual current
scanner and configuration; its header retains historical provenance.
Do not dispatch discovery, consume reports, infer latest revision, or
overwrite original evidence. A previously attempted prepared rescan
cannot be repeated by this entry point.

Require the existing current supervisor observations and the additional
rescan_original claim binding new and original generation identities,
project and original scan attempt under the new authority digest and
scope. Reverify the full original retained evidence outside mutation
locks before and after new scan execution. Reobserve exact selected
header, checkpoint and inventory identities during guarded operations
without nested acquisition. External stable retention and writer
protection are mandatory throughout, as in ADR-142 and ADR-154.
Incomplete original discovery requires independently established
containment and candidate independence.

Return original ResumeEvidence separately from the new ScanPortfolioResult.
The aggregate has the one required new scan and portfolio-integrity
obligations under the new run UUID; historical discovery outcomes are
not fabricated or counted as new work. Denied, missing, incomplete or
unverified new work cannot count as success. A changed original after
execution requires explicit inspection, not a rollback or implicit retry.

## Alternatives considered

- Fabricate a new discovery checkpoint or copy original evidence into
  the new run: rejected because it misrepresents historical execution.
- Reuse ordinary scan without a distinct prepared intent: rejected
  because it confuses new observation with recovery of original work.
- Duplicate native scanning and reservation machinery: rejected because
  it risks divergent credential, authorization and publication rules.
- Allow a mutable source revision or automatically repeat a failed
  derived attempt: rejected because it defeats exact intent and durable
  effect reconciliation.

## Consequences

No persisted schema migration, new CLI flags or consumer operations are
introduced. The independent controller must issue the new scope-specific
selection and current supervisor observations; the runtime does not
manufacture them. An unavailable selected historical revision is a
failed obligation, not permission to scan a different revision. The
runtime does not establish live provider qualification, external
fencing, or independent producer identity. CLI composition remains
task #193.

## Verification

Use actual offline Git checkout and scanner subprocess fixtures to
verify a distinct run/generation under changed permitted YAML selection,
original byte preservation, and no discovery or consumer checkpoint.
Exercise altered selection, withdrawn protection, unavailable source
and denied quiescence. Keep original phase behavior covered by the
existing offline suite.

## Related decisions

- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-161](ADR-161-establish-immutable-derived-run-provenance-and-publication.md)
