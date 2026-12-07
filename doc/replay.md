# Explicit immutable artifact replay

[ADR-162](adr/ADR-162-compose-explicit-authorized-immutable-replay.md) composes [derived-run preparation](derived-run.md)
with the [named-consumer runtime](consumer-runtime.md).

Prepare the distinct version-two replay run using the application boundary
in ADR-161. Select the complete one-project, one-stream named-consumer
mapping before preparation. Compute its selection_sha256 using
replay_selection_sha256 in replay_runtime: canonical JSON of schema version
1, mode replay, scope without header_sha256, consumer, current deployment
digest, and ordered project and stream rows without evidence maps and with
initialization proof values replaced by Boolean presence. All other row
fields are preserved, including the exact source artifact, native
associations, parser Type, observations and absent checkpoint selection.
The independently authorized operator selects the actual projection and
digest; the helper is not an authority issuer. After preparing the header,
authenticate and protect the actual independent plan and issuer records
using the existing consumer authority contract and the new header digest.
Select explicit checkpoint initialization; existing replay checkpoints
are rejected rather than implicitly retried.

Invoke noctis replay with the same required selectors as noctis consume
(see [consumer CLI](consumer-cli.md)), using the prepared derived run UUID,
its header digest and its independently selected plan and authority.
The plan's artifact selects the original run/generation; no source
workspace is needed. The normal consume and resume commands are not
alternative replay entry points. No force, latest, or historical override.
Equal confirmed and stale generations remain blocked.

The runtime checks original protected discovery and scan evidence, exact
current project configuration and configured installation, mapping and
current authority. It uses the existing native import/reimport selection,
scope, ordering and actual receipt verification. The JSON result retains
phase consume and adds mode replay; text identifies Replay result.
Exit 0 means complete, 1 means execution failure or incomplete work,
2 means syntax error, 3 means invalid required configuration/selection.
A failure may leave a new checkpoint or remote ambiguity; inspect exact
durable state and never infer no effect or repeat automatically.

Preparation and execution require independent administrative provenance,
current authorization, stable retention, protection and supervision.
Offline verification does not qualify actual live provider behavior.
