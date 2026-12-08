# Managed scan checkpoint evidence

[ADR-121](adr/ADR-121-establish-version-two-scan-checkpoint-evidence.md) refines
[ADR-092](adr/ADR-092-establish-durable-operation-checkpoint-transitions.md)
for managed scan execution only.

Use CheckpointStore.create with schema_version=2 and the original scan
key (phase scan, operation scan). Do not create a key for each analyzer
or use alternate operation names. Existing version-one checkpoints
retain their previous behavior and cannot be silently migrated.

1. Publish running/started intent with a fresh attempt/generation UUID
   and unresolved_evidence(expected_analyzers). Establish the protected
   report-run parent before executing the scan.
2. Independently construct the exact canonical manifest from staged
   evidence, then publish running/prepared with the same attempt/scope
   and prepared_manifest_sha256, before any final generation rename.
   Release report-run coordination before checkpoint updates; retain
   independently verified ownership and protection throughout.
3. Publish the exact prepared immutable generation through ADR-117.
   Call finish_scan with the retained checkpoint CAS digest, publication
   equal to published, and current authority/quiescence guards. The
   store independently verifies the complete generation against the
   prepared digest and records coverage and individual file references.
4. If publication or containment is uncertain, leave the attempt
   unresolved or explicitly append indeterminate with the same intent.
   Never mark it failed merely to allow retry.
5. Reconcile exact state and evidence under independently established
   authority and quiescence. A verified published manifest resolves to
   success or failed according to its declared coverage. To resolve
   no_effect, supply a separate independent no_effect verifier and the
   exact observed absent final directory below its protected existing
   parent. Unknown publication or retirement history cannot be resolved
   by observing absence alone.

Version-two checkpoint history contains normalized analyzer coverage
subordinate to the exact scan attempt. Each complete supported individual
artifact has its original report-relative path and verified digest.
No-effect or unknown coverage is not a clean scan. The checkpoint does
not authorize delivery, parse SARIF, verify future bytes, or guarantee
storage durability. In particular the existing consumer admission
still requires confirmed scan success; independent partial-analyzer
delivery requires separate governed composition.

The pure transition API validates declarations only. Use the actual
store finish_scan boundary for terminal updates. Maintain protection
and exact authority between separately acquired report-run and
run-allocation locks; do not acquire one while holding the other.
A checkpoint publication error may require inspecting actual persisted
state. Never blindly retry, erase history or reuse generation UUIDs.

[ADR-122](adr/ADR-122-establish-single-generation-managed-scan-composition.md) supplies the [single-generation managed scan composition](managed-scan.md), including the mandatory prepared-digest transition before incomplete or successful publication.

## Prepared intelligence provenance

[ADR-174](adr/ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md) retains checkpoint v2 and its exact
prepared/published manifest digest. For original configuration with the
ADR-172 prepared profile, the manifest must be v2 and each required
analyzer's intelligence_sha256 must equal the independently selected
canonical record digest, including incomplete coverage. The managed
preparation and terminal verification independently compare those pins
with immutable original intent. Historical inspection and consume-only
recovery compare the same original pins without requiring current
intelligence or freshness. No-effect attempts retain original selected
intent in the immutable run header without synthesizing a manifest.
