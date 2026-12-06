# Operational exit-status verification

ADR-026, ADR-033, ADR-038 and ADR-101 govern the operational result:
zero means independently established completion of required work;
one means incomplete/unavailable execution; two means syntax error;
three means invalid required configuration. All nonzero operational
results are failures for unattended execution, including configuration
or storage identity failures. This is not a finding-severity gate.

Discovery, scan, consume and run share the console translation of
OperationalStatus after their existing evidence and disclosure validation.
Explicit original-phase resume dispatches to the same boundaries.
Successful inspection with noctis summary is distinct and may describe a
failed historical run. Never derive execution success from an inspection
exit code.

The offline CLI regressions exercise complete empty scanner output,
a complete severe synthetic SARIF finding plus expected analyzer
exclusion, partial discovery with retained inventory, partial scanning
with another successful project, partial delivery with a confirmed
independent import, indeterminate delivery with separate reconciliation,
complete and partial full-run execution, and missing original evidence
or required storage identity. They verify machine-readable results,
nonzero status and safe stderr where appropriate. A missing or invalid
storage identity before execution is configuration failure (3);
missing or inconsistent original evidence during execution is failure
(1). Do not synthesize a success or an observation when no trustworthy
structured result can be emitted.

For Jenkins, preserve stdout and stderr separately, including useful
partial structured output when present. Capture the actual command exit
status without masking it through a pipe or a later successful command.
After collecting independent safe work and preserving evidence, report
FAILURE for any nonzero required invocation and notify the operator.
Never convert partial work to UNSTABLE or infer operational failure from
security severity alone. This defines the required wrapper behavior;
it is not evidence of an implemented or deployed Jenkins pipeline.

No new application policy, live integration qualification, or durable
schema is introduced by this verification task.
