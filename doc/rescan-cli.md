# Explicit prepared rescan CLI

[ADR-164](adr/ADR-164-expose-explicit-prepared-rescan-cli.md) exposes the [rescan runtime](rescan-runtime.md).
First independently select and authorize the exact source revision,
current scanner configuration, new run and generation. Prepare the
immutable version-two header using [derived-run preparation](derived-run.md)
and issue the protected phase authority and supervisor observations
specified by [ADR-163](adr/ADR-163-compose-independently-authorized-cross-run-rescan.md).
This command executes the prepared run; it does not reserve a header.

```bash
noctis rescan --config /etc/noctis/deployment.json \
  --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --run-id "$NEW_RUN_ID" \
  --header-sha256 "$NEW_HEADER_SHA256" \
  --authority /etc/noctis/authority/rescan.json \
  --authority-sha256 "$RESCAN_AUTHORITY_SHA256" \
  --evidence-directory /etc/noctis/authority/evidence \
  --supervision-directory /etc/noctis/supervision \
  --implementation my-forge=github \
  --implementation my-scanner=megalinter \
  --implementation my-consumer=defectdojo
```

Use the actual installed plugin identifiers and current loader directory.
The exact original run, inventory, source revision and new generation
are selected in protected provenance and authority, not inferred from
latest state. See [phase CLI](phase-cli.md) for schema mapping and
configuration overrides. No credentials on the command line.

JSON is the default; text renders the same safe fields. Phase is scan
and mode is rescan. The top-level run and header identify the new run.
Original contains source and inventory references, including the exact
original generation and manifest. Projects contains the required new
project outcome and observed new generation/checkpoint digests, or null
when unavailable. Historical discovery is not a new execution outcome.

Exit 0 means new required work completed; 1 means incomplete or failed
execution; 2 means invalid syntax; 3 means invalid required configuration
or selection. Startup failures may have no structured output. Inspect
exact durable state after a failure; do not automatically repeat. Ordinary
scan and resume do not admit the prepared rescan. Replay is delivery,
whereas rescan creates new observations. No automatic consumption.
Offline verification does not establish live provider qualification.
