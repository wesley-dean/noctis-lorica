# Independent named-consumer CLI

[ADR-151](adr/ADR-151-expose-independent-named-consumer-cli.md) exposes the
[authorized runtime](consumer-runtime.md), using an independently selected
[plan](consumer-authority.md) and [issuer evidence](consumer-evidence.md).
The operator must independently authenticate and protect those selections,
their ancestors, clock, ownership, retention, external egress/deadline
controls and supervisor. Read-only preflight is not operational authority.

```bash
noctis consume --config /etc/noctis/deployment.json \
  --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --run-id "$RUN_ID" \
  --header-sha256 "$HEADER_SHA256" --consumer "$CONSUMER_ID" \
  --plan /etc/noctis/authority/consume-plan.json \
  --plan-sha256 "$PLAN_SHA256" \
  --authority /etc/noctis/authority/consume-authority.json \
  --authority-sha256 "$AUTHORITY_SHA256" \
  --evidence-directory /etc/noctis/authority/evidence \
  --format json
```

The reference native consumer installation uses the
[DefectDojo manifest](defectdojo-consumer-plugin.example.json) and the
wheel's noctis-defectdojo-consumer executable. That executable is an
operator entry point equivalent to noctis consume with the same options,
not a generic stdin/stdout consumer plugin. The native runtime continues
to execute the trusted application-owned transport. See
[ADR-170](adr/ADR-170-install-reference-native-consumer-identity.md).

All IDs and digests must be independently retained and verified. Never
derive an authority pin from untrusted candidate bytes. Only the explicit
credential environment binding selected by the verified plan is used for
authorized native requests; do not pass secrets in arguments. The selected
consumer's reference schema comes from the plan; nonempty other plugin
settings require explicit schema selections, for example
`--implementation my-forge=github --implementation my-scanner=megalinter`.
Supported schema names are github, gitea, megalinter and defectdojo.
Schema selection is validation only; it grants no access. Existing
configuration overrides are supported, but exact resolved settings must
match independently selected current evidence. No unrelated plugin runs.

Optional `--project UUID` requires the complete independent plan to cover
that exact project only. It cannot filter away obligations of a multi-project
plan or bypass full named checkpoint coverage. No implicit scanner,
discovery, checkout, other consumer or recovery. No source workspace
is needed. Unknown effect or missing evidence is not a new attempt.

JSON output (default) contains schema_version, phase, run_id,
consumer_instance_id, header_sha256, status, stopped, and ordered streams.
Each stream has project_id, scanner_instance_id, analyzer_id, status,
reason, checkpoint_sha256 and checkpoint_state (null when absent).
Text output conveys the same stream projection. No raw receipt or
checkpoint history, native IDs, findings, credentials or paths.
Exit 0 means complete, 1 means execution failure or incomplete work,
2 means syntax error, 3 means missing/invalid required configuration
or independent plan selection. A failed startup may have no structured
result; inspect the fixed diagnostic and durable state before selecting
new authority. Never infer remote no-effect from a process exit.
Live provider qualification and externally enforced protection remain
independent prerequisites.
