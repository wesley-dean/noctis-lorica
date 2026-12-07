# ADR-170: Install Reference Native Consumer Identity

Date: 2026-12-07

## Status

Accepted

## Context

The initial Yaoguai wheel installation at commit 7f0d7a5 succeeded
under CPython 3.14.4, and the operator discovered the three packaged
forge/scanner references. There is no matching DefectDojo executable
or reference manifest. ADR-152 observes every configured instance
in original run identity, and ADR-148 requires the actual installed
consumer manifest and executable digests. ADR-149 through ADR-151
already compose the native DefectDojo request, durable intent and
named-consumer runtime in the trusted application. No additional
generic ingestion implementation is needed for the bounded MVP.

## Decision

Provide the reference DefectDojo manifest with implementation ID
defectdojo, kind consumer and capability consume_sarif. Package a
real noctis-defectdojo-consumer console entry point delegating to the
existing named-consumer CLI with unchanged explicit arguments and
authority checks. The operator installs the actual generated script
and reviewed matching manifest under ADR-040. No fake executable,
unconditional success, or synthetic installation identity is accepted.

Clarify ADR-009's process contract narrowly for the reference native
consumer already governed by ADR-149–151: its installed executable is
an operator-facing native phase entry point, not a version-one generic
JSON request/response subprocess. Calling it with no arguments fails
syntax validation; it does not accept a generic plugin request from
stdin. The named-consumer runtime continues to use the native transport
and must not dispatch this entry point as a plugin subprocess.
All external executable plugin operations retain their existing
process contracts. This exception does not authorize arbitrary
in-process imports or extension of native implementations.

Preserve ADR-040/042 installation checks, run identity and exact
consumer evidence selection; no new persisted schema, capability
grammar, automatic installation, or fallback. Keep the complete
wheel environment and its dependencies operator-protected and
reviewed. The manifest and generated console-script digests alone
do not establish all imported module bytes or wheel provenance;
retain the reviewed source revision and actual wheel digest separately.

## Alternatives

- Dummy identity executable: rejected; its presence would conceal the
  absent real installation mechanism.
- Duplicate DefectDojo subprocess adapter: rejected for the initial
  scope because it would duplicate existing native transport and
  introduce new authorization and effect-reconciliation boundaries.
- Skip or weaken consumer installation checks: rejected because
  original-run and named-consumer provenance require the identity.
- A general native plugin loader or new manifest version: deferred;
  no demonstrated need for those mechanisms in the bounded MVP.

## Consequences and compatibility

The four reference installations can be provisioned from one reviewed
wheel and matching source manifests. Existing generic plugin behavior
and protected selection remain unchanged. The operator must select
the new installation before preparing a new original run; do not
rewrite established run identities to migrate them. An installed-wheel
smoke test checks discovery, identity selection, changed/missing
installation denial and actual entry-point syntax; existing authority
regressions still apply. Live DefectDojo qualification and independent
operational controls remain outstanding.

## Related Decisions

- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-037](ADR-037-establish-python-packaging-and-runtime-contract.md)
- [ADR-040](ADR-040-establish-trusted-plugin-filesystem-discovery.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
- [ADR-149](ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md)
- [ADR-150](ADR-150-compose-independently-authorized-named-consumer-runtime.md)
- [ADR-151](ADR-151-expose-independent-named-consumer-cli.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-169](ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md)
