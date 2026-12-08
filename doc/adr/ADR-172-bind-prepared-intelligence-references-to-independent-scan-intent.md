# ADR-172: Bind Prepared Intelligence References to Independent Scan Intent

## Status

Accepted

## Date

2026-12-08

## Context

ADR-171 requires independently selected exact prepared intelligence for the
corrected offline scanner profile. Task #466 validates canonical snapshot
records up to 4 MiB; #467 provides dormant private preparation and mount
observation helpers. ADR-043 bounds an entire executable request to 1 MiB.
Inlining one or two complete snapshot inventories would violate that
contract. Original and derived intent must nevertheless bind the complete
metadata bytes, independently selected compatibility and freshness policy,
and actual selected roots, including when an attempted scan fails.

Task #471 establishes the reference selection before #472 establishes
the independently supervised executable handoff and #468 activates the
managed profile. It does not add another control-plane service or imply
that an operator can precompute affirmative dynamic observations.

## Decision

Introduce an optional, closed version-one `prepared_intelligence` object
in the operator-owned reference MegaLinter configuration. It contains a
positive independent free-space floor and an exact map of selected Semgrep
and/or Trivy analyzer references. Each reference pins the absolute root,
absolute digest-named metadata record path, nonzero SHA-256 of the exact
canonical record and separate expected identity and per-role schema/age
policy. Require the pinned reference image repository and explicit numeric
execution identity. Bound the canonical compact reference selection to
64 KiB. The exact required analyzer membership must match at every selected
executable project; each local image identity must match the independently
selected actual image. There is no mutable alias, fallback or partial
selection of a declared profile.

The protected metadata file is outside all selected snapshot trees and
protected runtime roots. It is retained independently by the operator
under ADR-171, with its exact digest as the basename plus .json. This is
a durable content-addressed reference, not a runtime-created copy. The
operator must protect actual ancestry and mount aliases, retain these
exact canonical records for original and failed work, and retain selected
snapshot bytes as required for admitted original execution/recovery.
The runtime does not overwrite or garbage-collect either. Local
descriptor checks reject symlinks, hard links, unsafe modes, inconsistent
mount identity and changed metadata; the byte digest and canonical
parser corroborate exact content. This does not prove continuous
protection or authenticity of the publisher.

The original version-one run header retains the full reference profile
through its existing immutable configuration snapshot. No header
schema change or duplicate durable record is required. The separately
issued scan phase authority version two repeats the exact complete profile
and pins the corresponding version-two issuer observations. Its phase
policy basis adds an independent intelligence_control_id. Compare
canonical configuration and authority selections, actual original header,
effective project policy, exact analyzer membership and image identity.
Corroborate the retained metadata and independent current freshness policy
at selected scan identity admission. Existing complete rescan selection
projection already covers every member of the new scan selection; keep
its noncircular projection and unchanged derived-header version.

The scanner request carries the original full nonsecret operator-owned
policy as it already does. The compact references fit the existing
request limit without embedding canonical record bytes or changing the
common envelope/capability versions. The existing complete request guard
compares actual request bytes against exact current configuration.
The launch-plan validator checks exact analyzer and image membership and
lexical exclusion. This only validates selected inputs; it does not
authorize a launch or demonstrate that native intelligence was used.

The corrected managed runtime and legacy raw executable refuse the new
profile until the supervised handoff and final integration are completed.
Do not enable the dormant adapter or weaken the legacy request boundary.
Actual selected tree verification, current dynamic protection and
quiescence, native results, durable manifest/checkpoint correlation and
managed activation remain obligations of #472 and #468. Historical
configuration validation is pure: no metadata file or current timestamp
is required to read it. Explicit historical retained record reads verify
the digest without requiring current intelligence. Existing version-one
authority and issuer contracts remain closed and readable for their
original scope; they cannot select the new profile.

## Alternatives Considered

- Inline entire canonical records: rejected because this violates the
  common bounded wire contract and duplicates large metadata across
  authority, configuration and executable messages.
- Increase common request limits: unnecessary for this profile and
  expands every plugin invocation boundary without a demonstrated need.
- Select mutable latest records or derive policy from observed metadata:
  rejected because it permits silent substitution or circular authority.
- Copy metadata into every generation or introduce another persistent
  database: not required when the original header and independently
  protected digest-named records are retained. Revisit only if actual
  retention evidence demonstrates a gap.
- Activate the new adapter as soon as selection parses: rejected because
  actual independent supervision, provenance and native coverage are
  not yet integrated.

## Consequences

A single protected deployment can select exact local intelligence
without a large inline request, a new network service or a schema
migration. The operator must establish actual immutable retention and
capacity. The initial profile deliberately rejects heterogeneous
per-project intelligence selection within one original scanner instance;
a separately authorized new observation may select another profile.
Current admission fails if metadata is missing, expired or mismatched.
Historical delivery and recovery do not acquire new intelligence or
revalidate old metadata against the present clock.

## Verification

Exercise compact references to records exceeding the wire limit, strict
version/member/identity/policy validation, protected retained reads,
altered files, age/expiry, path exclusion, original header and independently
issued scan selection mismatch, derived projection and fail-closed raw
launch. Historical configuration remains readable when metadata is
unavailable. Synthetic fixtures are not genuine scanner intelligence.
Actual execution and independent supervisor qualification remain separate.

## Related Decisions

- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-163](ADR-163-compose-independently-authorized-cross-run-rescan.md)
- [ADR-169](ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md)
- [ADR-171](ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md)
