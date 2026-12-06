# Managed discovery and independent scan planning

[ADR-130](adr/ADR-130-establish-managed-discovery-and-independent-scan-planning.md) composes the original pinned dispatcher,
registry reconciliation, immutable inventory and managed discovery
checkpoint. Supply independent current authority, stable storage,
former-writer quiescence, retention protection and incomplete-effect
containment. No callback is a fencing capability.

~~~python
from noctis_lorica.managed_discovery import ManagedDiscovery

manager = ManagedDiscovery(
    observed_storage, run_id=original_header.run_id,
    header_sha256=original_header.sha256,
    authorize=independent_header_attempt_authority,
    integrity_verified=current_integrity,
    quiescent=former_writer_and_retention_protection,
    contained=independent_incomplete_effect_containment,
    validate_plugin_settings=trusted_schema_validator,
)
result = manager.execute(
    expected_checkpoint_sha256=None,
    timestamp=trusted_timestamp_supplier,
    registry=trusted_runtime_registry,
    working_directory=protected_control_directory,
    dispatch_options=existing_dispatch_collaborators,
    reconciliation_options=existing_reconciliation_collaborators,
    authorize_retention=independent_exact_retention_authority,
)
~~~

None requests exclusive creation. An exact checkpoint digest selects
only an existing pending managed checkpoint. Running intent precedes
dispatch/onboarding; prepared digest precedes publication. Exceptions
after intent require explicit recovery; do not invoke execute again.
For a known exact terminal result, use resume with checkpoint_sha256,
attempt_id and inventory_sha256. Resume never re-enumerates or
changes the registry. An absent, stale, corrupt or unresolved result
does not authorize continuation.

Use plan_scans to reverify the published inventory and apply current
ADR-074 eligibility and independent exact candidate authority for one
original scanner. Its independently admitted required_projects may be
passed to ADR-123 together with exact job selection; each candidate
retains the original revision and scoped reference. Actual work must
recheck authority and integrity again.

Use aggregate with the exact discovery result, plan and independent
verify_plan collaborator. If supplying the scan portfolio aggregation,
verify_scan_outcomes independently verifies actual original revision,
plan and durable checkpoint evidence. Required missing or denied work
fails. Partial or failed discovery remains failed even if all admitted
scan work succeeds. This result covers only discovery and the selected
scan portfolio, not consumption, and does not execute a scanner or
implement CLI exit codes.

Offline fixtures exercise actual protected local persistence and
synthetic executable forge behavior; the successful scan result is
synthetic independently supplied aggregation, not actual scan evidence.
Actual live forge, shared-storage and operational acceptance remain
separate.

[ADR-153](adr/ADR-153-compose-independently-authorized-managed-discovery-runtime.md) supplies the [independent operational discovery composition](discovery-runtime.md) using protected phase authority, exact occupancy observations and current retention.
