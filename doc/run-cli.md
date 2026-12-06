# Complete-run CLI and explicit phase resume

[ADR-159](adr/ADR-159-expose-complete-run-cli-and-explicit-phase-resume.md) exposes the
[complete application orchestrator](run-orchestration.md).
Use a trusted independently authenticated controller and supervisor.
The runtime must not have producer access to their protected records.

~~~bash
noctis run --config "$CONFIG" \
  --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --run-id "$RUN_ID" \
  --scanner "$SCANNER_ID" --consumer "$CONSUMER_ID" \
  --authority "$DISCOVERY_AUTHORITY" \
  --authority-sha256 "$DISCOVERY_AUTHORITY_SHA256" \
  --evidence-directory "$DISCOVERY_EVIDENCE_DIRECTORY" \
  --controller-id "$CONTROLLER_ID" --control-directory "$RUN_CONTROL_DIRECTORY" \
  --supervision-directory "$SCAN_SUPERVISION_DIRECTORY" \
  --implementation my-forge=github \
  --implementation my-scanner=megalinter \
  --implementation my-consumer=defectdojo
~~~

The independently selected new run UUID and discovery authority must
already agree. Plugin IDs above are placeholders. Configuration
overrides and explicit reference schema selections follow the existing
phase CLI contract. There is no latest selection or force flag.
The independent scan supervision directory uses
[ADR-154's observation contract](scan-runtime.md).

## Current run-control record contract

The independent producer publishes a protected JSON file in the
explicitly selected control directory for each required current
query. Its filename is SHA-256 of canonical query JSON plus .json.
Canonical encoding is sorted keys, compact separators, ASCII encoding
and no trailing newline, using the existing run header canonicalizer.

Every query has exactly the following fields:

| Field | Meaning |
| --- | --- |
| scope | Exact new discovery PhaseScope, including phase discovery and null header_sha256 |
| scanner | Selected scanner instance ID |
| consumer | Selected consumer instance ID |
| controller_id | Independently selected controller identity |
| discovery_authority_sha256 | Independently retained discovery authority raw digest |
| claim | Exact claim name below |
| detail | Exact structured claim detail below |

The record has exactly schema_version (integer 1), query (the complete
query), record_id, observed_at, expires_at, established (literal true)
and selection (null or the exact downstream selection). The canonical
UTC seconds validity interval must be current and at most five
minutes long. The producer must refresh or withdraw observations as
actual conditions change. The operator independently authenticates the
producer, establishes protected ancestry and prevents runtime and child
processes from modifying these records. Control and supervision
directories must not overlap runtime storage or workspace roots.
This local observer does not implement distributed writer fencing or
authenticate a remote producer.

The claims and their exact detail shapes are:

- protection: null detail; establishes actual current shared integrity
  and writer/retention protection.
- read_run: header_sha256.
- read_inventory: header_sha256 and attempt_id.
- read_generation: header_sha256 and generation, the complete
  GenerationIdentity mapping.
- handoff: phase, evidence and offers_sha256.
- coverage: evidence and expected_sha256.

Read and protection claims have null selection. Evidence is null
before discovery; otherwise it contains header_sha256, inventory_sha256
(null if unavailable), checkpoints (sorted checkpoint digests) and
manifests (sorted manifest digests). Handoff phase is discovery, scan,
consume or summary. The offers digest hashes the canonical ordered
array of DeliveryOffer dataclass mappings, including exact checkpoint
key and ArtifactReference. Offers are empty except for consumption.
The expected digest hashes the canonical ordered SummaryExpectation
dataclass mappings. The independent producer establishes the original
reference and obligation sets from trusted observations, not by
blindly affirming application queries.

Discovery and summary handoffs have null selection. Scan selection is
an object with authority_path, authority_sha256 and evidence_directory.
Consume selection has plan_path, plan_sha256 and authority (the same
three-field authority selection shape). Paths are canonical absolute
paths, digests independently retained exact raw SHA-256 values.
Coverage selection is null. The runtime pins the exact downstream
selection across repeated handoff checks; changed selection denies work.

A producer must make actual independent observations available when
requested. Noctis does not wait, poll, execute a controller command,
or generate observations. Missing, stale, mismatched or unavailable
evidence fails closed. This is a control-plane contract, not a
standalone producer implementation or operational deployment recipe.

## Explicit original phase resume

Select one original phase with its exact existing run ID and header
digest. These commands take the same arguments and use the same
independent runtime authorities as the corresponding standalone
commands:

~~~bash
noctis resume discover --help
noctis resume scan --help
noctis resume consume --help
~~~

For a specific consume-only recovery range, use the exact named
consumer options documented in [consumer CLI](consumer-cli.md), with
noctis resume consume replacing noctis consume. This does not execute
discovery or scanning. Already confirmed work is preserved by the
existing runtime. For original scanning and pending discovery use
[phase CLI](phase-cli.md) with the resume prefix; discovery cannot
accept --new-run. A multi-phase range is not supported: explicitly
select each remaining phase using fresh independent authority.
Do not replay, rescan or infer a no-effect classification from this
command. An unresolved running or indeterminate effect requires the
separately selected [recovery application boundary](resume.md) before
ordinary phase admission; generic effect reconciliation is not a
console command.

## Result

The default JSON and optional text output contain schema_version,
run_id, header_sha256 (null if not observed), status, discovery_status,
scan_status, consumer_status, stopped and summary. The summary is the
safe historical projection or null if unavailable. A phase status is
not_started, success or failure. A missing summary or incomplete
required work cannot yield overall success. Exit 0 means complete
required work; exit 1 means incomplete/unavailable execution; exit 2
invalid syntax; exit 3 invalid required configuration or selection.
The original durable records, not process exit or presentation, govern
subsequent independent recovery.
