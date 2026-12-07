# Independent discovery and scan CLI

[ADR-155](adr/ADR-155-expose-independent-discovery-and-scan-cli.md) exposes the existing
[discovery runtime](discovery-runtime.md) and
[scan runtime](scan-runtime.md). Independently authenticate and protect
the authority, issuer observations, storage identity, installation,
configuration, and supervisor controls before invoking either command.
Read-only preflight is not a grant.

## Discover

```bash
noctis discover --config /etc/noctis/deployment.json \
  --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --run-id "$RUN_ID" --new-run \
  --authority /etc/noctis/authority/discover.json \
  --authority-sha256 "$DISCOVERY_AUTHORITY_SHA256" \
  --evidence-directory /etc/noctis/authority/evidence \
  --implementation my-forge=github \
  --implementation my-scanner=megalinter \
  --implementation my-consumer=defectdojo
```

The new run UUID must already be independently selected and bound to
the authority. For an existing original pending run, replace --new-run
with `--header-sha256 "$HEADER_SHA256"` and supply independently selected
authority for that exact pending state. Neither mode implicitly retries
a terminal or unresolved attempt. The new header retains downstream
phase provenance without authorizing downstream work.

## Scan

```bash
noctis scan --config /etc/noctis/deployment.json \
  --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --run-id "$RUN_ID" \
  --header-sha256 "$HEADER_SHA256" \
  --authority /etc/noctis/authority/scan.json \
  --authority-sha256 "$SCAN_AUTHORITY_SHA256" \
  --evidence-directory /etc/noctis/authority/evidence \
  --supervision-directory /etc/noctis/supervision \
  --implementation my-forge=github \
  --implementation my-scanner=megalinter \
  --implementation my-consumer=defectdojo
```

The independently authorized scan selection pins the original discovery
checkpoint, inventory, scanner and full candidate set. The supervisor
must provide the actual current observations required by ADR-154.
No command manufactures those observations, waits automatically,
re-enumerates a repository, uses a prior source workspace or invokes a
consumer. Confirmed original generations are not repeated.

Each example's plugin IDs are placeholders. Select actual installed
plugin IDs and explicitly map nonempty integration settings to the
appropriate reference schema: github, gitea, megalinter or defectdojo.
The mappings validate settings, not operational authorization.
The existing nonsecret configuration override options are supported
but the resolved result must match independently selected evidence.
Do not pass credentials on the command line.

## Results and exit status

The default --format json and optional --format text report the same
safe fields. Discovery reports schema_version, phase, run_id,
header_sha256, status, checkpoint_state, checkpoint_sha256, attempt_id,
inventory_sha256 and disposition. Status is success or failure;
disposition is complete, partial, failed or null for a verified
no-effect terminal result.

Scan reports schema_version, phase, run_id, header_sha256,
scanner_instance_id, status, portfolio_status, plan_verified, stopped,
discovery and projects. The discovery projection carries the exact
original references and disposition. Every original candidate has
project_id, eligibility, required, failed, outcome, generation_id and
checkpoint_sha256. Missing outcomes/references are null. A checkpoint
reference identifies the last positively observed record, not a
guarantee of its continued current state.

Exit 0 means required work completed, 1 means execution failure or
incomplete work, 2 means invalid syntax, and 3 means invalid or missing
required configuration/selection. Partial original discovery contributes
failure to the combined scan status even when the scan portfolio succeeds.
A failed startup or inconsistent result may have no structured output.
Inspect the exact independently selected durable state; do not infer
no effect or automatically repeat work from the exit status.

Live qualification, independent issuer authentication, former-writer
quiescence and enforcement of external controls remain separate.

For deliberately new scan work against a retained original revision, use the
separate [rescan CLI](rescan-cli.md), not ordinary scan or resume.
