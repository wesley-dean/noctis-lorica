# Derived-run preparation

[ADR-161](adr/ADR-161-establish-immutable-derived-run-provenance-and-publication.md) establishes the
application preparation boundary shared by replay and rescan.

Construct a candidate through build_run_header with the distinct
new run UUID in the captured plugin identity, independently selected
current configuration snapshot, one phase (consume or scan), exact
historical inventory run/digest and the following closed derived
mapping:

| Field | Meaning |
| --- | --- |
| mode | replay or rescan |
| registry_id | Independently selected current registry UUID |
| source_run_id, source_header_sha256 | Exact original scan run/header |
| inventory_header_sha256, inventory_attempt_id | Exact original discovery header/attempt |
| project_id, scanner_instance_id | Original project and scanner |
| source_checkpoint_sha256, generation_id, manifest_sha256 | Exact original published scan evidence |
| target_instance_id | Selected consumer (replay) or scanner (rescan) |
| analyzer_id, artifact_path, artifact_sha256 | Exact original individual artifact for replay; null for rescan |
| project_configuration_sha256 | Current effective project snapshot digest |
| selection_sha256 | Independent exact mapping or scanner selection digest |

The existing header inventory field supplies the original inventory
run UUID and digest. The candidate selects a distinct new run;
the caller authenticates its complete raw digest separately.
The operation selection is independently retained nonsecret
administrative evidence with substantive current authorization,
not a plan that recursively hashes the derived header. Subsequent
execution must match the pinned selection exactly.

Call prepare_derived_run with expected storage identity and candidate,
independently retained expected digest, fresh current deployment and
loader directory, effective project and configured plugin registry
loaders, independently observed current source, original run/inventory/
generation read authorities, current integrity and quiescence, and
the full candidate authorizer. The latter receives candidate,
ResumeEvidence, current registry owner, ProjectWork, scoped context
and current observation. It must establish exact selected mapping or
configuration and reservation authority, including current restrictions.
Callbacks are bounded local observations; caller must maintain
external protection and policy stability across all acquisitions.

The only write is the exclusively reserved version-two header.
An existing UUID is a collision. Post-reservation errors and
post-publication lost authority require explicit inspection; never
repeat or delete automatically. Version-one headers remain unchanged.
A prepared run contains no checkpoints and no executable grant.
Ordinary phase execution refuses version-two records. The explicit
[replay runtime](replay.md) admits an independently authorized prepared
replay. The explicit [rescan runtime](rescan-runtime.md) admits a prepared
cross-run scan; operator-facing rescan CLI selection remains separate.
