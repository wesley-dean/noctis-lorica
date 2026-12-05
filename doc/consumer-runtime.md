# Independently authorized named-consumer runtime

[ADR-150](adr/ADR-150-compose-independently-authorized-named-consumer-runtime.md) composes
[the plan](consumer-authority.md), [current evidence](consumer-evidence.md),
[transport](consumer-transport.md), and [phase](consumer-phase.md).

Construct ConsumerRuntime with a protected ConsumerAuthorityPlan,
independent expected scope and raw digest, independently observed
StorageIdentity, independent protected authority path/digest and
evidence directory, a fresh resolved current deployment loader,
trusted settings validator and explicit live environment mapping.
The trusted clock defaults to UTC; external time, supervision,
retention, exclusive ownership, egress and deadline controls must
be independently established and maintained by the operator.

Construction selects and verifies original run/header and every
independent claim, builds exact source and native work from that
plan, and performs no remote mutation or credential lookup.
Execute once. Verify the complete named consumer checkpoint
selection before any explicit new local initialization. Missing
checkpoint or order is never initialization authority; separately
selected proof and actual current eligibility/absence are required.
Shared parent creation and initialization remain within their
governed adapter. Known failed work may retry only under exact
original evidence and current admission; unresolved effects remain
blocked. Native request scope and current evidence are checked
before every transport. New candidate native IDs must correlate
to actual authorized receipts and unconflicted reservations;
the existing native verifiers independently confirm semantics.
Unknown shared state or effects stop admission; continuation
requires current containment evidence and independently scoped
distinct projects with demonstrably contained prior work.

A runtime is single-use even when initialization or execution
fails. Inspect durable state and independently select new
authority before another invocation. No source requests,
checkout, scanning, automatic recovery or fallback.
The CLI presentation and exit status contract are separate #189.
The result is structured operational outcome, not a finding
summary, external fencing measurement or provider qualification.
