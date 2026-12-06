# Original resume evidence verification

[ADR-142](adr/ADR-142-establish-original-resume-evidence-verification.md) composes
existing exact protected record and complete immutable report verification.

~~~python
from noctis_lorica.resume_evidence import verify_resume_evidence

observed = verify_resume_evidence(
    storage_identity, original_run_id,
    header_sha256=original_header_digest,
    expected_keys=independently_expected_keys,
    historical_headers=independent_other_run_digests,
    inventory_attempt_id=explicit_pinned_attempt_or_none,
    authorize_run=independent_run_read_authority,
    authorize_inventory=independent_inventory_read_authority,
    authorize_generation=independent_generation_read_authority,
    integrity_verified=current_shared_integrity,
    quiescent=independent_writer_and_retention_protection,
)
~~~

Use None for inventory_attempt_id only when the run selects managed
discovery. A scan-only or consumer-only run requires the exact pinned
original discovery attempt and its independently selected original header.
A pending, unresolved or recorded no-effect current discovery has no
selected published inventory. Retained earlier published attempts are
not a substitute. All current checkpoints are observed, including
failed, indeterminate and terminal records. Published scan evidence is
reverified, including earlier failed or partial generations. Consumer
references must match the original reserved scan and individual artifact.

The returned object is sensitive trusted evidence, not a work plan,
current lifecycle/authorization decision, proof of remote effects or
permission to retry. No source or consumer executes. No delivery admission
or history modification occurs. The existing coordinator may create
empty rendezvous files. Hold independent protection across lock gaps.
Retained metadata is bounded to 10,000 records, 256 MiB and 100,000
checkpoint events; existing report inventory limits apply. There is
no aggregate report byte quota or filesystem-call deadline. Current
plugin identity, scoped credentials, exact operation authorization
and explicit recovery remain separate.

[ADR-156](adr/ADR-156-establish-structured-historical-run-summaries.md) reuses this boundary for [structured historical summaries](run-summary.md), without granting execution or recovery authority.
