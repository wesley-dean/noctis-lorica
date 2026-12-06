# ADR-160: Partition Required Offline CI Suite with Measured Module Weights

Date: 2026-12-05

## Status

Accepted

## Context

ADR-035 requires deterministic offline coverage and ADR-037 targets
CPython 3.11 through 3.14 with standard-library testing. The original
single suite job per version has a ten-minute limit. PR #418 required
two reruns after cancellations; PR #420's instrumented baseline
confirmed 792 tests, approximately seven minutes on three versions,
and a further cancellation on Python 3.13. Seven classes account
for roughly 86 percent of elapsed test-case time on Python 3.12.

The 100-project import-only restart fixture is intentional evidence.
Reducing its scale, bypassing independent authority verification or
substituting less representative fixtures merely to reduce duration
could weaken the tested contracts. A shorter feedback critical path
does not require less total test execution.

## Decision

Keep the canonical unsharded standard-library runner and all existing
tests and fixtures. Add optional monotonic per-case timing (including
individual setup, teardown and cleanup), per-class sums, and an
explicit three-shard selection. Discover the same complete suite in
each process. Assign complete test modules using rounded baseline
module weights, with a small case-count estimate for new/unmeasured
modules. Assign heavier modules first to the least weighted shard
with stable tie-breaking. Preserve discovery order within each
shard, including module and class fixture lifecycles.

Reject empty, duplicate or unsupported sharded suite selections and
discovery errors. Verify the exact union and nonoverlap of test
identities before executing a shard. Emit the complete partition
counts and identity digests and per-case timings in CI. Ordinary
unittest outcomes remain authoritative; timing is diagnostic.
The unsharded invocation retains standard discovery and execution.

Run three independent shard jobs per targeted Python version with
the same read-only Ubuntu runner, pinned action dependencies,
ten-minute per-job timeout and no fail-fast. Use names
test-unit-python-VERSION-shard-N, consistent with the existing
aggregate gate's check naming expression. All three must pass for
verified complete coverage on a version. Compare identity union
against the measured baseline plus explicitly added runner tests.
Report actual workflow critical path and test-step elapsed time
separately from summed job durations and runner allocation.

## Alternatives

- Extend the timeout: provides headroom but does not shorten feedback.
- Reduce the portfolio fixture or skip expensive tests: rejected.
- Cache or bypass production safety observations in tests: rejected
  without separately measured, independently reviewed justification.
- Introduce a third-party parallel test runner: unnecessary for
  module-aligned scheduling using the standard library.
- Run parallel workers on one runner: risks competing for its CPU
  and filesystem; separate CI jobs allow stronger isolation.

## Consequences

The intended benefit is lower CI wall-clock latency, not a claim of
lower aggregate CPU or serial runtime. Twelve jobs replace four;
additional runner setup, queueing, and concurrency allocation can
affect cost and observed latency. Partition weights are scheduling
hints and may be adjusted with measured evidence. New cases are
included automatically. No production behavior, existing test
assertions, test scope, or gate configuration changes.

The existing gate allows cancelled and skipped conclusions. It
remains unchanged as explicitly outside task #419; a green gate
alone is not evidence of all required shards passing. Verify every
shard's actual success before accepting the optimization.

## Verification

Use PR #420's instrumented baseline and compare actual complete
sharded CI runs on Python 3.11 through 3.14. The provisional target
is a five-minute or shorter per-version parallel test critical
path, without reducing any pre-existing test identity or changing
its assertions. Record queueing separately where observable.
No serial speedup or external integration qualification is claimed.

## Related decisions

- [ADR-035](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
- [ADR-037](ADR-037-establish-python-packaging-and-runtime-contract.md)
