# Historical generation inspection

[ADR-118](adr/ADR-118-establish-read-only-historical-generation-inspection.md) defines three standalone read-only administrative
commands. Establish protected stable storage and independently quiesce
all relevant writers, including publishers and retention/maintenance
operations, before running any command. Maintain protection throughout.
The flag asserts these prerequisites; it is not a lock or test.

Supply independently expected deployment, storage and registry identities.
Select the exact canonical project UUID (including archived or deleted
projects) and run UUID. Example Bash invocation with independently
obtained administrative values:

~~~bash
scope=(
  --storage-root "$STORAGE_ROOT"
  --deployment-id "$DEPLOYMENT_ID"
  --storage-id "$STORAGE_ID"
  --registry-id "$REGISTRY_ID"
  --project-id "$PROJECT_ID"
  --run-id "$RUN_ID"
  --confirm-quiescent
  --format json
)
noctis generations list "${scope[@]}"
noctis generations show "${scope[@]}" --generation-id "$GENERATION_ID"
noctis generations verify "${scope[@]}" --generation-id "$GENERATION_ID" \
  --expected-manifest-sha256 "$INDEPENDENT_MANIFEST_SHA256"
~~~

List returns candidate_generation_ids in lexical order, not by freshness.
Private stages and quarantined stages are excluded. An absent run fails;
an existing empty run can succeed with an empty list. Show and verify
require an explicit generation UUID even if only one candidate exists.
Neither accepts latest, source slug or arbitrary report path.

Show reports guarded declared provenance, analyzer outcomes, observation
times, image and configuration digests, canonical byte status and observed
manifest SHA-256. Paths, scope patterns and raw report contents are omitted.
An observed digest from show is not an independently trusted expected digest.
Successful show does not check actual file integrity.

Verify requires the independently retained canonical manifest digest from
trusted evidence. It compares exact manifest bytes and every original file
and directory using ADR-115, including hidden, auxiliary and empty-directory
entries. Any missing, extra, changed or unsafe evidence fails closed.
Verification success is agreement at the time of observation, not proof of
origin, durable publication, security posture or delivery eligibility.
A failed scan may have intact evidence.

Text is the default; JSON uses schema_version 1 and either candidate IDs
or a generation projection. Both escape terminal controls and use guarded
metadata. Treat output as sensitive; opaque metadata may contain unknown
secrets. Exit 0 is a completed requested observation, 1 is execution or
integrity failure, 2 is invalid syntax, and 3 is invalid required storage
configuration. No raw exception or report bytes are emitted.

No writes, lock acquisition, initialization, plugins or remote requests.
Filesystem-managed access times may change. No aggregate verification
byte quota or filesystem-call deadline is imposed. POC D is still required
to qualify shared storage.
