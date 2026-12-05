# ADR-112: Establish Stable Analyzer Stream Identity and Test Titles

Date: 2026-12-04

## Status

Accepted

## Context

Task #173 establishes the identity and display naming boundary for
recurring DefectDojo Tests before native Test resolution and import.
ADR-011 separates scanner evidence from consumer eligibility. ADR-020
and ADR-090 preserve exact generation provenance. ADR-027 requires
a stable analyzer-specific destination association and readable title.
ADR-060 already specifies a stream slot by consumer instance, scanner
instance and exact native analyzer ID within an application project.
ADR-107 records the bounded POC C Test naming and identity observations.

## Decision Drivers

- Keep mutable display titles separate from native and application identities.
- Preserve distinct scanner configuration scopes and opaque analyzer IDs.
- Detect title collisions without merging streams or silently reallocating labels.
- Avoid implying parser compatibility from a naming example.

## Decision

Define a pure immutable StreamKey within an independently selected
deployment, containing the exact consumer instance ID, project UUID,
scanner instance ID and opaque native analyzer ID. Reuse existing
registry validation and destination-stream lock vocabulary. Derive the
existing ConsumerBinding slot and LockKey without changing their schemas.
The configured scanner instance represents the stable configuration
scope: different independently configured instances are distinct
streams even when using the same plugin and native analyzer.
Source revisions, generation UUIDs, plugin versions, image digests and
effective configuration digests remain generation provenance, not new
stream identity. Changing these values must not automatically create
another Test or discard analyst decisions. Incompatible semantic scope
changes require separately reviewed compatibility, a new configured
instance where appropriate, or explicit reconciliation. Do not silently
reuse a stable instance for an unrelated scanner.

For the independently identified MegaLinter implementation, derive a
display candidate from the native analyzer ID, not a report pathname,
finding content, or remote title. Remove one leading uppercase ASCII
category followed by underscore when present. Convert ASCII uppercase
to lowercase, replace runs of non-ASCII-alphanumeric characters with
one hyphen, trim separators and prefix megalinter-. Reject an empty
slug or a title longer than 128 characters. This is a conservative
local bound, not an empirically verified provider limit. Do not
transliterate, truncate, add a fallback or automatically suffix.
Keep native IDs exact and unmodified. For example REPOSITORY_SEMGREP
maps to megalinter-semgrep, REPOSITORY_TRIVY maps to megalinter-trivy,
and REPOSITORY_TRIVY_SBOM maps to megalinter-trivy-sbom. The latter
is a distinct identity and naming example, not a supported delivery
claim. Other naming examples in the historical handoff remain
consistent with this rule.

Check candidates for collision across the complete relevant
MegaLinter stream inventory for each consumer/project context.
The caller supplies all relevant configured scanner instances and
retained or historical stream identities, not only successful
observations. Repeated exact keys are the same stream; return one
candidate per key in first occurrence order. Distinct keys yielding
the same candidate title in that context fail closed. Independent
consumer/project contexts have independent candidate namespaces.
Do not automatically merge, choose one winner or suffix a title.
An explicitly reviewed resolution is required before conflicting
streams can be delivered. The initial pure checker compares the
canonical ASCII candidates, not arbitrary provider title collation.

The result is not a reservation, remote identity, occupancy result,
authorization or proof of complete inventory. Later native Test
resolution and creation must independently verify actual remote
occupancy, parent association, existing and historical reservations,
renamed or legacy titles, cross-implementation conflicts and the
applicable shared coordination. Do not use these candidates to adopt
an unrelated Test or rename a bound Test. A title remains mutable
display metadata, not the identity of a bound object.

## Considered Alternatives

- Use the title or native analyzer name alone as the identity:
  rejected because multiple categories, scanner instances and
  normalized labels can coincide.
- Include each generation or current configuration digest in the
  stream key: rejected because routine scan or configuration changes
  must not silently replace persistent finding streams.
- Allocate numeric suffixes on collision: rejected for now because
  project-name allocation policy does not establish Test ownership
  or persistent label assignment.
- Infer parser support from a readable title: rejected by ADR-011,
  ADR-032 and the bounded POC C evidence.

## Consequences

The pure interface supplies deterministic title candidates and exact
identity for subsequent native binding work. Colliding or unrepresentable
labels block creation until explicitly resolved. Unit tests cover the
historical examples, distinct scanner and native identity, repeated
keys, and category/punctuation collisions. No actual provider name
limits, collation, remote occupancy or parser behavior are established.

## Compatibility and Migration

No existing manifest, registry, checkpoint or coordination schema
changes. Existing native associations retain their exact IDs. No
remote requests, persistence, title renaming or stream migration
operation is introduced.

## Open Questions and Follow-Ups

- Implement native Test resolution and confirmed binding publication
  in #174 with current scope and parent verification.
- Qualify provider title constraints and collation; resolve actual
  title conflicts through independently reviewed explicit policy.
- Qualify report eligibility independently of naming.

## Related Decisions

- [ADR-011](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-111](ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md)
