# Managed scan portfolio

[ADR-123](adr/ADR-123-establish-bounded-managed-scan-portfolio-integration.md) defines
noctis_lorica.scan_portfolio.execute_scan_portfolio for an independently
selected original run and scanner instance. Supply the complete required
project UUID tuple and independently selected PlannedScan records. The
verify_plan collaborator checks original inventory and selected policy
against the exact original header; it must not infer expected coverage
from the supplied jobs. Missing projects remain absent required work.

The worker pool admits bounded waves. The managed scan operation retains
durable intent, prepared manifest and verified terminal evidence. Current
authority and shared integrity must remain independently established;
after a contained failure, later attempts also require demonstrated
independence. A shared-integrity or uncertain outcome stops subsequent
admission, including a selected lookahead. In-flight work drains without
forced cancellation. Separate scanner pools sharing a budget must not
overlap.

ScanPortfolioResult retains compact exact project and checkpoint
references plus the ADR-101 aggregate. Inspect missing required units
in aggregation.units. A separately recorded portfolio-integrity unit
prevents a stopped invocation from appearing successful. No repeat of
confirmed work, automatic recovery, cleanup or consumer delivery occurs.
The caller owns original inventory, operation ownership, retention
exclusion and independently established former-writer quiescence.

[ADR-154](adr/ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md) composes the [independent original-inventory runtime](scan-runtime.md)
with separately issued current supervisor observations and verified historical completion.
