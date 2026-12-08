# Explicit cross-run rescan runtime

[ADR-163](adr/ADR-163-compose-independently-authorized-cross-run-rescan.md) composes the
[prepared derived run](derived-run.md) and existing [scan runtime](scan-runtime.md).

Use RescanRuntime with the existing independent scan authority inputs
and the actual independently selected deployment loader base_directory.
Select one original eligible project and exact original revision,
current permitted scanner and installation, image and YAML digest,
analyzer coverage, independently authorized resource selection, fresh
generation UUID and explicit absent-checkpoint/report-parent audits.
The scanner's existing generation ledger governs whether ordering
initialization is permitted. No retry selection is accepted.

Before preparing the header, compute rescan_selection_sha256 from the
complete PhaseScope mapping and substantive phase authority selection.
The canonical projection is schema_version 1, mode rescan, scope
excluding header_sha256, and selection without further omissions. The
complete scan selection therefore includes execution_identity; changing
either numeric ID changes the prepared derived-run digest.
The independently authorized controller pins this digest in the
version-two header, then issues existing protected phase authority and
issuer evidence for that exact header. The helper does not issue authority.

The scan selection retains discovery_checkpoint_sha256 for the exact
original discovery checkpoint, inventory_attempt_id and inventory_sha256.
The historical discovery header is obtained from the immutable derived
header's inventory pins, not the new run UUID. A scan-only original source
may refer to an exact historical published inventory attempt.

In addition to existing dynamic scan supervision claims, supply current
rescan_original observations with project_id, generation (new selected
generation), related_generation (original preserved generation), attempt_id
(original scan attempt), workspace null and the new scope and authority
digest. This establishes independent current stable original retention and
writer protection; a local file check is not external fencing.

The result contains original ResumeEvidence and the new portfolio.
Aggregation belongs to the new run only and cannot infer success from
historical discovery. No source revision selection changes, original
evidence mutation, discovery execution or consumption occurs. Missing
authority, unavailable original revision, or unresolved publication
fails closed; inspect durable state, never automatically repeat.

See the [explicit rescan CLI](rescan-cli.md). Offline synthetic verification is not live
forge, daemon or scanner qualification.
