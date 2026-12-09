# Minimum local authority and supervision qualification plan

Task #445 implements the planning boundary in
[ADR-169](adr/ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md).
This is a commissioning plan, not a qualified deployment or an authority
producer. Preserve the existing independent evidence contracts; do not
implement generalized orchestration merely to complete Features 9 and 10.

## Starting evidence and operator selection

The [POC B evidence](../tests/fixtures/empirical/megalinter/README.md)
records operator-supplied MegaLinter v10.2.0 reports, the reported image
repository digest, central configuration and the three designated
GitHub test repositories. It does not qualify the Noctis execution
boundary or establish actual historical source/image identity for every
scan. Reinspect the image and source on the selected runner.

The [POC C evidence](../tests/fixtures/empirical/defectdojo/README.md)
records a disposable DefectDojo 3.5.400 Compose deployment with loopback
HTTP and actual import/reimport observations. This is a candidate
reference version, not a qualified current endpoint. The reference
adapter requires the applicable protected HTTPS configuration; do not
weaken its transport contract to reuse the previous HTTP experiment.
The earlier POCs do not authorize new live operations.

Prefer reuse of the previous Linux POC runner and disposable services
if the operator explicitly selects them and verifies the controls below.
The operator has selected yaoguai as the candidate host and supplied
read-only diagnostics. [ADR-175](adr/ADR-175-select-bounded-local-independent-supervision.md)
records the observed facilities and selects the minimum local independent
supervision architecture. The actual protected deployment has not yet
been installed or qualified. For the initial test, prefer dedicated local persistent
storage rather than introduce cross-host coordination. A network mount
is permissible only after the applicable actual filesystem controls
are qualified. Keep the test root separate from production and source
workspaces.

Collect these nonsecret selections from the operator before commissioning:

| Selection | Required information |
| --- | --- |
| Runner | Host, OS, trusted execution identity and independently controlled supervisor identity; actual runtime and Docker version. |
| Storage | Dedicated persistent root, filesystem/mount type, workspace root, independently retained storage/registry UUIDs, backup and capacity owner. |
| Source | Designated GitHub and Gitea test installation/account/namespace/repository allowlists, independently authorized observation and checkout. |
| Scanner | Pinned installed executable/manifest, image repository digest and observed local image ID, central YAML, required analyzers and budget. |
| Destination | Disposable DD context, actual version, HTTPS origin and trust policy, permitted Product Type and mutation scope. |
| Protection | Independent record owner, exclusive-launch/maintenance mechanism, credential provisioning mechanism (reference names only), clock, daemon/network controls, and stop mechanism. |

Do not request or place token values in an issue, evidence record,
command-line argument, or repository. Obtain separate authorization for
each live POC and the selected disposable scope.

## Independent evidence collection

The trusted operator and supervisor own the independent inputs. The
application execution identity may read the authorized records but must
not be able to publish, replace or modify them. The issuer obtains its
observations from actual protected storage, actual installed files,
explicit independently approved policy and authorized provider responses.
Use [phase authority](phase-authority.md) and
[consumer evidence](consumer-evidence.md) for the precise closed schemas,
claim paths, method names and basis identifiers.

Each row below identifies a required source and control to establish.
None is asserted to exist on the uninspected runner.

### Common enforcement and provenance

| Control | Independent source and enforcement | Qualification |
| --- | --- | --- |
| Ownership | Operator-controlled exclusive invocation and maintenance admission, protected root/ACL inspection, applicable existing application locks; exclude other authorized writers while selected work is active. | Competing invocation and maintenance refusal; verify selected identity and actual local or mounted filesystem under #210. |
| Retention | Retain-all profile, protected published evidence, no automatic or concurrent deletion, monitored free capacity and backup/restore. | Verify original hashes, deny unauthorized writers, restore to an isolated root; stop before exhaustion. |
| Installation | Independently observe selected executable, manifest, runtime, configuration and image hashes in protected roots. | Detect a substituted path, image or changed configuration; deny admission. |
| Credentials | Dedicated trusted phase execution environment; independently approved references and provider scopes, separate from scanner and untrusted workspaces. | Synthetic sentinel absence in scanner and unrelated scopes, safe diagnostics; actual permissions and isolation in #218/#219/#220. |
| Egress | Operator-controlled network restrictions permitting only actual required provider and selected scanner resources; protect daemon and trusted roots. | Attempt disallowed access with benign controls; verify permitted operations and denial. |
| Deadline | Independent whole-command supervision and actual daemon-owned container stop/removal controls; use existing per-attempt budgets. | Controlled timeout and interrupted CLI; verify independent container and writer state rather than infer from exit. |
| Containment | Isolate the affected workspace and any unresolved effect; stop affected or shared work if current protection cannot be established. | Exercise a localized failure and a shared integrity failure; never classify uncertainty as no effect. |
| Clock and publication | Trusted UTC time; protected issuer-owned directories and independently retained pins; atomic publication; no executor write authority. | Reject missing, changed, stale, future or wrongly scoped records; verify actual revocation and access separation. |

Use current observations, not one-time assertions about continuous
controls. Select intervals short enough for the actual controls:
authority and issuer evidence at most 24 hours, dynamic scan
observations at most five minutes and never beyond authority expiry.
Withdraw affected records and stop affected work on loss of protection.
Deletion or replacement of the pinned authority invalidates the selected
invocation; it does not authorize retry.

### Discovery and original scan authority (ADR-152)

| Claim or policy | Independent observation and required verification |
| --- | --- |
| operation | Independently approved resolved deployment, literal forge access scopes, exact credential routes, approved nonsecret environment and protected control directory; compare actual loaded settings and deny mismatches. |
| coverage | Complete independently authorized enabled discovery scope; for scan, actual retained original discovery checkpoint and inventory, all original eligible candidates and exact dispositions. Detect omissions and substitutions. |
| installation | Actual selected installed plugin identity; verify observed manifest/executable bytes and matching pin. |
| protection | Actual common controls above; identify owner, supervisor, retention, egress, deadline, installation, containment and former-writer source records separately. |
| discovery phase_policy | Independent first-use and prior-intent audit, complete bootstrap mapping and current provider/namespace policy. Obtain complete actual destination occupancy, name equivalence/visibility and exclusion of competing mutation before new allocation. No inference from an incomplete listing. |
| scan phase_policy | Actual original inventory and UUID settings, selected image/YAML and independently observed local daemon, resource budget, exact generation/checkpoint and separate initialization or known-no-effect retry audits. Unresolved history blocks. |

For first use, select and retain independent run, checkpoint, ordering
and report-parent audit records where required. Absence of a file alone
does not establish no prior intent. Do not issue scan authority before
actual discovery results are available and independently corroborated.
No consumer credential is needed by discovery itself; any independent
destination occupancy observation uses a separately authorized
read-only observation procedure.

### Named consumer authority (ADR-147/148)

| Claim | Independent source and required verification |
| --- | --- |
| operation_authority | Approved named consumer, current resolved deployment and credential route. |
| expected_coverage | Independently derived complete original project/stream obligations; include missing or unsupported observations as required by the actual plan. |
| installation | Actual selected implementation, manifest and executable hashes. |
| provider_qualification | Observed version, authorized destination and effective settings; prior POC C is limited to the actual tested operations and version. |
| protection, containment_policy | Actual common control records above, including isolated scope and safe stop. |
| current_source | Actual authorized current forge observation and matching registry binding/lifecycle; no inference from visibility alone. |
| native_parent_scope | Actual authorized DD Product Type, Product and Engagement observations and selected dates; complete visibility and correct native parent. |
| stream_inventory | Actual complete retained analyzer-stream inventory and stable title/binding history; corroborate actual destination visibility. |
| stream_authority | Explicit exact stream permission, parser/Test identity, expected coverage and source selection. |
| freshness | Actual original successful generation, checkpoint, manifest, individual artifact identity and ordering evidence; reject stale or substituted observations. |
| product, engagement | Independent prior-intent and complete-history audits for selected native parent initialization, under actual containment. |
| checkpoint, ordering | Independent prior-intent and complete-history audits for the selected local stream initialization, under applicable coordination. |

Pin each independent record by its actual raw digest and exact claim
path. Preserve current native request and durable-intent checks.
The authority and selected plan are not proof of any future remote
response. Keep indeterminate results blocked until governed
reconciliation; do not repeat a mutation because a response was lost.

## Dynamic scan supervision: the immediate integration gap

[ADR-176](adr/ADR-176-define-bounded-local-supervision-wire-contract.md) specifies the initial
[local supervision wire contract](local-supervision.md) and
unprivileged client. It does not implement the producer or activate
local managed execution; actual enforcement remains unqualified.

[ADR-154's scan runtime](scan-runtime.md) invokes a trusted observer
with the exact authority pin, scope, supervisor, claim and applicable
project, generation, attempt, workspace and related-generation identity.
The existing CLI's ProtectedScanSupervisor reads a digest-named file
immediately. It neither emits a request to a producer nor waits.
ScanRuntime already accepts an injected observer at its composition
boundary, but the CLI does not expose a qualified alternate observer.

Some exact queries are known from independently selected original
inventory and generation; others contain actual attempt/workspace
identities allocated only during execution. In particular, an active
observation precedes checkout and scanner execution, and quiescent
observations precede evidence handling. Prepublishing all positive
records or polling guessed workspace names cannot establish actual
conditions or reliable timing.

| Dynamic claim | Independent observation and qualification |
| --- | --- |
| run_protection | Current selected root/inventory identity and continuous common controls; deny upon loss. |
| discovery_contained | Actual incomplete discovery effects contained under retained original evidence; stop when uncertainty affects shared state. |
| discovery_independence | Actual selected candidate independent of the contained discovery failure; verify scope and dependency. |
| candidate | Actual authorized original candidate and selected generation, current policy and eligibility. |
| admission | Actual selected generation, available isolated resources and enforced admission policy; deny competing work. |
| active | Actual durable started attempt, exact private workspace and current ownership, containment and resource controls; deny before checkout/scan when missing. |
| quiescent | Actual former checkout/scanner/daemon writers stopped and protected workspace or evidence remains exclusively controlled; verify before trusted report handling. |
| contained | Actual affected attempt isolated and shared integrity preserved; no mere process-exit inference. |
| no_effect | Independent evidence of no consequential effect under the existing reconciliation rules; unknown remains unresolved. |
| historical | Actual retained historical generation and current protection/absence of former writers; verify original evidence. |
| independent | Actual subsequent generation independent of the earlier failed generation under current protection. |

Use one worker initially and explicit unique workspaces. Inspect actual
daemon-owned containers by verified identity; a stopped CLI, absent
PID, deterministic container name or claimed cleanup alone is not
proof of quiescence. See [scanner boundary](megalinter-scanner.md).
A supervisor must be able to refuse admission, enforce the selected
deadline, withdraw protection and stop affected execution independently.

First evaluate whether an existing independently controlled mechanism
can supply timely exact records and enforce these conditions. If not,
a minimal candidate is a local synchronous observer boundary using the
existing query/response shape and a separately controlled local
supervisor process. A bounded authenticated local channel could avoid
the file-publication race without a generalized remote service.
This is a candidate, not a selected transport or implemented control.
Do not implement it until the actual runner and control facilities are
selected and the need is confirmed. Any required transport must
authenticate the peer, bound I/O, avoid conflicting application locks,
obtain actual independent observations, and fail closed on timeout,
denial or withdrawal. The query is not evidence.

## Commissioning sequence

1. Obtain the operator selections and explicit disposable test
   authorization. Record which controls actually exist and which
   remain unknown. Verify exact installed identities and trusted roots.
2. Establish exclusive execution, retained evidence, backup/restore
   and real isolation under #210, #217–220. Independently qualify
   actual applicable storage behavior. Offline tests are useful
   regressions, not deployment qualification.
3. Determine the minimal necessary dynamic observer integration from
   the actual host facilities. Use the existing authority record
   schemas. Propose only concrete missing capabilities in separately
   approved tasks; do not resume the deferred broker/controller work.
4. Perform the authorized forge qualification under #225/#226.
   Establish actual complete discovery authority, run discovery,
   independently inspect the original results, then establish scan
   authority and actual supervision. Run scan, verify immutable
   original reports and obtain exact independent consumer plan and
   authority before consumption.
5. Under #227/#228 demonstrate automatic registration, stable repeated
   import, incomplete-work failure and exact original-artifact recovery.
   Preserve actual versioned evidence and distinguish every untested
   claim. Do not wait for Jenkins to begin standalone qualification.
6. Only after the relevant protections are qualified, use #202/#208 to
   demonstrate the bounded manually initiated Jenkins pipeline and
   notification. Keep automatic scheduling disabled. Record operating
   and recovery procedures under #223/#224.

## Readiness and stop criteria

The current baseline provides offline verification and earlier limited
POC B/C observations. No live Noctis invocation, actual storage qualification,
independent issuer identity,
supervisor implementation or actual scanner isolation is established
by this plan. Dynamic supervision timing and enforcement are unresolved.
Do not generate operational affirmative records from examples or tests.

Stop if any required actual control or independently selected current
evidence is unavailable. Do not broaden the test scope to production,
weaken HTTPS, bypass authorization, or reclassify a failure as success.
The candidate runner is selected. Review ADR-175 and approve the
bounded follow-on implementation tasks before commissioning. Obtain
separate authorization for an isolated privileged integration test
and the actual protected POC arrangement; no host modifications or
live scanner operations follow from this plan alone. Subsequent handoffs must preserve the bounded MVP and
explicit next action required by ADR-169.
