# ADR-161: Establish Immutable Derived Run Provenance and Publication

Date: 2026-12-06

## Status

Accepted

## Context

ADR-024 distinguishes deliberate historical consumption and new
observation from completing original work. The existing consumer
runtime can reference another run's artifact, but its ordinary
selection does not record explicit replay intent. ScanRuntime
assumes a same-run managed discovery checkpoint. Tasks #192 and
#193 require an independent derived-run preparation contract
(#422) before execution; #423 supplies cross-run scanning.

ADR-091 already reserves a run UUID and publishes one immutable
header. Separately writing an intent sidecar would introduce an
interruption gap and complicate ADR-141's closed run namespace.

## Decision

Retain version-one header bytes and semantics. Extend ADR-091 with
version two: the identical fields plus a closed derived object
containing the mode, registry UUID, original scan run/header,
original inventory header/attempt, project UUID, source scanner,
exact source checkpoint and generation/manifest digest, selected
target instance, analyzer/artifact pins (replay only), exact current
project configuration snapshot digest and independently retained
operation selection digest. The existing inventory reference pins
the original inventory run and digest. The existing configuration
and plugin snapshots record the newly selected actual deployment
and installation, scoped to a distinct new run UUID.

Replay is a single-project, single-individual-artifact consume-only
run. Rescan is a single-project scan-only run with no artifact
delivery fields. Both require a retained published original scan
generation and the exact retained inventory selecting its source
and revision. Replay additionally requires the exact current
successful source scan checkpoint and complete individual analyzer
artifact. Rescan may select a published failed/partial observation.
Do not substitute a previous successful attempt for the current
source checkpoint or an earlier inventory for an unresolved current
discovery. The initial contract does not select a source with no
published original scan generation. No implicit latest, force,
historical freshness override or cross-deployment selection.

The independent controller selects and authenticates the entire
candidate header and raw digest. The selection digest refers to the
separately retained independently authorized exact mapping (replay)
or scanner/configuration selection (rescan). It does not hash a
later execution authority record that itself contains the new header
digest. The controller must establish the selection's substantive
meaning and permission, not merely affirm candidate-supplied hashes.
Its bounded current authorization receives the complete candidate,
observed original evidence, current owner, work and scoped source
observation. Future execution must verify the exact selection
against the durable digest and current authorization, including
native mapping or scan-specific inputs. A header is not a grant.

prepare_derived_run reuses ADR-142 read-only protected verification
of the exact selected original run, including cross-run inventory
reference where applicable. Correlate inventory project/source and
revision with the selected published manifest and current exact
source checkpoint. Require current actual deployment configuration,
plugin identity capture and effective project configuration to
match the candidate pins. Reuse ADR-074 current lifecycle, policy
and source eligibility checks and separate full candidate authority.
No discovery, checkout, scan, remote request or credential resolution
occurs. Callers independently enforce stable original retention,
shared integrity, writer and current policy protection throughout
separate acquisitions, with bounded local callbacks.

Publish the authorized header through RunStore.create as the sole
write, retaining the existing exclusive reservation and atomic
single-record publication contract. Recheck current scope,
configuration, installation and authority after publication. If
post-publication reobservation fails, return an indeterminate
preparation error; inspect the exact reserved run, never infer no
effect or automatically repeat. A collision remains a collision
even for identical bytes. New provenance does not overwrite
historical records.

Constrain version-two checkpoint scope to the selected project,
target and exact scan or consumer stream operation. The ordinary
PhaseAuthority and ConsumerRuntime reject version-two execution
until separately governed explicit derived-run composition admits
the exact mode and execution selection. No automatic consumption,
remote mutation or historical ordering bypass is introduced.

## Alternatives

- Separate intent file: rejected due to additional publication
  ambiguity and unknown namespace entries.
- Reuse the original run identity: rejected because deliberate new
  operation intent differs from original recovery.
- Derive downstream authorization from successful verification:
  rejected; independent current permission remains mandatory.
- Permit generic historical override: rejected under ADR-024 and
  existing destination ordering governance.

## Consequences

Version-two readers must understand the closed extra field; older
version-one-only readers reject these records rather than silently
interpret them. No version-one record is migrated. Derived
preparation deliberately does not establish provider qualification,
actual source availability, delivery freshness or distributed fencing.
Those and the exact execution selection are governed downstream.
The preparation API is not an operator-facing executable command.

## Verification

Use the actual offline synthetic discovery and scanner fixture with
protected registry, inventory, checkpoint, report and reservation
stores. Verify distinct replay/rescan header publication, original
byte preservation, exact scope restrictions, invalid pins and
revoked authorization, tampering and interrupted reservation.
No live integration or derived execution qualification is asserted.

## Related Decisions

- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
- [ADR-143](ADR-143-compose-explicit-original-run-resume-and-recovery.md)
