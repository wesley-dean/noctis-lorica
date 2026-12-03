# Bounded plugin subprocess invocation

[ADR-048](adr/ADR-048-establish-bounded-plugin-subprocess-invocation.md) governs the Linux process adapter.
The adapter composes the existing registry, executable protocol and
scoped credential builder. It launches exactly one configured plugin
operation per call.

## Invocation

```python
from noctis_lorica.plugin_runner import invoke_plugin

response = invoke_plugin(
    trusted_registry,
    authorized_context,
    validated_nonsecret_request,
    run_identity=resolved_run_identity,
    working_directory=trusted_control_directory,
    nonsecret={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
    timeout_seconds=60,
    credential_id=approved_reference,
    grant=approved_grant,
    provider=trusted_provider,
)
```

The example assumes an independently authorized forge or consumer operation.
For scanner operations omit the credential inputs. Actual configuration
composition and authorization are caller responsibilities. Use an explicit
trusted control-plane working directory, not a scanned repository.
The request is serialized and validated, its scope is compared to context,
and the registry selects the exact configured instance and capability.
The selected executable is invoked directly without a shell or additional
arguments. The adapter verifies the selected installation against the resolved run identity
before obtaining the environment through ADR-047. Authenticated attempts
recheck after credential resolution. See the [identity guide](plugin-identity.md)
for new-run capture and original-record resume.

## Bounds and outcomes

The caller supplies a positive integer timeout up to 86,400 seconds;
there is no default. The existing 1 MiB request maximum applies.
Optional stdout_limit and stderr_limit can narrow the independent
16 MiB response and 64 KiB diagnostic ceilings. Both are positive integers.

Nonblocking pipe exchange bounds writes and reads concurrently. Stdin
closes after the complete request. Raw stderr is counted and discarded.
The same monotonic process deadline applies to I/O and normal exit,
including inherited-pipe waits. Group cleanup and direct-child reaping
use an additional two-second wait. Process startup may be uninterruptible;
serialization, credential resolution and response validation are outside
the process deadline. This is not a hard total-memory or wall-clock cap.

A valid correlated, operation-specific response with exit zero must
declare success. Exit one must declare partial or failure. Both incomplete
outcomes remain incomplete and are returned for explicit handling. Other
exits, transport failure, timeout, overflow, malformed output, mismatch
and failed cleanup invalidate the attempt. No implicit retry occurs.

## Trust and cleanup

Each invocation uses a dedicated Linux session/process group. Normal
SIGCHLD disposition and exclusive direct-child reaping are required.
The adapter preserves the leader PID until group cleanup, signals the
group, closes pipes, and reaps its direct child. It fails if cleanup
cannot be established. Escaped descendants and uninterruptible kernel
work are outside its guarantees; group signaling is not a sandbox or
proof of complete descendant reaping.

The adapter verifies recorded entrypoint and manifest identity under ADR-050.
It does not atomically bind the verified file to exec, establish remote
authorization, or certify the absence of secrets in payloads. The caller
maintains installation trust, quiescence and those remaining boundaries. Responses are sensitive data, not
safe log records or independent proof of remote effects. Do not log
raw exception causes or environment values.

## Verification

Run `python -I -B tests/run_tests.py`. The process tests install
synthetic executables in private temporary roots and exercise actual
discovery, instance selection, direct invocation, scoped environments,
response validation, separate output bounds, exit semantics and deadline
cleanup. No production service or real credential is involved.
The [conformance guide](plugin-conformance.md) describes the reusable
multi-kind harness and synthetic vertical slice.
