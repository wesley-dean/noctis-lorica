# Offline test performance

[ADR-160](adr/ADR-160-partition-required-offline-ci-suite-with-measured-module-weights.md) governs the
performance work in #419. All pre-existing test cases and fixtures,
including the 100-project import-only restart, remain in the
canonical required offline suite.

## Measured serial baseline

[PR #420's instrumented baseline](https://github.com/wesley-dean/noctis-lorica/actions/runs/47597533721)
reported the following actual suite durations:

| Python | Completed tests | Elapsed seconds | Conclusion |
| --- | ---: | ---: | --- |
| 3.11 | 792 | 418.438 | Success |
| 3.12 | 792 | 442.357 | Success |
| 3.13 | 720 | 597.725 (completed case sum) | Cancelled |
| 3.14 | 792 | 421.067 | Success |

The cancelled duration is not a full suite measurement. PR #418
also required reruns of 3.11 and 3.13. The largest measured module
on 3.12 was the 100-project import-only portfolio at 107.038
seconds; complete-run CLI 63.274, consumer runtime 59.202, consumer
CLI 45.120, run orchestration 44.640, scan runtime 36.211 and phase
CLI 24.446 seconds. Together these seven classes consumed about
86 percent of the measured case time. Runner variability is
observed; its infrastructure cause has not been established.

## Execution and partition

The unsharded canonical invocation still runs the complete suite:

~~~bash
python -I -B tests/run_tests.py --timings
~~~

For the explicit CI partition, run each of these in independent
processes or jobs using the same interpreter and checkout:

~~~bash
python -I -B tests/run_tests.py --timings --shard 1
python -I -B tests/run_tests.py --timings --shard 2
python -I -B tests/run_tests.py --timings --shard 3
~~~

The partition uses complete module groups, preserving discovery
order within a shard. The measured heavy-module weights in the
runner are hints; unknown modules use their case counts. Every
discovered identity must be assigned exactly once. The runner
reports NOCTIS_SHARD_PLAN (full count/digest and three counts/digests),
NOCTIS_TEST_TIMING and NOCTIS_CLASS_TIMING. The plan digest is the
SHA-256 of the sorted test identity array encoded as compact ASCII
JSON. The case timing includes setup and cleanup but not class or
module fixtures outside individual case execution. Standard suite
elapsed time includes these.

Applying the partition algorithm to the three completed baseline
logs predicts the following case-time sums in seconds (the two
additional partition-regression cases are included in predicted
counts but have no measured durations yet):

| Python | Shard 1 | Shard 2 | Shard 3 |
| --- | ---: | ---: | ---: |
| 3.11 | 147.4 | 131.8 | 139.1 |
| 3.12 | 147.4 | 144.2 | 150.8 |
| 3.14 | 142.1 | 136.0 | 143.0 |

Predicted counts are 269, 327 and 198 (794 total). These are
scheduling estimates, not observed sharded execution results.
Verify actual identities and elapsed durations against the baseline.
Queue time and setup overhead are distinct from test execution.

## Review and maintenance

Verify all twelve matrix jobs succeeded; compare per-version
partition plans and the disjoint union of actual executed test
identities against the complete baseline plus added runner cases.
A cancelled or missing shard is incomplete evidence even if the
existing separate aggregate gate accepts its check conclusion.
Do not automatically retry or widen the timeout to conceal
performance regression.

The provisional target is at most five minutes for the parallel
per-version suite critical path. Actual optimized timings remain
to be measured. Sharding consumes additional runner slots and
setup overhead and does not inherently reduce total serial or CPU
work. If future profiling identifies a genuine algorithmic or
fixture bottleneck, propose bounded changes preserving the
tested contracts and compare repeatable before/after evidence.
