# ADR-114: Select Scoped Native DefectDojo Multipart Transport

Date: 2026-12-04

## Status

Accepted

## Context

ADR-027 and ADR-036 require evidence-based consideration of the
existing Bash SARIF uploader before delivery implementation. Task
#177 reviews upstream v0.1.9, whose tag and main resolved to signed
commit 6675e87739029fee4a64ea6a47151f9db14ae3eb. The detailed
[compatibility assessment](../defectdojo-uploader-assessment.md)
records the source, release, governance, test and POC C evidence.
ADR-087 already establishes a scoped adapter-local standard-library
HTTP client. ADR-107 provides the bounded observed 3.5.400 import
and reimport contract; ADR-113 requires confirmed native Test binding
publication before checkpoint success.

## Decision Drivers

- Preserve stable native destination identities and independent analyzer streams.
- Send only verified immutable original individual SARIF.
- Maintain scoped credentials, bounded transport and conservative outcome semantics.
- Avoid duplicating existing upstream capabilities or changing its public contract.
- Minimize new execution surfaces and dependencies.

## Decision

Do not invoke or depend on the inspected v0.1.9 uploader for Noctis MVP
delivery. The decision follows actual incompatibilities, not its
implementation language. The maintained source uses name-based context
fields, lacks native Test selection, initial test_title, build_id and
deduplication completion mode, defaults to verified=true, passes the
token in curl arguments, and has no explicit bounded HTTP outcome
contract. A configurable endpoint, dry-run redaction, pinned artifact,
trusted explicit configuration or zero shell exit cannot independently
satisfy these gaps. The standalone upstream tool remains useful for its
documented purpose; its public interfaces and governance are unchanged.

Use the existing ADR-087 adapter-local standard-library client as the
basis for a narrowly scoped multipart extension for the approved
initial import and reimport tasks. Preserve exact authorized HTTPS
origin and path, hostname/certificate verification, scoped current
credential, no proxies, redirects, fallback or automatic retries,
bounded framing/response parsing, safe diagnostics and explicit outer
deadline. Do not weaken GET or JSON POST behavior or the forge clients.
No core vendor-specific dependency is introduced.

The multipart interface must accept only independently validated
original individual SARIF bytes and exact authorized operation fields,
not an arbitrary path, user-supplied multipart syntax, executable
configuration, generic arbitrary field injection or ambient Git
metadata. Bind the transmitted bytes to the immutable generation and
artifact digest; separately bound the artifact, encoding overhead and
response. Preserve original evidence. The later implementation must
validate concrete multipart framing, field encoding and size limits
under its reviewed task; this ADR does not establish a tested
multipart implementation or claim a provider upload limit.

Use ADR-107's observed native engagement and test_title for initial
import and native test ID for reimport. Derive current exact fields
from validated policy and intended generation; use the durable
attempt UUID as build_id under ADR-113. Closure, implicit context
creation and automated triage remain disabled. Reuse the existing
durable intent, project/stream coordination and freshness boundaries
under ADR-093, ADR-094 and ADR-113. A guarded HTTP response remains
transport evidence only. Independent semantic verification must
establish the observed completion signal and consistent native
identity and history before recording success. Missing or contradictory
evidence remains indeterminate; never blindly retry. The reference
implementation may not infer compatibility for untested reports,
versions, policies or permissions.

No upstream change is authorized by this task. If a future independently
approved upstream revision establishes equivalent native identity,
policy, credential, artifact, transport and outcome semantics while
preserving its public contract, reconsider reuse through its own
governance and a reviewed Noctis decision. Pin and independently verify
released bytes and conformance before adopting such a dependency.
Do not download mutable main or unverified runtime scripts.

## Considered Alternatives

- Pin v0.1.9 unchanged: rejected because pinning establishes provenance,
  not the missing identity, credential and outcome contract.
- Wrap v0.1.9 with constrained environment/configuration and a timeout:
  rejected because missing native fields, curl argv token exposure and
  insufficient outcome handling remain.
- Intercept curl to supply native fields and verify responses:
  rejected because the shim would become another transport while
  retaining an unnecessary shell and configuration surface.
- Extend the upstream tool first: viable future work, but would require
  separate approval, compatibility changes, release verification and
  new conformance evidence. A second HTTP implementation is not
  necessary for Noctis's immediate bounded contract.
- Wholesale rewrite of the upstream uploader: rejected as unrelated
  to Noctis's narrow reference adapter requirements.

## Consequences

The approved delivery tasks may implement the scoped multipart
extension rather than wait for upstream modifications. Noctis owns
the additional encoding and transport tests, and must retain explicit
semantic verification and empirical limitations. The upstream project
remains independent and no external runtime dependency is added.
This task documents source and release evidence only; no runtime
compatibility or live integration was established by the assessment.

## Compatibility and Migration

No code, plugin contract, registry, checkpoint, configuration or
upstream CLI changes occur in this decision. Existing independent
users of the uploader are unaffected. Later multipart changes must
retain existing ADR-087 GET/JSON behavior and require separately
reviewed tests and installed-version qualification.

## Related Decisions

- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-035](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
- [ADR-093](ADR-093-establish-durable-remote-operation-intent.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-113](ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md)
