# Read-only run summary CLI

[ADR-157](adr/ADR-157-expose-read-only-run-summary-inspection-cli.md) exposes the
[historical run summary application boundary](run-summary.md). Independently
authenticate the issuer, establish trusted protected ancestry and storage
integrity, and quiesce all relevant writers and retention/maintenance
operations throughout the invocation. The confirmation flag is an
administrative assertion, not a test or a distributed lock.

~~~bash
noctis summary --storage-root "$STORAGE_ROOT" \
  --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
  --run-id "$RUN_ID" --header-sha256 "$HEADER_SHA256" \
  --selection "$SUMMARY_SELECTION" \
  --selection-sha256 "$INDEPENDENT_SELECTION_SHA256" \
  --confirm-quiescent --format json
~~~

The run and digest must come from independent original evidence, not
a latest pointer or a digest calculated from an untrusted run.
Explicitly map nonempty original plugin settings using repeatable
--implementation PLUGIN=SCHEMA (github, gitea, megalinter, defectdojo).
These are local schema validators, not live plugin execution or grants.

## Protected independent selection

Provide an independently authenticated protected JSON file outside
runtime storage. Its exact raw SHA-256 is separately retained.
The version-one object has exactly these fields:

| Field | Meaning |
| --- | --- |
| schema_version | Integer 1 |
| scope | Exact deployment_id, storage_id, run_id, header_sha256 |
| issued_at, expires_at | Canonical UTC seconds timestamps; current interval no longer than 24 hours |
| historical_headers | Object mapping explicitly selected other run UUIDs to independent header SHA-256 values |
| inventory | Exact selected original run_id, attempt_id, sha256, or null for no selected inventory |
| expected_coverage | Boolean; true only for independently established complete expected obligations |
| expected | Ordered array of exact checkpoint expectations |

Each expectation contains exactly key, required and exclusion. The
key includes all nine CheckpointKey fields: deployment_id, run_id,
phase, operation, project_id, instance_id, scanner_instance_id,
analyzer_id, account_id. Use null for inapplicable optional identities.
Required is a Boolean; exclusion is null for required work, otherwise
policy_excluded or not_applicable. The expected set must be obtained
independently from original obligations, never inferred solely from
the observed files. For an original downstream-only run, supply the
exact earlier inventory and independently selected historical header.
The selected inventory must match the verified original evidence.
An expired, changed, unsafe or mismatched selection is rejected.

## Output and filters

Default text and --format json are presentations of the same
version-one console envelope. The summary member contains ADR-156's
projection; inspection reports completed independently of historical
status. Optional --project-id UUID and --analyzer-id ID restrict only
the displayed operation rows, not verification, counts, discovery
coverage, or historical operational status. Analyzer selection can
match any retained scan analyzer or exact delivery analyzer identity.
Matched operations retain their entire history. The filter object
indicates which filters were applied without echoing their raw values.

The result includes total_operations, displayed_operations,
recovered_operations, and original_invocation_status (null when
the original aggregate was not persisted). Each displayed operation
adds first_observed_terminal_state (success, failed, indeterminate,
skipped, or null), recovered_success_observed, fixed next_review,
and phase_help. The recovery count includes operations currently
successful after an earlier observed failure or indeterminate state.
This does not establish original aggregate invocation success or
authorization for any further operation.

The phase help commands describe actual implemented independent
commands. For recovery, see [resume and recovery](resume.md) and
[retry selection](retry-plan.md). No generic executable recovery
command is produced by inspection. Recovery console composition
is separate. Obtain independent current authority and exact original
effect evidence before any such operation.

Exit 0 means the requested inspection completed, even when the
historical summary status is failure. Exit 1 means unavailable or
inconsistent evidence, 2 invalid command syntax, and 3 missing or
invalid required administrative configuration. Automation must
separately inspect summary.status. The command emits no raw report,
finding details, credential references, exception text or raw
filter values. Treat opaque metadata as sensitive.

No application record is created, modified or removed by inspection.
The existing coordinator may create empty rendezvous files, and
filesystem access times may change. No plugin, credential lookup,
remote request, recovery or cleanup occurs. Local observations do
not establish independent issuer authenticity, distributed fencing
or shared-storage qualification.
