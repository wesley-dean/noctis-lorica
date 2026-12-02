# ADR-001: Adopt shared coding standards and three-phase development

Date: 2026-12-02

## Status

Accepted

## Context

Noctis Lorica is a new repository derived from a general-purpose template.
The template contains ADR-000 and legacy issue and CI automation, but no
recorded shared standards release. The project owner explicitly requested
current standards and the feature/story/task planning model.

## Decision

Adopt the verified release of the shared coding standards under
`doc/standards/`, with provenance in `.codingstandardrc`. Enable the
opt-in three-phase profile. Applicable imported standards govern unless
refined by accepted local decisions; the snapshot must not be locally edited.

The project owner retains Product Owner and Technical Architect approval
authority unless delegation is explicitly recorded. Milestones represent
features; stories and eventual technical tasks are assigned to their feature
milestone under the owner's local policy. Pull requests are excluded from
development milestones. Completion of a feature is assessed by verified story
acceptance, not a raw issue-count percentage. Unapproved stories remain
proposed; no automatic branch, PR, task decomposition, or implementation is
authorized by opening a story.

Remove inherited immediate issue-branch automation and prevent inactivity
from automatically closing issues. Preserve the published standards and
historical planning evidence without automated formatting changes. Remove
the inherited Dependabot auto-merge workflow; preserve the existing Renovate
configuration and do not introduce scheduled Dependabot updates.

## Considered alternatives

Retain the generic template workflow: rejected because issue opening could
trigger implementation-shaped artifacts before approval. Adopt standards
without the opt-in profile: rejected because the owner explicitly selected
the three-phase model. Maintain a customized standards copy: rejected because
it would obscure upstream provenance and local exceptions.

## Consequences

Planning and implementation are explicitly separated. Human review is needed
before adoption and consequential work. Existing ADR-000 remains in force.
Labels, branch protection, security-update settings, and actual CI behavior
require separate verification; repository files alone do not establish them.

## Related decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md)
- [Three-phase development governance](../standards/general/three-phase-development-governance.md)
- [Development workflow governance](../standards/general/development-workflow-governance.md)
