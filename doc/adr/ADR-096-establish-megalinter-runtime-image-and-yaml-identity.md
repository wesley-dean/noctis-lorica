# ADR-096: Establish MegaLinter Runtime Image and YAML Identity

Date: 2026-12-04

## Status

Accepted

## Context

Task #155 resolves the scanner inputs from ADR-095 before execution.
ADR-020 and ADR-090 require actual image and configuration digests.
A repository digest identifies a registry manifest or index, while a
local image ID identifies runtime image configuration. These identities
must not be conflated. A mutable tag and an OCI version label alone
cannot prove which scanner ran. Actual MegaLinter compatibility and
isolation remain unverified.

## Decision Drivers

- Resolve exact locally present evidence before executing untrusted analysis.
- Distinguish tag, repository digest, local image ID and declared version.
- Hash central policy bytes without interpretation or repository override.
- Reject missing, ambiguous or changing provenance without fallback.
- Keep image acquisition, execution and empirical qualification separate.

## Decision

Use an explicitly trusted read-only image inspection collaborator.
The reference local Docker CLI adapter takes a canonical absolute
trusted executable, explicit Unix daemon socket and empty protected
configuration directory. The operator owns their ancestry, stability
and daemon authority. Do not inherit Docker context or credentials,
invoke a shell, pull an image or launch a container. Select the local
daemon explicitly and project only Id, RepoTags, RepoDigests and optional
OCI image version label from image inspect. Use the existing bounded
child exchange and cleanup primitives with a per-inspect deadline,
one MiB stdout and 64 KiB discarded diagnostic bounds. The inspector
does not qualify the daemon or establish a sandbox.

Strictly decode projected JSON, reject duplicate members, malformed
or nonzero-invalid SHA-256 identifiers, ambiguous reference arrays
and recognized disclosure. A missing or empty version label is null.
A present bounded lexical OCI version label is declared metadata,
not actual executable MegaLinter version. Never copy it into the
manifest actual tool version without independent runtime evidence.

Select the exact independently configured enabled scanner using
ADR-095 and the original effective policy. For a tag, require the
exact tag in observed RepoTags and exactly one distinct valid
repository digest for the exact configured repository spelling.
For a pinned digest require its exact repository association in
RepoDigests. No repository alias inference, digest inference from
a tag, local image ID substitution for repository digest, or
automatic pull is permitted. Operators may need to use the canonical
repository spelling reported by their daemon. Reject ambiguous
multiple associations rather than choose one. Independently inspect
the resulting repository@sha256 reference and require the same
local image ID, association and version label. Preserve both
identifiers: ADR-090 image_digest receives the repository digest
hexadecimal without the sha256 prefix; the runtime execution selector
is the exact local image ID with pull disabled, on the same trusted
daemon. A repository digest may identify an index; the local image ID
distinguishes the concrete selected local image. These are observations
of runtime metadata, not independent cryptographic verification of
registry content or publisher authenticity.

Refine the central YAML observation from ADR-095 with a common
protected descriptor scope. Check path and file identity before and
after use. Hash exact original bytes in bounded chunks with a 16 MiB
limit and compare observed size and metadata. No normalization,
parsing, raw YAML retention or credential lookup occurs. Record
the selected operator configuration path as identity and lowercase
SHA-256 as its checksum. Trust the operator to maintain stable
protected ancestry and publication; unknown secrets in native YAML
are not detected by this checksum.

Return an immutable identity containing selected effective policy,
repository digest, local image ID, optional declared version and
configuration checksum. Before execution, revalidate the original
selected policy, inspect the pinned reference again and compare the
local ID, association, declared version and exact YAML checksum.
Do not re-resolve the mutable tag. This check cannot prevent later
replacement; trusted runtime composition must execute the exact
verified local image ID without pulling and must mount the exact
verified configuration bytes read-only, using stable protected
publication or a separately verified protected copy. Actual runtime
version evidence, isolation and enforcement are #152 and POC B.
No scan execution or durable record publication is performed here.

## Considered Alternatives

- Treat the image tag or local image ID as the registry digest:
  rejected because they represent different identities.
- Pull missing images automatically: rejected because acquisition is
  a separate operator-controlled trust and network decision.
- Choose an arbitrary repository digest or normalize aliases:
  rejected because ambiguous provenance must fail closed.
- Hash normalized YAML: rejected because it loses exact input evidence.
- Assert the OCI version label is the running tool version:
  rejected because labels do not establish executable behavior.

## Consequences

The scanner adapter can receive exact candidate provenance and
revalidate it without running analysis. Conservative exact spelling
and bounds can reject otherwise usable local images; report failure
rather than guess. Local inspection evidence does not establish
publisher authenticity, compatibility or daemon isolation. No actual
Docker or MegaLinter invocation was used for the offline fixtures.

## Compatibility and Migration

No deployment, manifest or checkpoint schema change. The typed identity
adds a separate local image ID and declared version for trusted execution
composition. Central preflight remains metadata-only. No dependency or
persistent-state migration is introduced.

## Open Questions and Follow-Ups

- #152 must enforce immutable local execution and exact central bytes.
- #161 and POC B must establish actual analyzer and scanner behavior.
- Image acquisition, signature verification and supported versions
  require operator policy and empirical qualification.

## Related Decisions

- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-095](ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md)
