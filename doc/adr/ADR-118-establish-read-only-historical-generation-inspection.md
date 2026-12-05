# ADR-118: Establish Read-Only Historical Generation Inspection

Date: 2026-12-04

## Status

Accepted

## Context

Task #160 exposes historical provenance and independent complete integrity
verification. ADR-020 distinguishes immutable generation identity from mutable
source names, ADR-115 verifies actual inventory, and ADR-117 publishes complete
generations without replacement. A directory or parsed manifest is not proof
of completed publication, authorized processing or actual file integrity.

## Decision Drivers

- Inspect historical evidence without modifying contents or namespace.
- Select independently expected identities rather than current names or latest.
- Distinguish declared observation from independently verified integrity.
- Preserve guarded, terminal-safe diagnostics and bounded traversal.

## Decision

Expose noctis generations list, show and verify. All require explicit
--storage-root, --deployment-id, --storage-id, --registry-id, --project-id,
--run-id and --confirm-quiescent. The latter is an operator assertion of
independently established protected ancestry, stable registry and report
namespace, and writer/maintenance quiescence for the entire invocation.
It does not measure quiescence, establish a lock or qualify shared storage.
Reuse ADR-064 read-only root identity and complete registry validation;
require exact project UUID membership, including archived and deleted
records. Do not compare historical provenance to mutable current source
metadata or require current processing eligibility. Unknown registry or
project fails closed; independent run identity selects an existing exact
report-run path, not a current run header or a latest reference.

Derive paths from distinct canonical non-nil UUIDs. List enumerates at
most 10,000 exact run siblings (including private objects), validates
protected directory types and reobserves the namespace. Exclude only
recognized canonical stage and quarantine names; reject unexpected or
unsafe entries. Return lexical candidate generation UUIDs, not proof
of publication, manifest validity, integrity or freshness. An existing
empty run can return no candidates; an absent run is an error.

Show and verify additionally require --generation-id, with no automatic
selection even when only one candidate exists. Reopen the exact generation
with descriptor-relative no-follow operations, same-device and permission
checks. Require exactly the report directory and the protected bounded
sibling manifest. Parse exact bytes and correlate deployment, project,
run and generation identity with independent selection. The scanner
instance is declared historical provenance, not current configuration.
Reopen and reobserve namespace metadata and exact manifest bytes
after inspection. Show accepts a valid noncanonical declaration but
labels canonical status and observed raw byte SHA-256 separately. It does
not verify report contents.

Verify requires --expected-manifest-sha256 from independently retained
trusted evidence, not the observed manifest or the output of show.
Compose ADR-115 verification with exact manifest bytes, correlated
generation and independent quiescence assertion; canonical bytes and
complete actual inventory must agree. The expected digest binds scanner
instance and all other manifest declarations. Verification fails on
missing, unsafe, extra, changed or mismatched evidence. Local metadata
observations cannot rule out concealed concurrent change.

Use version-one JSON and labeled text inspection projections, including
source, tool, plugin, configuration identity and digest, observation times,
analyzer statuses/reasons/counts and available intelligence versions.
Omit individual report paths, raw reports, scope patterns and arbitrary
error text; show inventory/artifact and scope counts. Apply ADR-058
structural guard and ASCII JSON escaping before emitting complete output.
No credential provider is consulted; opaque metadata may contain unknown
secrets. Output is sensitive trusted administrative information.

Use ADR-038 fixed diagnostics and nonzero verification failures. No
write preflight, lock file creation, registry initialization, plugin
execution, remote access, repair, deletion or evidence rewriting.
Filesystem access timestamps may change. No positive result proves
trusted origin, durable publication, current authorization, security
posture or destination eligibility. The operator must arrange applicable
coordination externally without concurrent writers or retention activity.

## Considered Alternatives

- Implicit latest or singleton selection: rejected because mutable state
  or later attempts could change the selected evidence.
- Trust a digest calculated from the selected manifest: rejected because
  simultaneous replacement of record and report could pass.
- Acquire the existing report-run lock inside the CLI: rejected because
  lock acquisition may create durable objects. Operator-established
  protection and quiescence are explicit prerequisites.
- Require current active project or current source binding: rejected
  because historical inspection is distinct from operational eligibility.
- Dump the complete manifest and raw report paths: rejected because
  ordinary inspection needs bounded provenance, not sensitive raw evidence.

## Consequences

Operators can locate historical candidates, inspect selected declarations
and independently verify complete evidence without mutation. Full
verification reads all retained bytes; there is no aggregate byte or
filesystem-call deadline. Trusted independently retained digest and
operator protection remain required. Missing or invalid registry blocks
this administrative interface; offline forensic recovery remains separate.
Local fixtures do not establish NFS durability or distributed coordination.

## Compatibility and Migration

Add a standalone CLI family and independent version-one output projection.
No changes to manifest, registry, checkpoint, storage or plugin schemas.
No operational scan or consumer invocation is added.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-064](ADR-064-establish-read-only-project-inspection-commands.md)
- [ADR-065](ADR-065-establish-uuid-keyed-project-path-and-configuration-inspection.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-115](ADR-115-establish-complete-report-inventory-construction-and-verification.md)
- [ADR-117](ADR-117-establish-exclusive-atomic-generation-publication.md)
