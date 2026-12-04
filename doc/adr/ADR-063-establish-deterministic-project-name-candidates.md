# ADR-063: Establish Deterministic Project Name Candidates

Date: 2026-12-03

## Status

Accepted

## Context

ADR-014 requires stable assignments and first-free numeric suffixes for
automatic name collisions.  It leaves slug normalization, length, case,
and reserved-character rules open.  ADR-016 preserves historical
reservations and ADR-062 distinguishes explicit requests from automatic
selection.  Task #127 establishes the pure candidate selection policy;
task #128 owns coordinated occupancy and assignment.

The registry UUID is the project identity.  Human-readable names are
labels, not source identities or proof of destination ownership.

## Decision Drivers

- Produce readable, bounded, portable automatic names.
- Avoid locale-dependent slug transliteration and ambiguity.
- Resolve collisions deterministically without reallocating existing names.
- Preserve exact explicit requests and fail on conflicts.
- Separate local policy from unverified destination collation and occupancy.

## Decision

### Automatic base

Use the observed repository basename, not namespace, account, forge
installation, native ID, UUID, or full path.  Require the ADR-044
single-component source-name contract, including a 255-character limit,
no boundary whitespace, no Unicode category C characters, and no slash,
backslash or dot/parent component.

Map ASCII uppercase letters to lowercase.  Retain ASCII letters and
digits; replace every maximal run of other characters (including
punctuation, underscores, spaces and non-ASCII characters) with a
single hyphen.  Trim leading and trailing hyphens.  Do not transliterate,
Unicode-normalize or infer language-specific spellings.  If the result
is empty, use project as the base.  An invalid or missing source name is
an error, not an empty-normalization fallback.

Limit automatic names to 128 ASCII characters, including any suffix.
Truncate the base on the right and remove a trailing separator.
Generated candidates consist exclusively of lowercase ASCII letters,
digits and single interior hyphens.  These are portable reporting-name
candidates, not filesystem paths; no platform-specific device-name
semantics are implied.

### Collision selection

Accept a finite immutable tuple or frozenset of occupied name strings.
The caller must include all current and historical registry names,
including archived/deleted projects, applicable competing explicit
claims, prior allocations in the same batch, and destination occupancy.
Do not silently filter reservations based on their lifecycle or spelling.
Reject invalid collection shapes and non-string entries.

Compare names by mapping ASCII uppercase to lowercase; leave all other
characters exact.  Do not slugify existing names or strip whitespace.
This conservative local comparison protects ASCII case variants without
collapsing unrelated names such as a_b and a-b.  Destination-specific
collation, Unicode equivalence, length and syntax must be independently
validated before a consequential allocation.

Try the base first, then positive decimal suffixes -1, -2 and so on in
ascending order, without leading zeroes.  Truncate the base as necessary
for each suffix, trimming trailing hyphens before concatenation.  Choose
the first free candidate, including an available gap.  With N distinct
occupied comparison keys, no more than N+1 distinct candidates need
inspection.  Reject exhaustion rather than inventing another naming
strategy.  Existing assignments are never regenerated or renumbered;
the caller selects this function only for a new automatic assignment.

### Explicit requests

Preserve the ADR-052 opaque preferred-name declaration grammar (1–1,024
characters, without boundary whitespace or Unicode category C).
Return the exact requested spelling if it does not conflict under the
local occupied-name comparison policy.  Reject a conflict rather than
normalizing or adding a suffix.  Explicit requests are not required to
match the automatic slug grammar.  Their actual destination validity
and maximum length must be checked in the later allocation or
reconciliation boundary.  Retention of an existing assignment does not
call the new-name selector.

### Boundaries

Expose default_slug, select_automatic_name and select_explicit_name as
pure standard-library helpers.  Fixed NameAllocationError diagnostics
do not reflect source or configured name values.  No filesystem access,
registry mutation, destination operation, remote adoption, credential
resolution or authorization occurs.  The result is a candidate, not a
durable assignment.

The caller establishes stable processing order, complete occupancy and
coordination under ADR-025 before consequential use.  This policy is not
evidence of compatibility with a particular DefectDojo release or
database collation.  Later destination validation may reject a
candidate even if this local check succeeds.

## Considered Alternatives

- Including namespace or forge prefixes would reduce collisions but
  produce longer names and expose details unrelated to stable identity.
  The historical design allows basename-based names and numeric suffixes.
- Transliteration or Unicode normalization could improve some names but
  adds locale, Unicode-version and spelling-equivalence concerns.  A
  narrow ASCII rule is predictable; explicit mappings permit meaningful
  alternatives without changing project identity.
- Random or UUID suffixes would reduce coordination pressure but violate
  the requested first-free numeric ordering and readability.
- Slugifying explicit requests or existing reservations could change
  operator intent and conflate distinct destination names.
- Assuming destination uniqueness from the local comparison would
  ignore actual remote occupancy and external administrator races.

## Consequences

### Positive and expected outcome

The allocator has a small deterministic candidate space per source and
preserves explicit naming intent.  Local fixtures can verify collision
chains, gap selection, Unicode fallback, and suffix length boundaries.

### Costs and risks

Distinct source names can collapse to the same base; collision suffixes
are expected.  Names containing only non-ASCII characters may receive
project and its numeric variants unless explicitly mapped.  The local
128-character ceiling is a chosen conservative policy, not an empirical
remote limit.  ASCII-case comparison cannot detect every possible
destination equivalence.  Historical names must remain reserved even if
they do not conform to the new automatic grammar.

## Compatibility and Migration

Do not rewrite existing assigned names, historical reservations,
configuration documents or source identity.  No registry or plugin schema
changes are introduced.  Any future naming-policy change must preserve
existing allocations and receive review; destination-specific constraints
may require explicit reconciliation rather than implicit renaming.

## Open Questions and Follow-Ups

- Task #128 must assemble authoritative occupancy, serialize stable
  batch allocation and validate destination-specific constraints.
- Task #126 owns explicit reconciliation of existing allocations.
- Controlled destination evidence must establish actual compatibility,
  collation and remote conflict behavior; this task has no live effects.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-052](ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-062](ADR-062-establish-explicit-preferred-name-resolution.md)
