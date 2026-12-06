# Independent managed discovery runtime

[ADR-153](adr/ADR-153-compose-independently-authorized-managed-discovery-runtime.md)
composes the ADR-152 independently protected discovery selection and
the actual ADR-130 managed discovery phase.

~~~python
from noctis_lorica.discovery_runtime import DiscoveryRuntime

runtime = DiscoveryRuntime(
    scope=independently_selected_discovery_scope,
    authority_path=protected_authority_file,
    authority_sha256=independently_retained_raw_digest,
    evidence_directory=protected_issuer_directory,
    identity=observed_storage,
    current_deployment=trusted_current_resolved_deployment,
    current_project=trusted_current_uuid_settings_resolver,
    base_directory=actual_deployment_loader_directory,
    validate_plugin_settings=trusted_schema_validator,
    environment=explicit_live_environment,
)
result = runtime.execute()
~~~

The deployment loader returns the actual current resolved deployment
document; the project resolver reads and resolves actual UUID-keyed
settings with the current trusted layers. Supply the actual deployment
loader base directory, not an inferred working directory. Startup is
read-only. Only explicit new-run or exact pending original selection is
accepted. New runs declare discovery, scan and consume in the immutable
header for later original provenance, without granting other-phase work.

The runtime invokes only independently authorized forge discovery.
Complete bootstrap claims and complete independently issued current
destination occupancy inventories supply local read-only name ports.
No consumer credential is read and no destination is modified. For new
allocation only, candidates must use the portable ASCII subset described
in ADR-153; the issuer must independently establish actual destination
syntax, complete visibility, equivalence and exclusion of competing
mutations. Unsupported names and changed/uncertain evidence are denied.
Existing name assignments and settings are preserved. The exact selected
pending recovery audit is required for prior incomplete registration;
missing established settings are not recreated.

The runtime verifies current effective project settings, complete
coverage, current registry identity and admitted references again before
immutable inventory publication. A distinct prepared-intent guard checks
the exact digest without permitting another forge grant. A returned
DiscoveryResult contains the verified checkpoint, attempt, inventory
digest and required-work history; partial and failed results are not
successful operational outcomes. On DiscoveryRuntimeError, inspect
the exact selected durable state; never infer no effect or retry.

The trusted issuer and supervisor must enforce current external controls
and revoke on change. Local protected observations do not measure
distributed fencing, remote visibility or former-writer quiescence.
Offline synthetic executable tests do not establish live qualification.
CLI exposure, checkout, scan, consumer delivery and automatic recovery
are outside this boundary.

[ADR-155](adr/ADR-155-expose-independent-discovery-and-scan-cli.md) exposes this runtime through the [independent phase CLI](phase-cli.md).
