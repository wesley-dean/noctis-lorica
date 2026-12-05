# Durable remote operation intent

[ADR-093](adr/ADR-093-establish-durable-remote-operation-intent.md) composes the existing
[checkpoint store](checkpoints.md) with the destination-stream lock.
The wrapper is a trusted application boundary, not a production
DefectDojo adapter or proof of remote completion.

Create and load the explicitly selected consumer checkpoint first.
Supply its exact digest, generation evidence and native bindings.
The wrapper persists running intent before either current guard or
the mutation is invoked. Both guards must independently approve the
persisted intent without mutation. Actual lifecycle, authorization,
artifact integrity, destination associations and freshness remain
trusted caller responsibilities.

~~~python
from noctis_lorica.remote_operation import RemoteOperation

wrapper = RemoteOperation(
    observed_storage, clock=trusted_clock,
    validate_plugin_settings=trusted_schema_validator,
)
result = wrapper.execute(
    key, expected_sha256=pending.sha256,
    generation=verified_generation, bindings=verified_bindings,
    authorize=current_authority_guard, freshness=current_freshness_guard,
    invoke=authorized_mutation, verify=semantic_verifier,
)
~~~

The verifier returns RemoteAssessment with outcome confirmed,
no_effect or uncertain. Confirmed requires actual validated completion;
no_effect requires independently established absence of relevant remote
effects. Optional bindings is a tuple of project, context and stream
native IDs, and remote_operation_id is optional verified metadata.
An HTTP success or rejection alone is insufficient. Unknown or invalid
assessment and invocation or verifier exceptions become indeterminate.
No raw responses or exception messages are persisted.

Inspect result.state; returned failed or indeterminate is not success.
A known failed operation requires explicit retry=True, current guards
and the same generation evidence. Confirmed success, running and
indeterminate cannot be executed again. Publication or coordination
failure requires inspection of the original durable state, never an
automatic retry.

After an interruption, use mark_abandoned with the exact running
checkpoint digest and a trusted quiescence verifier. It records
indeterminate, even if the external call might not have started.
Do not infer quiescence from lock acquisition. Remote reconciliation
is separate work; unresolved ambiguity requires operator intervention.

The stream lock covers intent, invocation and outcome; the nested
run-allocation lock protects short local transactions only. All
participants must cooperate. Shared project/context provisioning
needs its own coordination. Actual freshness implementation (#183),
remote reconciliation (#182), POC C and POC D remain necessary.
Synthetic fixtures are not evidence of installed integration behavior
or cross-host locking. No exactly-once delivery is asserted.

[ADR-094](adr/ADR-094-establish-durable-generation-and-destination-stream-ordering.md) adds mandatory concrete
[stream admission](stream-order.md) after independent guards and before
mutation. Initialize new source and stream scopes explicitly. No historical
freshness override is supported.

[ADR-109](adr/ADR-109-establish-project-scoped-defectdojo-product-provisioning.md) governs the separate [shared Product provisioning boundary](defectdojo-provisioning.md). The destination-project lock and permanent intent do not substitute for analyzer-stream ordering.

[ADR-113](adr/ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md) requires the shared project lock outside the stream
wrapper for Test resolution and initial import publication. Never acquire
project under stream. The independent verifier publishes the new registry
binding before returning a confirmed assessment; unresolved checkpoint
ordering still blocks later delivery even if the binding is durable.

## Explicit DefectDojo import recovery

[ADR-134](adr/ADR-134-establish-explicit-durable-defectdojo-import-recovery.md) defines ImportRecovery.reconcile over
TestBindings and RemoteOperation. Select the exact indeterminate
checkpoint digest, original analyzer artifact and native scope; require
independent current authority and former-owner quiescence. The shared
project lock precedes the stream lock. Require the exact retained
ordering pointer and original successful scan reservation. Confirm
only from ADR-133 evidence; publish a missing exact Test binding first,
then append reconciled_success. A separate explicitly selected verifier
may establish conclusive no-effect, corroborated by scoped native reads;
missing history or empty occupancy alone never proves absence. Append
reconciled_no_effect only after all current guards pass. The pointer
remains unchanged until the next ordinary admission resolves terminal
history. No remote mutation, implicit retry or ordering repair occurs.
