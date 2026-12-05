# DefectDojo analyzer streams and Test title candidates

[ADR-112](adr/ADR-112-establish-stable-analyzer-stream-identity-and-test-titles.md) defines the pure
StreamKey, megalinter_test_title and validate_megalinter_titles interfaces.
Select the deployment and scanner implementation independently. StreamKey
contains consumer instance, project UUID, configured scanner instance
and exact native analyzer ID; its slot and lock_key agree with the
existing registry and destination-stream coordination contracts.

| Native analyzer ID | Candidate title |
| --- | --- |
| REPOSITORY_SEMGREP | megalinter-semgrep |
| REPOSITORY_TRIVY | megalinter-trivy |
| REPOSITORY_TRIVY_SBOM | megalinter-trivy-sbom |

These examples establish display naming only, not eligibility or
compatibility. The immutable key does not contain a title, run UUID,
configuration digest or source revision. Preserve the exact analyzer
ID and per-generation provenance separately. Distinct configured
scanner instances identify distinct streams.

The candidate removes one leading uppercase ASCII category and
underscore when present, lowercases ASCII and replaces other character
runs with hyphens. Empty or longer-than-128-character candidates fail.
Supply the complete relevant MegaLinter stream inventory (including
historical and other configured instances) to the local collision
checker. Repeated exact keys collapse; distinct keys sharing a
candidate in a consumer/project context fail closed. Do not suffix
automatically, normalize identity, or infer ownership from a title.

The pure helper cannot establish inventory completeness, remote
occupancy, provider title collation, legacy or other implementation
labels, or durable title reservations. Native Test lookup and binding,
current authority and coordination remain separately governed work.

## Native Test bindings

[ADR-113](adr/ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md) defines TestPlan and TestBindings. Compose with
EngagementProvisioner and a trusted current stream authorizer. Hold
project_lock outside RemoteOperation.execute, or acquire the stream lock
inside project_lock for standalone resolve_locked. The locked methods
require both locks already held. Verify resolved shared intent, current
parent identities and exact analyzer-specific Test Type. Existing titles
may change without replacing the binding. Unbound title occupancy blocks
creation; missing is not authorization. The independent initial import
verifier calls persist_confirmed_locked with the exact running checkpoint
and confirmed assessment, including verified import-history ID. Use the
attempt UUID as initial build_id. Only after durable registry publication
return the assessment to the wrapper. A failure remains unresolved.

## Read-only import reconciliation evidence

[ADR-133](adr/ADR-133-establish-read-only-defectdojo-import-reconciliation-evidence.md) defines ImportReconciler.observe_locked. Hold project
then stream coordination, select the exact indeterminate consume_sarif
checkpoint, independent native Test and parser Type IDs and current
artifact/destination authority. The component checks native parents,
Test, complete scoped history and finding observations. The matching
build_id is the original attempt UUID. A unique history record is
activity, not completion. Optional ImportCompletion must be independently
authenticated against retained original response and complete prior
history, exact artifact/attempt and native IDs, with an explicit true
completion indicator. Without this evidence even unchanged findings
and matching history remain uncertain. Only a confirmed in-memory
assessment can support later separately governed local publication.
No no-effect inference, remote mutation or registry/checkpoint writes.

## Live initial import verification

[ADR-138](adr/ADR-138-establish-live-initial-import-completion-verification.md) adds
`ImportReconciler.observe_initial_locked` for the exact running first
import. Hold project then stream coordination and supply the actual
retained transport acceptance, independently selected original digest,
observed 3.5.400 version, instance-specific Type ID and independent
current-authority and submission-authentication callbacks. Authentication
must establish the actual exact request/artifact/response and prior
empty occupancy under external fencing. Require HTTP 201, explicit
Boolean deduplication completion, sync mode, exact build and native
identities, one initial history record and consistent affected findings.
The candidate Test must be unbound and unreserved. Recheck authority,
response and local scope before returning a confirmed assessment.
No binding or checkpoint writes, mutation, retry or no-effect inference.
The indeterminate recovery entry point is unchanged. Initial async_wait
remains unqualified; live reference-client interoperability is separate.

## Confirmed first-import composition

[ADR-139](adr/ADR-139-compose-confirmed-initial-defectdojo-import.md) adds
`InitialImporter.execute`, composing the same-storage TestBindings and
RemoteOperation. Supply independently selected current settings, exact
plan/checkpoint, original individual selection and generation, installed
version, parser Type ID, current authority, freshness, candidate authority
and independent actual submission authentication. The project lock precedes
stream coordination. Verify current parent reservations and empty title,
record and admit durable intent, then submit once using the exact-target
client and fixed policy. Independently verify the actual returned response
and native evidence; publish and read back the exact binding before
returning confirmation to the checkpoint wrapper. An uncertain response or
publication remains unresolved. No automatic retry, implicit context creation,
analyst disposition change or production compatibility claim.

## Confirmed recurring reimport

[ADR-140](adr/ADR-140-compose-confirmed-recurring-defectdojo-reimport.md) adds `RecurringImporter.execute` and the
read-only `ImportReconciler.observe_recurring_locked`. Require the
existing exclusively reserved native Test, exact original individual
selection, current authority and fresh generation, and complete prior
Test-scoped history. Submit once via the configured reimport endpoint
with async_wait and fixed conservative policy. Verify HTTP 201, literal
true completion, exact native/attempt identities and exactly one new
correlated reimport history with consistent affected findings. The
original binding is retained without registry writes or analyst mutation.
A matching completed checkpoint is historical evidence, returned without
remote submission. No automatic retry, fallback creation or live
reference-client compatibility claim.
