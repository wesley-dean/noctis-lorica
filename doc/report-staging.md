# Verbatim scanner report staging

[ADR-098](adr/ADR-098-establish-descriptor-relative-verbatim-report-staging.md) defines the trusted local copy boundary.
Supply an independently observed storage root and generation identity,
the original canonical absolute megalinter-reports directory outside
persistent storage, and a fresh explicit staging UUID. Provision the
existing reports/project UUID/run UUID parent independently. The
caller owns source workspace isolation, trusted ancestry, current
authority and applicable coordination.

~~~python
from uuid import uuid4

from noctis_lorica.report_staging import stage_report_tree

staging_id = str(uuid4())
staged = stage_report_tree(
    observed_storage, generation, original_reports,
    staging_id=staging_id, quiescent=trusted_quiescence_verifier,
)
~~~

The guard must establish that no scanner or former writer can continue,
including daemon-owned containers. It must not mutate the source.
The adapter checks it before copying and again before return. A
successful handle identifies a private .noctis-stage-<staging UUID>
directory beside the future generation, with a megalinter-reports
child. No generation is published.

All original paths and regular-file bytes are copied, including
aggregate SARIF, logs, SBOMs, hidden and auxiliary files and empty
directories. Names are not normalized. Unsafe lexical names, symlinks,
hardlinked files, special objects, changed source metadata and
different source devices fail closed. Same-device bind mounts and
concealed concurrent changes cannot be ruled out by local checks;
maintain an isolated quiescent source. Reads can update access time.
Destination directories and files are private (0700 and 0600), not
copies of original ownership or permissions.

Traversal is bounded to 100,000 entries, depth 64 and paths up to
4096 characters; file reads are chunked to one MiB. There is no
separate aggregate byte quota or filesystem call deadline. Provision
and monitor capacity independently. Each file and directory is
flushed, and the full original metadata tree is re-observed after
copy. Actual staged inventory and hash verification are separate
from this operation.

On rejection, inspect the explicitly selected staging ID under
applicable coordination. Any partially created stage remains
quarantined. Never reuse, blindly delete or publish it. #159 verifies
the actual complete inventory and #157 implements atomic publication.
Local synthetic tests do not qualify shared storage or actual
scanner behavior.

[ADR-115](adr/ADR-115-establish-complete-report-inventory-construction-and-verification.md) implements the independent complete inventory and
canonical manifest verification boundary. Staging still neither writes
manifest.json nor publishes a generation. The caller must independently
establish exact source/stage correspondence and writer quiescence.

[ADR-117](adr/ADR-117-establish-exclusive-atomic-generation-publication.md) defines [exclusive generation publication](generation-publication.md), report-run coordination and explicit non-destructive abandoned stage quarantine. No-replace directory rename support must be qualified on the actual filesystem.
