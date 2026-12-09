# Offline MegaLinter intelligence adapter candidate

Task #467 provides dormant preparation and observation helpers for
[ADR-171](adr/ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md).
It does not change the active scanner launch path. Task #468 must bind the
independently selected records, original and derived intent, actual launch,
current supervision and durable provenance before managed admission.

## Supported initial profile

Use the selected MegaLinter security image with the native Semgrep 1.182.1
and Trivy 0.76.1 identities and the exact independently pinned local image
ID. The operator must independently establish the actual native versions
and image compatibility. The helpers accept only the selected Semgrep and
Trivy analyzer identities, not arbitrary analyzers, mount destinations,
command-line arguments or environment selectors.

Use the [prepared-intelligence record](prepared-intelligence.md) for each
required analyzer. The independent selection includes the original root,
exact canonical record bytes, independently retained SHA-256, and canonical
independent policy. The policy is not reconstructed from the snapshot.
All original roots must be disjoint from each other and the protected
runtime locations. Independently establish actual disjointness, including
mount aliases and protected ancestry; lexical and local descriptor checks
alone do not establish that property.

The bounded native layout is:

| Role | Record schema label | Required contents |
| --- | --- | --- |
| Semgrep rules | semgrep-yaml-v1 | Only YAML rule files, optionally nested under rules/ |
| Trivy vulnerability DB | trivy-db-v2 | db/trivy.db and db/metadata.json |
| Trivy Java DB, if selected | trivy-java-db-v1 | java-db/trivy-java.db and java-db/metadata.json |

Schema labels are local contract identifiers, not upstream endorsements.
Trivy metadata is independently hashed and its actual Version, UpdatedAt
and NextUpdate are corroborated against the record. Upstream UTC timestamp
fractions are rounded down to seconds. NextUpdate is a conservative
refresh deadline for this profile, not an assertion of upstream expiry
semantics. DownloadedAt cannot substitute for upstream build freshness.
The helpers do not validate the internal database structure or authenticate
the publisher. Genuine prepared intelligence and native compatibility
must be qualified under #459.

## Private preparation and fixed launch

A fresh attempt gets one exclusive prepared-intelligence sibling directory,
outside the checkout and original report tree. Independently verify the
original records, protection and capacity before preparation. Copy only
the exact inventory with no-follow directory-relative descriptors and
exclusive creation, no hardlinks or cache sharing. Verify hashes,
ownership, modes, mount identities and inventory. Reobserve the originals
and private copies at the subsequent launch boundary. An expired,
substituted, missing or changed input refuses launch.

The original snapshots are never mounted into the scanner. The private
Semgrep rules copy is mounted read-only at /etc/noctis/semgrep-rules.
The private Trivy copy is mounted read-write at /tmp/noctis-trivy-cache.
All existing source, central configuration and report mounts, numeric
identity, fixed HOME/cache environment, network isolation, capability
drop and resource bounds are retained. The central YAML remains a
separately pinned, trusted configuration input.

The candidate explicitly selects local Semgrep rules and disables metrics
and version checking. Trivy receives a fixed private cache path, offline
dependency resolution, skipped vulnerability DB, Java DB, checks and
VEX-repository updates, skipped version checking and disabled telemetry.
The empty native Trivy configuration and ignore-file arguments are
intentional: do not silently select repository-local trivy.yaml or
.trivyignore. The operator-owned central YAML must be independently
reviewed for compatible policy, including exclusions, other vendor
selectors and configuration extensions. Existing Trivy vulnerability
and misconfiguration scope remains as defined by the pinned MegaLinter
descriptor; the embedded checks fallback and actual native behavior
remain subject to qualification.

Require an actual pinned-image Config.Volumes inspection with no declared
volumes. Docker 29.1.3 on the selected Ubuntu 26.04.1 runner omits the
unset Volumes member; direct field selection failed, while indexing the
Config map returned null for the same locally installed v10.2.0 image
(#476). Use a guarded map-index projection: absent, null or empty Volumes
is acceptable only within an available nonempty Config; reject malformed
projection, declared volumes or unsuccessful inspection. This is a
read-only compatibility observation, not scanner qualification.
Before start, inspect the exact created container's Mounts and
compare every source, destination, write role, type and propagation.
No additional mount or substituted source is accepted. Docker metadata
is corroboration, not independent proof of effective kernel mounts.
The calling runtime must retain exact-ID cleanup and separate current
supervision.

After independent former-writer quiescence, reverify the original
snapshots and the read-only rules copy. Never trust or promote the
scanner-writable Trivy cache. The returned transient observations
distinguish selected digests and corroborated mount/unchanged-original
facts from actual analyzer coverage. They do not establish that a scanner
ran, used the intelligence, or produced complete results. A failed or
interrupted preparation leaves its private stage in the attempt for
governed cleanup; the helper never deletes or reuses that stage.

The caller independently enforces the whole attempt deadline and
provides fresh UTC and protection observations. Local checks between
bounded operations cannot interrupt a blocked filesystem operation.

## Version-specific references and verification boundary

- [MegaLinter pinned native descriptors](https://github.com/oxsecurity/megalinter/blob/f2fe8c1cba37091848df3e524066c8c23ef353ed/megalinter/descriptors/repository.megalinter-descriptor.yml)
- [MegaLinter pinned Semgrep integration](https://github.com/oxsecurity/megalinter/blob/f2fe8c1cba37091848df3e524066c8c23ef353ed/megalinter/linters/SemgrepLinter.py)
- [MegaLinter pinned configuration precedence and argument parsing](https://github.com/oxsecurity/megalinter/blob/f2fe8c1cba37091848df3e524066c8c23ef353ed/megalinter/config.py)
- [Trivy 0.76.1 filesystem options](https://github.com/aquasecurity/trivy/blob/v0.76.1/docs/guide/references/configuration/cli/trivy_filesystem.md)
- [Trivy 0.76.1 air-gap requirements](https://github.com/aquasecurity/trivy/blob/v0.76.1/docs/guide/advanced/air-gap.md)

Offline regression fixtures are inert bytes, not real intelligence. No
network acquisition, scanner dispatch, new managed authorization, automated
cache lifecycle, broader scanner coverage or live qualification is introduced.
