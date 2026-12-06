# ADR-155: Expose Independent Discovery and Scan CLI

Date: 2026-12-05

## Status

Accepted

## Context

ADR-004, ADR-005 and ADR-022 require independently executable processing
phases with exact durable inputs and no dependence on a Jenkins workspace.
ADR-038 governs console diagnostics and exit status. ADR-151 exposes the
named consumer. ADR-152 through ADR-154 establish actual independently
authorized discovery and original-inventory scan runtimes. Task #187
exposes those existing use cases without adding execution authority.

## Decision

Register noctis discover and noctis scan as separate commands. Both
require the explicit independently selected deployment, storage, registry,
run UUID, configuration file, protected authority path and raw SHA-256,
and issuer evidence directory. Discovery requires exactly one of
--new-run or --header-sha256. A new run uses the independently selected
UUID already bound to the new-run authority; the CLI does not generate
a UUID after authorization, infer the latest run, or select recovery.
Existing discovery requires the exact original header digest and pending
checkpoint selection under ADR-153. Scan requires the original header
digest and explicit protected supervision directory; original checkpoint,
inventory, scanner, project coverage and generation selections remain
in ADR-152 authority and independently issued observations. No CLI option
filters that independently selected coverage.

Reuse the existing read-only storage observation and trusted JSON
deployment loader. Reread the same explicit resolved configuration file,
apply governed nonsecret environment and runtime overrides, and load
actual UUID-keyed project documents with the original raw deployment
and all current layers. Do not use already overridden deployment
settings as the base for numeric project resolution. Use the actual
configuration loader directory for discovery snapshot capture. Validate
only explicitly selected known local reference schemas, using the same
schema vocabulary as ADR-151. No schema selection grants authority,
performs preflight, or qualifies a provider. Unknown nonempty plugin
settings fail closed. Pass the live keyed environment to the runtime
without enumeration or secret lookup at the CLI boundary.

Compose DiscoveryRuntime or ScanRuntime exactly once. Scan uses the
ProtectedScanSupervisor adapter from ADR-154 and never creates
supervision observations. All independent external supervisor and
issuer controls remain operator prerequisites. No unconditional grant,
automatic waiting, repeated discovery, consumer delivery, recovery,
or workspace reuse is introduced.

Return default JSON or equivalent text after validating the complete
safe projection. For discovery, report schema version, phase, run,
actual original header digest, overall status, checkpoint state/digest,
attempt ID, inventory digest and disposition. Corroborate the returned
terminal discovery references through a read-only exact checkpoint
load, including the header digest of a newly created run. Scan also
reports the selected scanner, combined and portfolio status, plan
verification, stopped flag, original discovery references, and each
original candidate's UUID, eligibility, required/failed flags, current
fixed outcome and last positively observed generation/checkpoint
references (null when unavailable). Include absent required work and
expected exclusions; do not serialize raw source candidates, histories,
workspace paths, configuration, credentials, findings or exception text.

Use ADR-038 statuses: zero for complete required work, one for
incomplete or failed execution, two for invalid arguments and three
for invalid required configuration or independent explicit selection.
Partial discovery remains a nonzero contribution to the combined scan
result even when its independent scan portfolio succeeds. An
unavailable or inconsistent result is not a successful result; fixed
diagnostics and nonzero status apply. No zero status establishes
security posture or external control qualification.

## Alternatives

- Generate a run UUID inside the CLI after independent authorization:
  rejected because it would not match the pinned scope.
- Add arbitrary project/scanner selection flags: rejected because they
  could contradict the independent complete selection.
- Reuse preflight or static affirmative callbacks: rejected.
- Serialize complete runtime objects: rejected at the diagnostic boundary.

## Consequences

All three independently callable phase commands are now exposed.
External authority issuance and live supervision remain necessary;
the CLI is not a supervisor or an operational release. Existing
consumer and read-only commands and durable schemas remain unchanged.
Explicit schema mappings are required for nonempty integrations.
The combined scan status deliberately preserves earlier incomplete
discovery obligations rather than reporting only current scanner work.

## Verification

Exercise actual discovery and scan runtime wiring using protected
offline synthetic fixture evidence, including new and pending discovery,
partial discovery, exact original scan without a prior workspace,
missing original run/inventory, safe output and rejected selectors.
No live provider, daemon or supervisor qualification is asserted.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-151](ADR-151-expose-independent-named-consumer-cli.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-153](ADR-153-compose-independently-authorized-managed-discovery-runtime.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
