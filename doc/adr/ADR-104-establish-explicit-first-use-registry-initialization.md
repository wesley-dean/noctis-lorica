# ADR-104: Establish Explicit First-Use Registry Initialization

Date: 2026-12-04

## Status

Accepted

## Context

Task #215 provides the first explicit registry creation boundary. ADR-061
requires independently expected registry identity and distinguishes declared
first use from missing established state. ADR-055 and ADR-066 establish root
identity and cooperative exclusive registry coordination. A missing registry
cannot establish that a deployment has never held durable project identities.

## Decision Drivers

- Never replace a lost registry or overwrite existing records.
- Preserve independently retained deployment, storage and registry identity.
- Serialize competing initializers and reject ambiguous local evidence.
- Distinguish creation from recovery, without asserting multi-file atomicity.

## Decision

Provide a library operation accepting an independently verified StorageIdentity,
a canonical registry UUID selected and retained externally before creation,
and a mandatory trusted callback authorizing genuine first use of those exact
identities. The callback must establish independent absence of prior history
and exclusive maintenance authority with other phases quiesced. A UUID or
callback alone is not evidence of new state. No CLI or default authorization
is introduced.

Acquire the existing registry lock before checking emptiness and hold it
through creation, flush, reader verification and release. The operator
provisions the root marker and protected locks directory. Permit only the
root marker, locks containing the registry rendezvous file, and optional
empty config, reports and runs directories. Reject every other root entry,
including incomplete registry creation, probe remnants, unexpected lock files,
and any nonempty reserved area. Place initial operator configuration outside
the root, as ADR-055 permits, until initialization succeeds. This intentionally
conservative policy avoids classifying arbitrary existing configuration as
safe or inventing a prior-use heuristic. Recheck root and layout after
authorization. All directory access is no-follow and same-device under
ADR-061. Trusted stable layout and quiescence are preconditions; the registry
lock does not fence unrelated phase operations.

Create registry and projects using exclusive directory creation relative to
verified descriptors; flush the root and new directories. Create the exact
ADR-061 identity marker last with exclusive no-follow creation, flush its
bytes and permissions, and flush registry and root directories. Use requested
directory modes 0700, 0750 or 0770 subject to umask and inherited ACL/group
policy, and exact marker modes 0600, 0640 or 0660. This marker is create-only,
not a mutable record replacement under ADR-056. The existing reader verifies
the expected identity and empty records before success. Completion requires
normal lock release.

A failure before registry creation is rejected; once creation is attempted,
report uncertainty even if the filesystem reports an error. A crash can leave
an incomplete registry, including a partially written marker. Do not delete
or overwrite it, automatically resume, or infer that a valid marker establishes
durable completion after failure. Quiesce operations, independently reconcile
the externally retained expected identity, actual state and protected backup
history, and follow separately reviewed recovery procedures. An ordinary
repeated initialization request always fails, including for a matching UUID.
No directory or root repair, project record creation, backup restoration,
remote calls or evidence deletion is performed.

## Considered Alternatives

- Initialize automatically on read failure: rejected because storage loss
  would become a new identity namespace.
- Permit known-looking populated configuration or lock history: rejected
  because these can be surviving evidence of an established deployment.
- Publish an entire directory using ordinary rename: rejected because normal
  POSIX rename can replace an empty destination; a new no-replace directory
  publication contract is not necessary for conservative first use.
- Roll back partial creation: rejected because an uncertain filesystem
  outcome or another participant can make deletion destructive.
- Use mutable record replacement for the marker: rejected because the marker
  must never be replaced during first-use creation.

## Consequences

Local creation is inspectable and bounded by the first unexpected directory
entry. A crash may require operator intervention rather than an automatic
retry. New deployments must retain the chosen registry UUID and keep the
root pristine until successful creation. Independent first-use authority,
trusted filesystem layout and stable coordination remain essential. The
operation does not prove prior absence, detect cloned markers, establish
distributed fencing or qualify crash durability on the intended NAS.

## Compatibility and Migration

The existing registry marker and project schemas are unchanged. Existing
registries require normal read or separately governed recovery; they are
never migrated or initialized by this operation. No new dependency, CLI
or deployment schema is added.

## Verification and Follow-Ups

Offline fixtures cover valid empty creation, repeated requests, invalid
authority, changed marker, prior data, symlinks, partial creation and
concurrent local initialization. Actual shared-storage verification and
authorized backup/restore remain separate. The operational composition layer
must retain expected identity independently and establish first-use authority.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
