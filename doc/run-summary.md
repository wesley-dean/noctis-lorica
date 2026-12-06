# Structured historical run summaries

[ADR-156](adr/ADR-156-establish-structured-historical-run-summaries.md) establishes the
read-only application boundary `noctis_lorica.run_summary.inspect_run_summary`.
It reuses [original resume evidence verification](resume-evidence.md)
and [required-work operational aggregation](outcome-aggregation.md).

~~~python
from noctis_lorica.run_summary import SummaryExpectation, inspect_run_summary

summary = inspect_run_summary(
    storage_identity, original_run_id,
    header_sha256=independently_retained_header_digest,
    expected=independently_selected_expectations,
    verify_plan=independent_complete_coverage_verifier,
    historical_headers=independently_selected_other_header_digests,
    inventory_attempt_id=explicit_original_attempt_or_none,
    authorize_run=independent_run_read_authority,
    authorize_inventory=independent_inventory_read_authority,
    authorize_generation=independent_generation_read_authority,
    integrity_verified=current_shared_integrity,
    quiescent=independent_writer_and_retention_protection,
)
document = summary.document()
~~~

Each expectation selects an exact CheckpointKey and a Boolean required
flag. A nonrequired expectation also needs the fixed exclusion reason
policy_excluded or not_applicable. The verifier corroborates the
complete selected expectations against the verified original evidence;
it must not derive required coverage merely from observed records.
An unverified plan may be inspected but cannot report success.
Missing expected records remain visible, and unexpected observed
records make the plan unverified. A skipped record cannot erase an
already admitted required obligation. The original managed discovery
checkpoint and immutable evidence requirements still apply.

## Version-one projection

The summary includes original run and header references, selected phases,
overall status, checkpoint status, plan_verified and discovery_complete.
The selected discovery inventory contains account and namespace-ordinal
coverage, admitted observation counts (not necessarily distinct sources),
eligible project count, availability, exclusion/failure reason counts
and project UUIDs. Historical inventory references remain distinct
from the current selection. Absent inventory is null rather than
a verified empty inventory.

Checkpoint counts distinguish missing, pending, running, success,
failed, skipped and indeterminate operations. Each operation contains
its exact checkpoint key, whether expected/required, exclusion reason,
current state, exact checkpoint digest, failure contribution, attempt
count, conservative retry context and ordered safe history. Scan
history carries observed publication/execution/outcome and expected
analyzer coverage. Unresolved analyzer evidence remains unknown.
Delivery history carries recorded binding-presence flags, artifact
digest, and whether a remote operation reference is recorded; it
does not disclose native values or artifact paths. No findings,
source URL, repository identity, raw response or credential reference
is emitted.

The version-one inventory cannot establish a historical count of new
registrations; new_registrations is null. Shared Product/Engagement
provisioning is not run-attributed in delivery checkpoints;
provisioning_outcome is null. These are limitations of retained
provenance, not claims of zero registrations or failed provisioning.

The combined status remains failure when the selected discovery
inventory is missing or incomplete, even if the observed downstream
checkpoints have succeeded. Checkpoint status independently reports
required-work aggregation. Prior failed attempts remain visible after
a later successful checkpoint. No count or severity of findings enters
the operational result.

The diagnostic projection has a 32 MiB canonical output limit in
addition to original evidence bounds. It is not persisted or
authoritative for subsequent execution. Retry context describes the
next kind of evidence review, not a retry grant. Inspection requires
independently protected storage and exact original read authority;
no source, scanner, consumer, credential lookup, state transition
or reconciliation occurs. [ADR-157](adr/ADR-157-expose-read-only-run-summary-inspection-cli.md) exposes [read-only CLI inspection](summary-cli.md).
Complete-run orchestration remains separate.
