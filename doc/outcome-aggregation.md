# Required-work operational aggregation

[ADR-101](adr/ADR-101-establish-required-work-operational-aggregation.md)
defines a pure evaluation of independently established expected work
against validated current outcome histories.

Supply the original deployment and run, expected units, and one ordered
history per recorded unit. The caller must map opaque unit tokens to
exact obligations and verify the complete expected coverage, including
phase-level/shared failures. Histories are projections of validated
events, not replacements for durable checkpoints. Validate actual
transition and reconciliation evidence before aggregation.

| Current evidence | Operational contribution |
| --- | --- |
| Validated complete | Success |
| Expected exclusion with no required obligation | Success |
| Required exclusion, failed, partial or denied | Failure |
| Pending, running or indeterminate | Failure |
| Missing required unit | Failure |
| Missing optional candidate | Absent, not a fabricated success |
| Unknown expected coverage | Failure |
| Duplicate, unexpected or malformed evidence | Application error |

~~~python
from noctis_lorica.outcome_aggregation import aggregate_outcomes

result = aggregate_outcomes(
    deployment_id=original_deployment_id,
    run_id=original_run_id,
    expected=trusted_expected_units,
    histories=validated_outcome_histories,
    plan_verified=independently_verified_coverage,
)
~~~

Only the verified plan with no failure contribution is successful.
A verified empty plan may be legitimate; never infer plan verification
from the absence of results. Recovery may satisfy current work while
retaining earlier failed or indeterminate event statuses. Preserve the
original invocation's durable failure independently. The aggregator
does not authorize or execute work, validate findings, reconcile remote
effects, publish summaries, or translate a final result to a CLI or
Jenkins status. No finding counts or severity enter the decision.

[ADR-130](adr/ADR-130-establish-managed-discovery-and-independent-scan-planning.md) composes these boundaries in
[managed discovery and independent scan planning](managed-discovery.md).

[ADR-156](adr/ADR-156-establish-structured-historical-run-summaries.md) uses this aggregation in [structured historical run summaries](run-summary.md), retaining observed checkpoint states and separate original discovery coverage.
