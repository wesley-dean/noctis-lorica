# Agent instructions

## Engineering governance

This repository adopts released coding standards from
[wesley-dean/coding_standards](https://github.com/wesley-dean/coding_standards).
The managed snapshot is in [doc/standards/](doc/standards/);
[.codingstandardrc](.codingstandardrc) records its concrete release and archive digest.
Applicable standards are project requirements. Accepted repository-specific ADRs
and explicit local policy may refine or supersede them. Do not edit the imported
snapshot locally. Language-specific standards apply only to maintained content
in that language; examples are illustrative unless explicitly made normative.

The repository explicitly enables three-phase development. Features are
milestones; stories and technical tasks use the applicable issue templates.
The human project owner retains approval authority. The `approved` label
authorizes only the current scope and phase. Unapproved stories remain proposed;
do not create tasks until the parent story is approved, or implement an
unapproved task. Project initialization explicitly authorized by the owner is
separate from application development. Use one PR per technical task; never
assign PRs to development milestones. Assign stories and their eventual tasks
to the feature milestone under local policy.

Read [ADR-000](doc/adr/ADR-000-capability-scope-and-epistemic-honesty.md)
and the [decision inventory](doc/adr/README.md) before changing governed work.
