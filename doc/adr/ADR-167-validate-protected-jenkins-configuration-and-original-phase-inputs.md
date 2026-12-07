# ADR-167: Validate Protected Jenkins Configuration and Original Phase Inputs

Date: 2026-12-06

## Status

Accepted

## Context

Task #429 implements the structural and local protected-input checks
required by ADR-102/103 after the original phase CLIs and independent
handoff design (ADR-151/155/166). These checks must not create a second
authority or determine live controller, runner or storage compatibility.

## Decision

Provide a trusted external Python helper under jenkins/, using the
matching portable application's bounded protected JSON reader and
existing identity and path validators. Do not add Jenkins dependencies
to the installed application package. Load an explicitly selected
canonical absolute path, reject a resolved path mismatch, and require
the existing protected regular-file ownership and write-mode checks.
Trusted stable ancestry and selection remain operator prerequisites.
Reject disabled configurations, noninteger/unsupported versions,
unknown or duplicate members, invalid identities, noncanonical paths,
duplicate full job names and ambiguous credential references, Jenkins
IDs or reserved environment names. Limit binding and schema-selection
arrays to 1000 entries. No credential value is read or resolved.

Reserve the illustrative tokens example, placeholder, changeme,
replace-me, todo and tbd, and the prefixes example-, placeholder-
and replace-me- at the documented token boundaries. Reject those
placeholders and angle-bracket substitution markers. This is a
bounded lexical check, not proof that every real-world value is
correct. Full job names have nonempty slash-separated components;
runner labels are bounded explicit strings. Cron is one lexical
five-field numeric/H Jenkins expression or @daily/@midnight;
reject multiline schedules and embedded timezone directives.
Require a separately explicit timezone available in local zoneinfo.
Actual Jenkins cron validity, nightly cadence, timezone database,
label semantics, job existence and protection remain independent
qualification requirements. No trigger or scheduler API is called.

Validate an in-memory original-phase projection obtained from the
independently authenticated handoff or manual operator selection.
This is not a new wire or authority schema. A trusted caller fixes
the child phase; the explicit dispatch RUN_ID and deployment,
storage and registry identities must exactly match the independent
projection and protected configuration. Discovery explicitly selects
new (UUIDv4 candidate, no header digest) or pending (exact header
digest); scan and consume require original mode and exact header.
All require explicit authority path, raw digest and evidence
directory; scan requires supervision; consume requires the named
instance and plan path/digest. A consume-only project restriction
is null or an exact UUID and remains subject to the complete
independent plan requirement. Schema selections are explicit,
known, unique and bounded. Zero digest placeholders are invalid.

Return the configured full job name, configured label and an immutable
argument vector for the corresponding existing CLI command. The vector
does not contain the executable or any credential-delivery capability.
Do not accept arbitrary commands, executable paths, job/label overrides,
runtime flags or credentials in the projection. Do not execute a shell,
generate a run identity, read authority bytes, or derive digests from
candidate files. Use fixed safe diagnostics for invalid inputs.
The application must still check actual protected authority, exact
current configuration, original durable evidence, storage identity
and operational supervision. ADR-165/166 delivery and handoff
transport and actual job execution remain separate tasks.

## Alternatives

- Reuse unrestricted Jenkins parameters or arbitrary CLI strings:
  rejected because they permit selection and command substitution.
- Add Jenkins-specific settings to the application configuration:
  rejected under ADR-102.
- Treat lexical validation or a locally known timezone as qualification:
  rejected because installed Jenkins behavior must be observed.
- Read or issue authority as part of this helper: rejected because
  independent control-plane provenance is separate from input syntax.

## Consequences

The parent and child can share a narrow validated input interface
without adding scheduler dependencies or a second grant. The explicit
selection and local timezone checks require trusted tooling and a
provisioned timezone database. Actual placement, runtime identity,
external credential delivery, independent authentication, live
supervision and protected deployment remain prerequisites.

## Compatibility

No change to application deployment or persisted authority, checkpoint,
manifest or plugin schemas. The existing disabled example remains
disabled. The helper has no operational CLI and does not change
standalone phase behavior. Future handoff records must be separately
reviewed under ADR-166.

## Verification

Use canonical offline unittest discovery to exercise protected files,
disabled and malformed configuration, duplicate members and routing,
placeholder and identity rejection, exact new and pending discovery,
scan and consume argument mapping, missing and extra selectors,
no implicit phase and no state mutation. The tests use synthetic
metadata only; no Jenkins or remote provider is invoked.

## Related Decisions

- [ADR-102](ADR-102-establish-jenkins-deployment-configuration-boundary.md)
- [ADR-103](ADR-103-establish-scoped-jenkins-credential-binding.md)
- [ADR-151](ADR-151-expose-independent-named-consumer-cli.md)
- [ADR-155](ADR-155-expose-independent-discovery-and-scan-cli.md)
- [ADR-165](ADR-165-establish-scheduler-neutral-per-operation-credential-delivery.md)
- [ADR-166](ADR-166-establish-independent-jenkins-authority-and-supervision-handoff.md)
