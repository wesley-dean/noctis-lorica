# Multi-forge discovery dispatch

[ADR-080](adr/ADR-080-establish-scoped-multi-forge-discovery-dispatch.md)
defines the application-level discovery dispatcher. Compose
`dispatch_discovery` with current effective ForgeConfiguration, a trusted
runtime plugin registry, a previously resolved run identity, an explicit
control directory and nonsecret environment, a scoped credential provider,
and an independent exact-request authorization collaborator.

The dispatcher visits each declared forge instance, account and namespace
in document order. Each enabled attempt receives a distinct request ID,
the exact configured implementation and only its independently granted
credential. Disabled declarations yield exclusions without plugin or
credential access. The authorizer must verify current full request,
endpoint, account and namespace authority before issuing the exact grant;
the existing runner validates request identity, protected executable
identity, child environment and correlated responses.

Results retain the exact operation context and independently validated
normalized rows. Partial and failed attempts are not complete; subsequent
independent accounts continue after localized application failures.
Shared identity, configuration mismatch or process cleanup failures stop
dispatch. No automatic retry or vendor-specific fallback occurs.

The result is in memory, not a durable inventory. It does not prove
remote coverage, authorize retention, apply repository patterns, choose
checkout credentials or reconcile registry identity. Current policy,
coverage accounting and durable run outcomes belong to later tasks.
Sequential execution is intentional. No CLI or live integration is
introduced. Run offline tests with `python -I -B tests/run_tests.py`.
