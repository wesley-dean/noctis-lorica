# Noctis Securitas: Architecture and Development Handoff

**Prepared:** 2026-12-02  
**Document status:** Consolidated design record and planning input; not an accepted ADR corpus  
**Project:** Noctis Securitas (short name: Noctis)  
**Intended audience:** Project owner, technical lead, maintainers, and implementation agents  
**Purpose:** Preserve the substantive design conversation so a new repository or conversation can produce authoritative ADRs, milestones, user stories, and ultimately an implementation without needing the original chat.

## Reading and authority

This is a single-document handoff, not a release, implementation, repository initialization, or claim of production readiness.  It consolidates the conversation through December 2, 2026.  It preserves both the latest decisions and the reasoning that led to them, including proposals that were rejected or superseded.  The chronological record near the end contains selected verbatim user statements and condensed assistant responses; it is not a byte-for-byte transcript of the entire chat.

Use the consolidated requirements and explicit user decisions ahead of older examples.  In particular, the original four-phase workflow included SonarQube; the current MVP has three processing phases and only DefectDojo as an ingestion destination.  Earlier ideas about selectively copying or renaming individual SARIF files were superseded by the decision to copy the entire `megalinter-reports` directory verbatim.

The following distinctions apply throughout this document:

- **Confirmed direction:** An explicit user decision, a user-provided observation, or an architectural direction the user accepted in the conversation.  Formal repository acceptance still occurs through review and incorporation of the ADRs.
- **Proposed detail:** An assistant recommendation or example consistent with the agreed direction; it remains subject to design review, governing repository standards, and implementation evidence.
- **Open validation:** An empirical question, integration behavior, or deployment detail not yet established.  Do not turn these into unsupported compatibility claims.
- **Deferred:** A deliberate backlog item, not an MVP deliverable.

Nothing was deployed or implemented during this architecture discussion.  No Noctis repository was created or modified.  Earlier in the discussion, the existing SARIF uploader repository was inspected through GitHub.  The actual MegaLinter report tree was supplied by the user.  External API capabilities were discussed, but the installed DefectDojo and MegaLinter versions were not exercised end to end.  This handoff does not assert that an integration is working merely because an API or configuration option is described.

## 1. Executive summary

Noctis Securitas is an extensible, plugin-based security observation and orchestration framework.  Its immediate purpose is to discover repositories across authorized GitHub and Gitea accounts and namespaces, run the MegaLinter security flavor locally on a nightly basis, preserve the complete scanner output on operator-managed persistent storage, and publish analyzer-specific findings into a locally hosted DefectDojo instance.

The project is motivated by portfolio-wide security coverage without per-repository CI configuration, manual onboarding in DefectDojo, consumption of hosted CI minutes for these scans, or unnecessary duplication of operational work.  A new authorized repository should be discovered, registered, configured with inherited defaults, scanned, and represented in DefectDojo automatically.

Noctis is not itself a vulnerability analyzer, a replacement for DefectDojo, a remediation engine, or a system that guarantees that a repository is secure.  It coordinates observations and preserves evidence of how they were made.  The quality and completeness of that evidence are central to its design.

The architecture separates three concepts:

1. **Observation:** A scanner analyzes a particular source revision with a particular configuration and produces evidence.
2. **Preservation:** Noctis copies the complete scanner output, records provenance, and maintains durable state independently of the scanner and the downstream service.
3. **Interpretation and delivery:** Consumers select relevant artifacts and deliver them to systems such as DefectDojo.  DefectDojo owns finding triage and disposition; Noctis must not confuse observation with human verification.

The practical MVP workflow is:

```text
Authorized forge discovery
          |
          v
Persistent project registry + default configuration
          |
          v
MegaLinter security scan of eligible source revisions
          |
          v
Complete, verbatim report directory + separate manifest
          |
          v
DefectDojo Product / Engagement / per-analyzer Test reimport
          |
          v
Structured run result and external failure notification
```

The execution environment is expected to be Jenkins in the initial deployment.  The application remains independently usable from the CLI.  The underlying storage is expected to be a NAS-backed NFS mount on Jenkins runners in the user's deployment; Noctis itself depends on an operator-managed filesystem contract, not NFS-specific transport or provisioning.

The initial implementation is Python.  The architecture is clean/hexagonal, with a small application core and dynamically discovered, operator-installed executable plugins.  The proposed plugin transport is versioned JSON over subprocess standard input/output, so plugins need not be written in Python.  GitHub, Gitea, MegaLinter, and DefectDojo are the four initial reference integrations.  SonarQube, GitLab, post-processing, and compression are backlog items.

The project registry owns immutable UUIDs.  Forge-native repository IDs and consumer-native product/test IDs are persistent external bindings, not internal primary keys.  Names and paths are mutable metadata.  Automatically assigned project names are persistent, with deterministic numeric suffixes on collision.  Archived and logically deleted projects keep their identities, bindings, and name reservations.  They are not automatically reactivated by discovery.

Processing is resumable at the run, project, and relevant analyzer/import level.  A partial failure does not discard independent valid results: the remaining authorized work continues and valid findings are sent to DefectDojo.  The original nightly run is nevertheless reported as failed, and Jenkins notifies the operator.  Finding a vulnerability is not an operational failure.  Incomplete or untrustworthy observation is.

## 2. Project name, purpose, and ecosystem

### 2.1 Naming

The agreed working name is **Noctis Securitas**, abbreviated **Noctis**.  In Latin, *noctis* is the genitive of *nox* (night), and *securitas* denotes security, safety, or freedom from care.  The phrase is intended to evoke security of the night and quiet vigilance while the operator sleeps.  Latin's flexible word order permits the chosen ordering.

Proposed naming conventions (not independently reserved or verified):

| Item | Proposed value |
| --- | --- |
| Formal project name | Noctis Securitas |
| Short name | Noctis |
| GitHub repository | `wesley-dean/noctis` |
| Python distribution | `noctis-securitas` |
| Python import namespace | `noctis_securitas` |
| Console command | `noctis` |
| Jenkins pipeline | Noctis |
| NAS volume | `/mnt/main/volumes/noctis/` |
| Suggested tagline | Vigilance while you sleep. |

Earlier alternatives included ScanMarshal, ScanHarbor, Noctua, and other names.  The conversation reported that `noctis` was already used on PyPI by an unrelated package; availability of `noctis-securitas`, the repository name, and any trademark or other naming concerns was not verified for this handoff.  The formal name and proposed distribution name are distinct from a requirement to publish to PyPI.

Suggested description:

> An extensible, plugin-based framework for automated repository discovery, security scanning, evidence preservation, and vulnerability reporting.

### 2.2 Relationship to the Fewer Incidents Playbook (FIP)

The user observed that data produced and ingested by Noctis could feed directly into the Fewer Incidents Playbook tool.  This is a strategic opportunity, not a requirement to implement FIP integration during the MVP.

The complementary roles align with KDA Web Technologies' Knowledge, Discernment, and Actualization model:

- Knowledge (Know): Noctis continuously collects and preserves evidence of security observations.
- Discernment (Decide): FIP can contextualize risks, prioritize interventions, and develop actionable recommendations from the observations and normalized findings.
- Actualization (Act): Organizations implement interventions; future observations provide feedback on changes in security posture.

FIP could obtain data from two complementary sources: Noctis artifacts/manifests for provenance, coverage, and raw observations; and the DefectDojo API for normalized findings, triage, and remediation lifecycle.  A future FIP consumer plugin could be independently developed without modifying Noctis core.  The tools should remain independently useful.  Noctis must not depend on FIP, and FIP does not have to be installed in a Noctis deployment.

Possible future analytical uses include remediation rates, recurring findings, coverage, systemic weaknesses, and control effectiveness.  Security scan findings alone do not establish that actual incidents have become less frequent; operational and incident data would also be needed.  *Pauciores Casus* was discussed as a Latin rendering of "fewer incidents."

## 3. Operational context and motivation

The user's environment already includes a locally hosted Jenkins instance, distributed runners, Docker/Swarm infrastructure, a NAS, DefectDojo (DD), and SonarQube (SQ).  The user has multiple GitHub accounts and memberships in multiple organizations, as well as Gitea accounts that may eventually have similar multiplicity.  Past work has also involved GitHub Enterprise (GHE).  A potential future engagement may involve GitLab, but the user expressly does not want to spend time on that work before it becomes billable.

The user already operates centrally scheduled Renovate automation.  Noctis is complementary: Renovate maintains dependency currency; Noctis independently observes security findings and produces durable evidence.  Existing discovery or orchestration logic from Renovate or other tooling may be worth studying for reuse, but no code reuse or coupling was established by this discussion.

The initial idea was a nightly MegaLinter security image run against each repository on local hardware, followed by upload to local DefectDojo through the user's existing tool at <https://github.com/wesley-dean/upload-sarif-to-defectdojo>.  Automatic product provisioning is necessary to avoid creating DD projects manually.  SonarQube was originally considered for a second ingestion destination because the user prefers its UI in some respects, but the project has since explicitly deferred it.

The user reported that MegaLinter security scans can be reduced to approximately 35 seconds per repository.  At 35 seconds, 100 scans consume about 58 minutes 20 seconds of aggregate scan time, and 167 consume about 97 minutes 25 seconds, before checkout, storage, image acquisition, contention, and other overhead.  This is consistent with the user's expectation of roughly one or two hours nightly for scanning.  It is not a benchmark of the eventual Noctis deployment or a guarantee of elapsed runtime.  DefectDojo ingestion is expected to be less expensive than scanning, but must be measured; its exact time was not established.  The actual number of eligible repositories should be discovered rather than hardcoded.

The NAS capacity is measured in terabytes.  The user explicitly stated that a few gigabytes of additional report/log data are not consequential at this time.  This supports simple, complete directory copying over selective retention, premature compression, or storage optimization.

## 4. Scope: MVP, backlog, and non-goals

### 4.1 MVP

The MVP should demonstrate an installable Python application that runs independently of Jenkins, supports operator-installed plugins discovered at runtime, and implements the following end-to-end workflow:

- Discover authorized GitHub.com and Gitea repositories across multiple accounts, organizations/namespaces, and configurable forge installations.
- Normalize repository metadata and deduplicate across account visibility using forge-scoped native repository identifiers.
- Reconcile a persistent project registry, assign internal UUIDs and stable project names, and create editable per-project configuration files automatically.
- Support internal lifecycle states `active`, `archived`, and `deleted`, with historical reservations and tombstones retained.
- Scan eligible projects on their default branch using MegaLinter's security flavor and a centrally managed configuration, at the exact revision identified for the run.
- Preserve the complete `megalinter-reports` directory verbatim, including aggregate SARIF, per-analyzer SARIF, logs, and auxiliary outputs; record separate provenance and integrity manifests.
- Automatically provision or explicitly adopt the correct DefectDojo Product, Engagement, and analyzer-specific Tests; import/reimport individual valid SARIF reports.
- Preserve valid independent work when other work fails; mark incomplete runs as failed and expose the failure to Jenkins notifications.
- Allow independent phase invocation and durable restart without repeating successful scans or imports unnecessarily.
- Provide configurable JSON settings, externally supplied credential references, filesystem storage, operational diagnostics, retention, security isolation, tests, and deployment documentation.
- Execute the complete workflow nightly through an externally scheduled Jenkins pipeline.

### 4.2 Explicitly deferred

| Capability | Rationale / condition for reconsideration |
| --- | --- |
| SonarQube consumer | User chose to focus on DD.  SQ SARIF ingestion is source-dependent and requires additional analysis lifecycle, path mapping, language prerequisites, and integration validation. |
| GitLab plugin | Potential future client requirement; no present billable work.  Design the extension point, do not implement speculative integration. |
| GitHub Enterprise Server compatibility validation | Configurable host/API paths in GitHub adapter are sensible now; claim actual support only after representative testing. |
| Forgejo, Bitbucket, other forge adapters | No current requirement. |
| Other scanner and consumer plugins | Preserve contracts, implement only what is needed. |
| FIP integration | Strategic downstream use; not a direct dependency or MVP feature. |
| SBOM ingestion / Dependency-Track | SBOMs are preserved as part of complete ML output; ingestion belongs to a later use case. |
| Post-processing plugins | Potential separate phase for archive compression, migration, export, or optimization. |
| `tar -czf` archival / compression | Storage capacity is ample; do not complicate MVP. |
| Cold storage, deduplication, storage tiering | Reconsider only after measurement and actual need. |
| SCP/SFTP or object storage adapter | Operator-managed filesystem satisfies current requirement. |
| Database-backed persistence or distributed queue | No demonstrated need; avoid operational overhead. |
| Custom Noctis application container | Installable Python application and upstream tool images suffice initially. |
| Portfolio dashboards / metrics integration | Establish reliable observations first; existing Grafana/InfluxDB may eventually be useful. |
| Automatic remediation or policy gating | Observing and delivering findings is the immediate purpose. |
| Web UI / REST service | CLI and Jenkins suffice for MVP. |
| Plugin marketplace or auto-install/update | Operator-owned dependency installation is an architectural boundary. |
| Full Git history, multiple branches, submodules, LFS, deployed workloads, built containers | Explicit additional scan scope, not implied by default-branch source scanning. |
| Guaranteed historical source retention | Conditional replay from available source is sufficient until a source-dependent consumer is implemented. |

The table is a backlog, not a roadmap commitment.  Some items may never be appropriate.  DefectDojo-focused MVP scope must not quietly grow to include deferred consumers.

## 5. Architectural model and technology choices

### 5.1 Python rather than Bash

The original proposal considered a Bash-based set of scripts.  Bash remains appropriate for existing reusable tools, command invocation, and small integration utilities.  Noctis has evolved into an application with persistent domain identities, configuration inheritance, structured data, versioned contracts, concurrent external operations, and explicit state transitions.  Python was recommended and accepted as the direction because this complexity aligns better with its data models, structured exceptions, typing, JSON handling, HTTP libraries, packaging, and testing ecosystem.

The choice does not require rewriting the user's existing Bash SARIF uploader or requiring plugins to be Python modules.  The application may invoke existing, versioned Bash or other executables through a plugin.  Do not select a language or introduce dependencies merely for consistency with the rest of the repository portfolio.

The likely baseline is `pyproject.toml`, a console entry point, installable package, and isolated Python environment (virtual environment or pipx).  Minimum Python version, exact dependency set, and package publication channel are implementation choices.  Suggested candidates from the conversation were `httpx`, `pydantic`, `pytest`, `pytest-cov`, `mypy`, and `ruff`.  They were not mandated.  Prefer standard-library `argparse`, `pathlib`, `subprocess`, `concurrent.futures`, `hashlib`, `logging`, `json`, `dataclasses`, and `typing` where appropriate.  A bounded worker pool should suffice for expected I/O and subprocess workloads; no requirement for a pervasive asynchronous model, FastAPI, Django, Celery, Redis, SQLAlchemy, or a database.

Earlier planning estimates were 25-52 engineering hours for the simpler original two-destination approach and 53-92 hours for the more elaborate Python plugin architecture (before several later refinements and before SQ was removed).  These were subjective estimates, not commitments or validated estimates of the current scope.  Do not treat them as an approved budget or convert them directly into story estimates.

### 5.2 Clean architecture and microkernel

The project should be characterized as a plugin-based microkernel with clean/hexagonal boundaries and a checkpointed processing pipeline.  It combines dependency inversion, ports and adapters, pipes and filters, and durable checkpoint/restart.  The domain and application own invariants, use cases, and the interfaces they need.  Concrete integration behavior sits outside the core.

```text
Jenkins / CLI / other execution environment
                   |
             Composition root
                   |
       Application use cases / orchestration
                   |
          Domain models and invariants
                   |
             Application-owned ports
            /             |              \
  Plugin runtime    Filesystem store   Credential resolution
        |
  Versioned executable protocol
        |
  Operator-installed forge, scanner, and consumer plugins
```

Domain objects should have no knowledge of GitHub, Gitea, Jenkins, Docker, NFS, MegaLinter, or DD-specific APIs.  The application core knows the capabilities and contracts necessary to orchestrate operations.  Infrastructure implements storage and process/registry/credential ports.  The runtime (not domain logic) enumerates configured plugin locations and supplies a registry of available capabilities.  Integration-specific behavior is delegated to plugins.  A composition root wires implementations together.

The user explicitly described adapters as plugins discovered at runtime.  Noctis is not responsible for obtaining, downloading, installing, or importing arbitrary plugin code from remote sources.  The operator configures the locations where already-installed plugins can be found.  A discovery component reads manifests and registers eligible plugins, while the core consumes the registry through a contract.  It should never need a product-specific `if forge == github` branch to add a new forge implementation.

The same principle applies to scanner and consumer integrations, not merely forge adapters.  Initially, only the four reference integrations are required.  Storage and credential resolution should be application-owned ports, but need not be dynamically discoverable plugins in the MVP.

An illustrative (not mandatory) source layout:

```text
noctis/
    pyproject.toml
    src/noctis_securitas/
        domain/
        application/
        ports/
        infrastructure/
            plugins/
        cli.py
        __main__.py
    contracts/v1/
    plugins/
        github/
        gitea/
        megalinter/
        defectdojo/
    tests/
        unit/
        contracts/
        integration/
        fixtures/
    config/
    jenkins/
    doc/
        adr/
        decisions.md
    README.md
    AGENTS.md
    Jenkinsfile
    Makefile
```

Keep the reference plugins in the same repository initially if useful for coordinated development; the runtime must not treat them as special or require the core to know their names.  Independently distributed plugins should use the same contracts.  The layout is illustrative rather than a directive to create many empty modules.  Reversible code organization should remain an implementation choice governed by the repository's standards.

## 6. Plugin architecture and contract

### 6.1 Plugin discovery and installation

Configuration specifies trusted filesystem search paths, such as `/usr/share/noctis/plugins`, `/usr/local/share/noctis/plugins`, or an operator-managed installation directory.  These paths are illustrative.  The runtime discovers manifests without executing plugin code.  Noctis does not download, install, update, or trust plugins merely because they appear in a scanned repository or report directory.

A proposed directory-based distribution format is:

```text
plugins/
    github/
        plugin.json
        github.bash
    gitea/
        plugin.json
        <executable>
    megalinter/
        plugin.json
        <executable>
    defectdojo/
        plugin.json
        <executable>
```

The executable may be Python, Bash, Go, Rust, or another suitable language.  A declarative manifest might identify schema version, plugin ID, version, contract version, plugin kind, relative executable entry point, capabilities, and required executables.  The exact JSON schemas and invocation vocabulary must be designed and validated through synthetic plugin tests before stabilization.  Do not interpret this example as an already published v1 contract:

```json
{
  "schema_version": 1,
  "id": "github",
  "name": "GitHub Repository Discovery",
  "version": "1.0.0",
  "type": "forge",
  "contract_version": 1,
  "entrypoint": "github.bash",
  "capabilities": ["authenticate", "discover_namespaces", "discover_repositories", "resolve_revision", "checkout"],
  "requirements": {"executables": ["curl", "jq", "git"]}
}
```

Duplicate IDs, missing configured plugins, invalid manifests, incompatible contract versions, or unsafe executable paths must fail validation rather than produce implicit fallbacks.  An unconfigured plugin may be discovered and listed without being invoked.  Plugin paths must be controlled by the operator, outside scanned source and writable scanner artifact trees.  Validate resolution within the trusted installation directory, including path traversal and symlink considerations.  Record plugin versions and installation identities in provenance; pin or reject unexpected mid-run changes.  Discovery should not execute arbitrary manifest content.

### 6.2 Executable process protocol

The recommended architecture deliberately retains a language-independent subprocess boundary even though the core is Python.  Avoid sourcing shell scripts or dynamically importing arbitrary plugin Python modules into the application interpreter.  Independent executable processes reduce accidental interpreter state interference and dependency conflicts and permit plugins written in different languages.

A proposed invocation convention is a versioned request document on stdin and structured response on stdout, with an operation name supplied by the protocol/argument, diagnostics on stderr, and documented exit status semantics.  The request contains validated configuration, relevant project/artifact references, and operation metadata.  It must not contain credential values.  Scoped secrets are supplied separately through the execution environment.  Response validation, timeouts, output-size bounds, and handling of nonzero exits are part of the contract.  A process boundary is not a sandbox; installed plugins are trusted executable dependencies operating with the privileges granted to them.

Example concept only:

```text
<plugin-executable> discover < request.json
```

```json
{
  "contract_version": 1,
  "operation": "discover",
  "configuration": {
    "server_url": "https://github.com",
    "api_url": "https://api.github.com",
    "username": "wesley-dean",
    "include_personal": true
  }
}
```

The core validates shared envelopes and schemas; a plugin validates its integration-specific configuration and returns normalized results.  A plugin that fails, returns malformed data, exceeds its output/time budget, or reports partial coverage must not cause the application to invent successful results.

### 6.3 Plugin kinds and capability contracts

| Kind | Responsibility | MVP implementation |
| --- | --- | --- |
| Forge | Authenticate, enumerate authorized namespaces/repositories, resolve revisions, retrieve source | GitHub, Gitea |
| Scanner | Analyze a source revision and describe generated artifact directory and execution evidence | MegaLinter security flavor |
| Consumer | Select supported artifacts and publish them; provision destination objects, manage lifecycle/reconciliation | DefectDojo |

The core owns generic identity, project registry, policy, configuration resolution, checkpoints, artifact preservation, and orchestration.  The DD plugin owns its API-specific behavior and product/test resolution.  The ML plugin owns interpretation of MegaLinter exit statuses, analyzer identities, reports, and logs.  Forge plugins own forge-specific pagination, authentication, and metadata normalization.

Consumer capability declarations should allow a future source-dependent consumer to request source at the exact scanned revision.  DD does not require that source for SARIF ingestion.  SQ, if implemented later, does.  Do not implement source retention or a generic storage format merely for a future consumer.  SARIF is first-class in the MVP; a general artifact description should not preclude other files already preserved in a complete scanner output directory.

Configured plugin **instances** are distinct from plugin implementations: multiple GitHub installations, multiple DD instances, or multiple scanner configurations can refer to the same installed plugin implementation.  Each instance has a stable operator-configured identifier.  The MVP must handle the initial deployment without hardcoded singletons and should maintain destination associations scoped to a consumer instance.  The extent of simultaneous multi-consumer workflows beyond DD is deferred.

### 6.4 Contract verification

A central test of the architecture is that a previously unknown synthetic forge/scanner/consumer plugin can be discovered from a configured path and invoked without changing core code or adding a hardcoded registry entry.  Use fixture plugins to test discovery, invalid manifests, protocol version mismatches, timeout, malformed responses, partial results, credential scoping, and restart behavior without requiring external services.  The contracts should become the stable public integration surface; establish them early using a minimal vertical slice instead of spending months on abstract interfaces.

## 7. Repository discovery and authorization

### 7.1 Forge instances, accounts, namespaces

Support the same discovery configuration model for GitHub and Gitea.  An installation is not an authentication identity, and an authenticated account is not a repository identity.  A single installation can have many accounts; each account can participate in multiple organizations and can see many repositories.  Multiple accounts can see the same repository.  Different installations may assign the same native repository ID.  Do not key identities by account or globally by unscoped numeric ID.

Use the normalized term **namespace**, not a domain assumption that all repositories belong to a one-level organization.  GitHub and Gitea users and organizations fit this model; potential future GitLab groups and nested subgroups also fit.  The adapter should normalize native concepts without teaching the core what a GitLab group is.

Support arbitrary configured forge base URLs and API paths.  GitHub.com commonly uses `https://api.github.com`; a GHE server may use an `/api/v3` base.  A Gitea instance may use `/api/v1`.  These are examples of why endpoints must be configurable, not tested compatibility declarations.  The stable operator-assigned instance identifier must remain stable if the hostname changes for the same installation; a newly installed or restored system with conflicting/reused IDs requires explicit reconciliation rather than assuming identity continuity.

An illustrative configuration (exact schema TBD):

```json
{
  "discovery": {
    "include_archived": false,
    "include_forks": false,
    "include_private": true,
    "forges": [
      {
        "id": "github",
        "plugin": "github",
        "configuration": {
          "server_url": "https://github.com",
          "api_url": "https://api.github.com",
          "accounts": [
            {
              "id": "personal",
              "username": "wesley-dean",
              "credential_id": "github-personal-token",
              "include_personal": true,
              "discover_organizations": true,
              "include_organizations": ["approved-example-org"],
              "exclude_organizations": [],
              "include_repositories": ["*"],
              "exclude_repositories": []
            },
            {
              "id": "business",
              "username": "example-business-user",
              "credential_id": "github-business-token",
              "include_personal": true,
              "discover_organizations": true,
              "include_organizations": ["approved-business-org"],
              "exclude_organizations": [],
              "include_repositories": ["*"],
              "exclude_repositories": ["approved-business-org/legacy-*"]
            }
          ]
        }
      },
      {
        "id": "gitea-personal",
        "plugin": "gitea",
        "configuration": {
          "server_url": "https://gitea.example.com",
          "api_url": "https://gitea.example.com/api/v1",
          "accounts": [
            {
              "id": "personal",
              "username": "wesdean",
              "credential_id": "gitea-personal-token",
              "include_personal": true,
              "discover_organizations": false,
              "include_repositories": ["*"],
              "exclude_repositories": []
            }
          ]
        }
      }
    ]
  }
}
```

Credential IDs, example organization names, and server URLs here are illustrative.  Account and instance defaults should be inheritable to avoid repetition.  Repository globs should apply to fully qualified namespace/repository paths; exclusions take precedence.  Exact glob semantics, handling of case sensitivity, and authorization precedence require contract definition.  The previous examples sometimes used `include_organizations: ["*"]`; the later security review favors explicitly authorized namespace allowlists, especially for work or client accounts.  Zero-touch onboarding within an approved personal namespace such as `wesley-dean` is compatible with that restriction.

### 7.2 Discovery contract and deduplication

Forge adapters authenticate and confirm the configured identity, handle pagination and rate limits, enumerate eligible repository metadata, and return normalized records.  The normalized data should contain stable native ID, forge instance ID, current canonical path/namespace/name, safe clone URL, default branch, resolved commit where available, archive/fork/private attributes, and eligible credential references.  Empty repositories and other unavailable source cases must be represented accurately rather than silently claiming a successful scan.

A representative normalized record (fictional identifiers):

```json
{
  "identity": {
    "forge_instance": "github",
    "native_id": "12345678"
  },
  "forge_type": "github",
  "namespace": "wesley-dean",
  "name": "bashlog",
  "canonical_path": "github.com/wesley-dean/bashlog",
  "clone_url": "https://github.com/wesley-dean/bashlog.git",
  "default_branch": "main",
  "commit": "<commit-sha>",
  "private": false,
  "archived": false,
  "fork": false,
  "access": [
    {"account": "personal", "credential_id": "github-personal-token"}
  ]
}
```

A repository seen through two accounts should be registered/scanned once.  Deduplicate using forge-scoped native identity, retain all authorized eligible access references, and select credentials deterministically (configuration order was suggested, with optional explicit override).  Fallback must not expand authorized scope; an access reference is not permission to use every available secret.  The adapter exposes native identifiers as opaque strings, even if the API uses integers.  Avoid credential-bearing URLs in inventory or logs.

The user suggested `gh repo view --json id` to retrieve stable GitHub IDs.  That command returns the GraphQL global node ID; the conversation recommended the REST numeric repository ID instead because the representation of GraphQL global IDs has previously changed.  A useful command for distinguishing them is:

```bash
gh repo view wesley-dean/bashlog --json id
gh api repos/wesley-dean/bashlog --jq '{id, node_id, full_name}'
```

Use GitHub REST repository IDs and Gitea native repository IDs in the initial adapters, normalized as strings.  This is a recommended design based on the discussion, not a claim that repository IDs survive every possible migration, restore, or provider failure.  The internal UUID is the durable application identity.

### 7.3 Partial discovery and authorization

Discovery is an observation of accessible repositories, not the authoritative project lifecycle manager.  A failed account, a partial page sequence, a rate limit, or lost authorization must not be interpreted as a successful empty inventory.  Record per-account/namespace coverage and errors.  Continue with repositories whose discovery is valid and authorized; mark the overall nightly run as failed if required discovery is incomplete.  For example, if GitHub personal yields 49 repos, GitHub business fails authentication, and Gitea yields 20 repos, the 69 valid discoveries may proceed.  Previously registered projects from the failed account are not deleted or deactivated merely because they were not seen.

The user explicitly wants this policy: ingest valid results despite partial failure and notify the operator via failed nightly status.  Authorization to read source does not itself establish authorization to scan, retain, or transfer security data.  An organization may have contractual, confidentiality, or data residency constraints.  Only expressly permitted scope should participate.  Maintain a current authorization check before consequential operations, including retries and replays, rather than treating an old inventory as perpetual authorization.

Discovery summaries should include account authentication, namespace selection, per-account discovery counts, exclusions, duplicate consolidation, authorization failures, mapping/identity conflicts, eligible projects, and completeness.  A genuinely complete zero-eligible-project run is different from discovery that yielded no trustworthy results.

## 8. Identity, naming, registry, and lifecycle

### 8.1 Application-owned UUIDs and external bindings

The final design uses an immutable application-owned UUID per project, preferably UUIDv4 generated at registration.  The UUID, not a repository name or external native ID, is the internal primary key for registry records, artifacts, checkpoints, configuration references, and application use cases.

| Concept | Authority | Example |
| --- | --- | --- |
| Project UUID | Noctis | `7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51` |
| Source binding | Forge instance + native repository ID | `github:12345678` |
| Current source path | Forge observation | `github.com/wesley-dean/bashlog` |
| Project name | Explicit operator mapping or persistent automatic allocation | `bashlog` |
| Destination binding | Consumer instance + native product ID | `defectdojo-local:42` |
| Analyzer Test binding | Destination / project / stable analyzer stream | DD Test ID, title `megalinter-checkov` |

All IDs in examples are fictional.  Internal UUIDs never change or get reused, including across lifecycle changes or explicitly reconciled migrations.  Source native identifiers and destination IDs are scoped to their installations and retained historically.  Names, namespace, clone URLs, and hostnames are mutable attributes.  Names alone do not establish identity.  A repository ID should be treated as an opaque string; use structured identity fields or an unambiguous encoding when representing composite keys in JSON.

A repository renamed or transferred within the same installation remains the same project if its native ID is unchanged and current authorization permits continued processing.  A repository recreated with the same name but a different native ID is a new project.  A repo migrated to another installation is a new identity unless an operator explicitly reconciles it with an existing project.  Noctis must never infer that a similarly named repo is the same project.  A fork is a distinct repository even if its code resembles the original.  Historical associations and reservations must survive ordinary report expiration.

### 8.2 Automatic and explicit name assignment

The user wants an operator-managed mapping of repository identities to preferred project names, defaulting to slugified repository names.  Earlier examples used `wesley-dean-bashlog` or `github-wesley-dean-bashlog`; the exact canonical slug algorithm (including whether to prefix the forge instance, how to handle Unicode, maximum lengths, reserved characters, and case) has not been finalized.  It must be deterministic, documented, destination-compatible, and collision-aware.  Example explicit override: the GitHub repository `wesley-dean/bashlog` should appear in DD as `bashlog` rather than a longer slug.

For a new project, assign a default name once, persist it, and never regenerate it nightly from the current repository path.  The user explicitly requested automatic numeric collision resolution.  Check both local reservations (including historical, archived, and deleted projects) and current destination occupancy.  If `example` is taken, try `example-1`, then `example-2`, and so on until an available name is found.  Existing assignments do not shift when gaps appear.  Process competing new allocations in a stable order and serialize mutations.  Destination uniqueness/remote concurrency must also be handled; a local lock alone cannot protect against unrelated administrators or another deployment allocating a DD name.

Explicit mappings take precedence over default allocation, but are not silently suffixed.  If an explicit name conflicts with another registered project, report a configuration error.  A new automatically generated name that matches a manually created DD Product must be treated as occupied, not automatically adopted.  An operator-approved explicit adoption/binding mechanism may associate an existing Product with a project after validating it is appropriate and not already reserved.  Decide the exact mechanism during implementation.  A later mapping change is a requested reconciliation/migration, not an implicit product rename, merge, or deletion.

The discussion evolved from path-keyed `repositories.json` to native-ID-keyed overrides, then UUID-based project configuration.  Preserve the capability to configure an explicit name before or during first registration using the forge-scoped native ID (or explicit adoption workflow).  Once registered, the project's editable configuration and persistent state are UUID-keyed.  The exact bootstrap mapping file name/schema and precedence against UUID-specific overrides are open implementation details; do not discard either requirement.  Operator configuration and application-owned assignments must remain separate.

### 8.3 Persistent registry and tombstones

Use a persistent registry with one JSON record per project as a proposed MVP implementation.  This reduces unrelated write contention and enables inspection/recovery; coordinated registry-wide uniqueness is still essential.  The persistence port can permit another backend in the future without changing the identity model.  A single JSON file per project is not by itself a transaction mechanism.

Illustrative record:

```json
{
  "schema_version": 1,
  "id": "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51",
  "state": "active",
  "name": "bashlog",
  "created_at": "2026-12-02T06:00:00Z",
  "updated_at": "2026-12-02T06:00:00Z",
  "source": {
    "forge_instance": "github",
    "native_id": "12345678",
    "namespace": "wesley-dean",
    "repository": "bashlog",
    "default_branch": "main"
  },
  "consumers": {
    "defectdojo-local": {
      "product_id": "42",
      "product_name": "bashlog",
      "engagement_id": "106",
      "tests": {
        "megalinter-checkov": {"test_id": "217", "native_analyzer_id": "REPOSITORY_CHECKOV"}
      }
    }
  },
  "observation": {
    "status": "available",
    "last_seen_at": "2026-12-02T06:00:00Z"
  },
  "history": {
    "source_bindings": [],
    "consumer_bindings": [],
    "project_names": [],
    "state_transitions": []
  }
}
```

This is a schema sketch, not a finalized registry format.  Test stream identity must include the relevant consumer/project/scanner configuration scope; the title alone is a human-readable label.  A previous ID remains reserved even when a source or consumer is rebound.  Record provenance/history of changes so a future recovery can tell who or what made a change and why.  An ID/name reservation is not an assertion that the upstream object still exists.

The lifecycle states explicitly requested by the user are `active`, `archived`, and `deleted`:

| State | Routine processing | Identity, history, and name reservations |
| --- | --- | --- |
| `active` | Eligible, subject to authorization, configuration, and availability | Retain |
| `archived` | Exclude | Retain; explicit restore possible |
| `deleted` | Exclude | Retain logical tombstone; no automatic reuse or reactivation |

The user expressly wants to retain old IDs even if only to prevent reuse.  Tombstones, prior source/destination bindings, and name reservations are independent of scan artifact retention; keep them indefinitely by default.  Any exceptional administrative reclamation or reversal of deleted state would require a separately authorized and auditable reconciliation policy.  Do not implement ordinary deletion as physical removal of the registry record.  A Noctis archive/delete operation must not implicitly delete a DD Product, Test, or historical findings.

Keep lifecycle distinct from observed availability and run coverage.  A project can be `active` yet unreachable, missing, or unauthorized.  Suggested observed statuses: `available`, `missing`, `unreachable`, `unauthorized`; exact values are subject to contract design.  Missing from discovery does not establish deletion, and a token failure does not establish missing source.  Later review favored operator-controlled lifecycle transitions by default, recording observed forge archival/deletion without silently making a permanent internal tombstone.  Upstream archived/forked repository eligibility filters are distinct from internal lifecycle changes.  New observations never reactivate a locally archived or deleted project.

Routine processing selects `state == 'active'` and then checks current authorization, eligibility, configuration, and availability.  An explicitly archived/deleted project or a scope revocation occurring mid-run must prevent further consequential processing even if the run snapshot says it was active at discovery.  Already completed actions cannot be undone by a state check; define practical locking/revalidation boundaries and report any in-flight operations.  This is an implementation detail requiring careful treatment, not a guarantee of instantaneous cancellation.

### 8.4 Registry integrity and ownership

The registry is critical durable application data.  It may be impossible to reconstruct UUIDs, previous associations, and reservations from a fresh forge or DD inventory.  Do not silently initialize a new registry over an existing deployment or artifact store.  Provide validation and documented recovery; preserve backups/snapshots.  Mutations that allocate UUID/name/bindings, reconcile migrations, or transition lifecycle must be coordinated across all runners and manual commands.  Use an MVP single-writer policy with effective cross-process/cross-runner coordination, and atomic record publication.  Do not infer that atomic replacement of individual files ensures global uniqueness.  The design and test of the lock mechanism remain implementation work.

Authority matrix:

| Information | Authoritative source |
| --- | --- |
| UUID, internal lifecycle, automatic name assignment, history | Noctis project registry |
| Explicit configuration/mapping and scan authorization | Operator configuration/current policy |
| Repository metadata and upstream availability | Forge observations |
| Exact scanned revision, inputs, execution outcomes | Immutable scan manifest and raw artifacts |
| DD native IDs and remote existence | Confirmed destination responses/observations, persisted as bindings |
| Triage, false-positive classification, accepted risk, remediation disposition | DefectDojo and its authorized analysts |
| Import completion | Confirmed remote outcome and local checkpoint, with reconciliation if ambiguous |

## 9. Zero-touch onboarding and configuration

### 9.1 Registration flow

The user explicitly wants a new GitHub.com repository under `wesley-dean` to be picked up automatically and have its findings available in DD without manual configuration.  Apply the same principle to any authorized discovery scope in GitHub or Gitea.  Discovery reconciles source observations against the registry.  For genuinely unknown eligible native IDs, allocate UUID, choose a collision-free name, create the registry entry and a basic editable configuration file with inherited defaults, and include the project for scanning and DD provisioning.  Known active projects update observed metadata and retain their identities.  Known archived/deleted projects remain excluded.  Failures in registration must be visible and recoverable; do not regenerate new UUIDs on every failed attempt or overwrite existing operator edits.

Generating a configuration file and registry entry is a multi-file operation.  A crash between writes must be recoverable without silently creating duplicate identities or replacing operator changes.  This was not fully specified in the conversation; establish a conservative initialization/reconciliation procedure and test it.  The same applies to the remote creation of a DD Product before its ID is recorded locally.

### 9.2 Configuration ownership and precedence

Use declarative JSON for Noctis configuration; the user favors JSON for `jq` accessibility even though the core is Python.  MegaLinter continues to use its native YAML configuration, provided through a centrally managed file.  The operator owns deployment settings, initial repository mappings, account/namespace allowlists, and generated per-project configuration after creation.  The application owns the registry and checkpoints.  Do not rewrite operator settings during ordinary discovery or use executable Bash configuration as the Noctis config format.

Use precedence: explicit runtime parameters/CLI overrides > environment variables > JSON configuration > built-in defaults.  Define inheritance between deployment, instance, and project-level settings consistently.  Treat unset runtime parameters as absent, not as defaults that accidentally override JSON.  Define explicit false, null, empty list, and array merge/replacement semantics during schema design.  Unknown fields and incompatible schema versions should be handled deliberately and validated.  Configuration values containing secrets must not be persisted; store only references.

A generated per-project file should be basic and editable, avoiding duplicated concrete defaults that prevent inheritance of later deployment changes.  The user requested basic configuration files with default values.  The agreed direction is to generate a skeleton using default participation and inherited settings, with empty override objects or an explicit inheritance representation.  For example:

```json
{
  "schema_version": 1,
  "project_id": "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51",
  "description": "wesley-dean/bashlog",
  "enabled": true,
  "scanners": {
    "nightly-security": {"configuration": {}}
  },
  "consumers": {
    "defectdojo-local": {"configuration": {}}
  }
}
```

An empty override means inherit; it must not block the deployment-wide default.  If a generated `enabled: true` overrides a deployment-level kill switch, that is a problem; define explicit disable/authorization precedence and fail-safe semantics.  Generated files are created once without clobbering subsequent edits.  Provide effective configuration inspection through a CLI or equivalent diagnostics.  The registry remains authoritative for UUID, name assignment, lifecycle, and bindings.  An operator setting may request a name change; it does not directly rewrite the registry without reconciliation.

### 9.3 Deployment configuration surfaces

Every deployment should be independently configured.  Required configuration surfaces include storage root; plugin search paths; forge instances/accounts, credentials, API paths, scopes, filters; scanner image and tag (or digest), shared MegaLinter configuration file path, concurrency and timeouts; DD hostname/base URL, API base and import/reimport paths, credential reference, product type, engagement identity, optional policy values; retention; and execution/logging policy.  The user explicitly requests configurable DD/SQ hostnames and paths, ML image and tag, shared ML config path, and credential names.  SQ-specific fields are no longer needed for the initial configured deployment but remain a requirement of the future SQ plugin.

A merged example for the MVP (not a finalized schema and not a working deployment configuration):

```json
{
  "schema_version": 1,
  "storage": {"root": "/mnt/main/volumes/noctis/data", "retention_days": 30},
  "plugins": {"search_paths": ["/opt/noctis/plugins"]},
  "discovery": {"include_archived": false, "include_forks": false, "include_private": true},
  "forges": [
    {
      "id": "github",
      "plugin": "github",
      "configuration": {
        "server_url": "https://github.com",
        "api_url": "https://api.github.com",
        "accounts": [
          {"id": "personal", "username": "wesley-dean", "credential_id": "github-personal-token", "include_personal": true, "discover_organizations": false}
        ]
      }
    }
  ],
  "scanners": [
    {
      "id": "nightly-security",
      "plugin": "megalinter",
      "configuration": {
        "image": "oxsecurity/megalinter-security",
        "tag": "<pinned-supported-tag>",
        "config_path": "config/megalinter.yml",
        "workers": 2,
        "timeout_seconds": 600
      }
    }
  ],
  "consumers": [
    {
      "id": "defectdojo-local",
      "plugin": "defectdojo",
      "configuration": {
        "server_url": "https://defectdojo.example.com",
        "api_path": "/api/v2/",
        "import_path": "import-scan/",
        "reimport_path": "reimport-scan/",
        "credential_id": "defectdojo-api-token",
        "product_type": "Source Repositories",
        "engagement": "nightly-security",
        "minimum_severity": "Info",
        "verified": false,
        "close_old_findings": false,
        "workers": 1
      }
    }
  ]
}
```

This example combines earlier proposals; it intentionally omits a real Gitea account for brevity, not because Gitea is optional in MVP.  `30` retention days, worker counts, timeout, product type, engagement title, minimum severity, and other policy defaults are suggested values, not confirmed deployment values.  `verified=false` and closure disabled initially are conservative defaults from the review and need integration validation.  Image names and paths are configurable; resolve and pin actual image digests for runs rather than claiming any illustrative tag exists.  The storage root/config path bootstrapping must be unambiguous (e.g., explicit config path and relative paths rooted in a documented location).  The shared MegaLinter YAML should be read-only to scanner execution and selected authoritatively instead of implicitly accepting repository-local settings.

## 10. Storage and artifact preservation

### 10.1 Operator-managed filesystem

The user considered NFS versus SCP/SFTP versus containerizing transport.  Final direction: leave the mechanism to the operator.  Noctis accepts a persistent filesystem root and expects the necessary semantics.  NFS is the preferred deployment choice in the user's existing NAS/runners environment, not a product dependency.  Local storage for a single runner, or another filesystem that meets the contract, is possible.  Do not implement SCP/SFTP synchronization or require an application container.  Transport provisioning, mounting, credentials, filesystem encryption, backup and disaster recovery remain operator responsibilities.  An installable Python CLI can use upstream scanner containers without building a bespoke orchestrator image or mounting a Docker socket into that image.

The contract must require durable shared visibility across participating runners, sufficient capacity and appropriate permissions, atomic same-filesystem publication, effective cross-runner coordination, and detectable storage errors.  Use a storage preflight that detects an unexpectedly absent or wrong mount in the configured deployment; avoid falling back silently to a local directory if NFS is unavailable.  The operator may supply a mount identity/sentinel or equivalent verification.  The application should not hardcode a NAS path or NFS-only implementation.  Validate these assumptions against the actual deployment, including rename visibility and coordination across runners.

Illustrative layout (supersedes earlier layouts keyed by slugs or forge-native IDs):

```text
data/
    config/
        settings.json
        megalinter.yml
        repositories.json              # possible bootstrap mapping input
        projects/<project-uuid>.json
    registry/
        projects/<project-uuid>.json
    reports/
        <project-uuid>/
            <run-id>/
                manifest.json
                megalinter-reports/
                    ... exactly the scanner-produced tree ...
    runs/
        <run-id>/
            inventory.json
            configuration.json
            discovery/
            scan/
            consumption/defectdojo-local/
```

Directory names and file schemas are illustrative.  If a run may contain multiple scanner instances or repeated scan attempts, a distinct generation identifier or additional scope will be needed to avoid overwriting immutable published output.  This detail remains open; do not overwrite a committed generation in order to retry.  Internal UUIDs are the stable storage keys.  A CLI lookup (`noctis projects locate ...`) can help humans navigate UUID-keyed paths.  A `latest` convenience reference was suggested earlier; if implemented it must be non-authoritative, safely updated, and not used as the input to a specific run's ingestion.

### 10.2 Verbatim directory preservation (explicit latest user decision)

Preserve **the entire `megalinter-reports` directory** as generated, including individual SARIF, aggregate SARIF, all logs, SBOMs, auxiliary JSON, and IDE configuration.  Copy it as-is.  Do not move source files out of it, rename individual files, select only certain artifacts, partition or merge SARIF, normalize paths/content, perform ETL, or otherwise reconstruct the directory during collection.  This supersedes all earlier suggestions of filtering/renaming or excluding the aggregate report from retention.  Selection for ingestion is separate from preservation.

Run MegaLinter in a constrained local working directory.  A trusted preservation operation copies the complete output into a staging location on the persistent filesystem.  Write a separate manifest and validate the copy.  Atomically publish the completed generation by renaming the staging directory on the same destination filesystem (not by moving the original scanner-generated tree).  Consumers read published immutable generations.  Preserve original names, relative hierarchy, and file bytes; this does not imply preserving unsafe special objects, traversing symlinks outside the output tree, executing files, or blindly preserving hostile ownership/permission metadata.  Define a safe handling/failure policy for unexpected object types and report any incomplete preservation.  A directory copied while still being modified is not a trustworthy snapshot; ensure scan execution/output production is finished before publication or explicitly record the failure state.

Keep available output from failed or partial scans as diagnostic evidence; record its incompleteness and select only validated observations for ingestion.  Preserve complete successful zero-finding output as evidence where the tool provides it.  No report or no findings must not be treated as a successful observation without execution evidence.

Storage capacity is not a current constraint.  Compression (e.g., `tar -czf`), cold-storage migration, deduplication, and optional post-processing plugins are post-MVP.  If compression is added later, verify archive integrity before removing uncompressed data, preserve original contents/structure and replay access, coordinate with readers, and maintain independent recoverability.  Do not implement that now.  Retention of complete generations remains MVP; it is distinct from compression and must not expire critical registry state.

### 10.3 Provenance and manifest

For each scan generation record the project UUID, run/generation IDs, scanner instance/plugin identity and version, exact source revision and branch, canonical repository information (without credentials), effective configuration snapshot/checksum, actual container image digest, scan scope and exclusions, start/end/duration, analyzer outcomes, file inventory and checksums, and available vulnerability intelligence versions.  The manifest is outside `megalinter-reports` so scanner output stays untouched.  Preserve a run's effective configuration and ML configuration contents/digest where authorized.  Do not include secrets in snapshots, manifests, logs, or metadata.  The image digest is not sufficient by itself to identify dynamically updated analyzer rules/databases.

A conceptual manifest:

```json
{
  "schema_version": 1,
  "project_id": "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51",
  "run_id": "20261202T060000Z",
  "source": {
    "forge_instance": "github",
    "native_id": "12345678",
    "repository_url": "https://github.com/wesley-dean/bashlog",
    "branch": "main",
    "commit": "<commit-sha>"
  },
  "scanner": {
    "instance": "nightly-security",
    "plugin": "megalinter",
    "plugin_version": "<version>",
    "flavor": "security",
    "image_digest": "<resolved-digest>",
    "configuration_sha256": "<sha256>",
    "duration_seconds": 35,
    "coverage": "partial"
  },
  "analyzers": [
    {
      "native_id": "REPOSITORY_CHECKOV",
      "test_name": "megalinter-checkov",
      "execution_status": "success",
      "artifacts": [
        {
          "media_type": "application/sarif+json",
          "path": "megalinter-reports/sarif/REPOSITORY_CHECKOV.sarif",
          "sha256": "<sha256>"
        }
      ]
    },
    {
      "native_id": "REPOSITORY_TRUFFLEHOG",
      "test_name": "megalinter-trufflehog",
      "execution_status": "success",
      "artifacts": []
    }
  ],
  "files": [
    {"path": "megalinter-reports/megalinter.log", "sha256": "<sha256>"}
  ]
}
```

Fictional manifest, intentionally abridged.  The presence of an analyzer log without a SARIF file does not itself mean partial coverage; the example `coverage` is not an interpretation of the user's real report tree.  The actual manifest must account for every preserved file, expected analyzer outcomes, and explicit reasons for unsupported/not-applicable/missing report types.  Validate integrity before consumption and distinguish completeness from findings.  Checksums provide integrity checking against recorded values, not cryptographic proof of trusted origin against an actor who can modify both artifacts and manifests; storage access controls and backups remain important.

### 10.4 Retention, backup, recovery

Retain immutable complete scan generations for a configurable period.  Thirty days was an illustrative starting point, not the user's confirmed value.  Pending, failed-to-ingest, or indeterminate generations should not be silently deleted by ordinary expiration; document how long failed work remains protected and how an operator can explicitly abandon/purge it.  Keep registry history, old IDs, reservations, and tombstones independently of report retention.  Coordinate expiration with active consumers/replays and avoid following paths outside storage.  No automatic destructive action against DD is implied by local retention.

Priority of backups: registry, operator config, external bindings and reservations are critical and not reliably reconstructable; checkpoints are high value; historical scan observations are not necessarily reproducible and retention/backup are policy-dependent; temporary source checkouts and caches are replaceable if source and tools remain available.  Provide validation/recovery procedures, fail on corrupted or missing registry rather than silently starting over, and test restore against known fixtures.  NAS snapshots are a natural deployment option, but the application does not implement NAS backup management.

## 11. MegaLinter integration and observation integrity

### 11.1 Scanner execution

Use the MegaLinter security flavor in an upstream container.  Image repository/name, tag (or digest), central YAML configuration path, timeouts, worker count, and resource controls are configurable.  Resolve the actual image digest and record it.  Run against the recorded default-branch source revision, not whatever the branch points to when a later retry executes.  Keep local source checkouts and scanner temporary output separate from trusted plugin code and permanent storage.  Use fresh/clean workspaces and ensure the central scanner configuration is authoritative.  Do not source repository-provided executable configuration or grant the scanner forge/DD credentials, a Docker socket, or permanent artifact storage.  Network requirements for obtaining analyzer databases/rules must be explicitly controlled by deployment policy.

The user wants nightly scanning even for repositories whose commit has not changed.  Security posture can change without source changes because vulnerability disclosures, analyzer rules, databases, dependency intelligence, or previous analyzer availability change.  Do not automatically skip unchanged commits as an MVP optimization.  An explicit policy to optimize future scans must account for all security-relevant inputs, not only Git SHA.

The default-branch scan covers source actually checked out and configured analyzers that apply.  Do not represent this as full Git history, all branches, container image scanning, all dependencies, deployed application scanning, or guaranteed coverage of every repository asset.  Some analyzers may produce non-security output even under security-focused configuration (e.g., the provided tree contains JSCPD and Git diff logs).  The user's intent is a security-only scan policy; actual eligibility for findings ingestion must be based on configured analyzer/report semantics, not an assumption that every generated file is a vulnerability report.

### 11.2 Concrete MegaLinter output evidence supplied by the user

The following is the actual example supplied during the conversation (the directory tree is preserved; the shell prompt is omitted):

```text
megalinter-reports/
├── IDE-config
├── IDE-config.txt
├── linters_logs
│   ├── COPYPASTE_JSCPD-SUCCESS.log
│   ├── REPOSITORY_CHECKOV-SUCCESS.log
│   ├── REPOSITORY_DEVSKIM-SUCCESS.log
│   ├── REPOSITORY_DUSTILOCK-SUCCESS.log
│   ├── REPOSITORY_GIT_DIFF-SUCCESS.log
│   ├── REPOSITORY_GITLEAKS-SUCCESS.log
│   ├── REPOSITORY_GRYPE-SUCCESS.log
│   ├── REPOSITORY_KICS-SUCCESS.log
│   ├── REPOSITORY_KINGFISHER-SUCCESS.log
│   ├── REPOSITORY_SECRETLINT-SUCCESS.log
│   ├── REPOSITORY_SYFT-SUCCESS.log
│   ├── REPOSITORY_TRIVY_SBOM-SUCCESS.log
│   ├── REPOSITORY_TRIVY-SUCCESS.log
│   └── REPOSITORY_TRUFFLEHOG-SUCCESS.log
├── megalinter.log
├── megalinter-report.sarif
├── sarif
│   ├── REPOSITORY_CHECKOV.sarif
│   ├── REPOSITORY_DEVSKIM.sarif
│   ├── REPOSITORY_DUSTILOCK.sarif
│   ├── REPOSITORY_GITLEAKS.sarif
│   ├── REPOSITORY_GRYPE.sarif
│   ├── REPOSITORY_KICS.sarif
│   ├── REPOSITORY_KINGFISHER.sarif
│   ├── REPOSITORY_SECRETLINT.sarif
│   ├── REPOSITORY_SYFT.sarif
│   ├── REPOSITORY_SYFT.sarif.syft.json
│   ├── REPOSITORY_TRIVY.sarif
│   ├── REPOSITORY_TRIVY_SBOM.sarif
│   └── REPOSITORY_TRIVY_SBOM.sarif.trivy-sbom.json
└── sbom
    ├── syft.txt
    ├── trivy.json
    └── trivy.txt

5 directories, 33 files
```

The tree confirms 14 analyzer log files and 11 individual `.sarif` files, plus the root aggregate `megalinter-report.sarif` and other outputs.  Three analyzer logs without matching individual SARIF files are COPYPASTE_JSCPD, REPOSITORY_GIT_DIFF, and REPOSITORY_TRUFFLEHOG.  All are labeled `SUCCESS` in this example.  This does not establish why their reports are absent, whether there were findings, or which analyzers support valid empty SARIF.  It is evidence for output structure, not full proof of runtime or coverage semantics.

The user clarified that the SARIF reporter automatically produces both the aggregate and individual scanner files.  There is no need to partition the aggregate report in the MVP.  Preserve the entire report tree; select only appropriate individual SARIF files for DD ingestion, not the aggregate and not auxiliary `.sarif.*.json` files.  The expected candidate pattern from the example is `megalinter-reports/sarif/*.sarif` (regular files only, exact suffix, validated).  Do not pass a broad glob indiscriminately without validating execution evidence and input type.  The fixture should exercise both retention of all files and correct selection of the 11 individual candidates.  Whether each candidate is semantically appropriate and compatible with DD needs analyzer-specific validation.

### 11.3 Stable analyzer identity and naming

The user specified Test names slugified per scanner, e.g., `megalinter-semgrep`.  Use a stable analyzer stream identity that preserves the native identifier and maps to a stable human-readable Test title.  Distinguish analyzers sharing a scanner/plugin, e.g., Trivy and Trivy SBOM.  For the provided example:

| Original file (under `sarif/`) | Proposed DD Test title |
| --- | --- |
| `REPOSITORY_CHECKOV.sarif` | `megalinter-checkov` |
| `REPOSITORY_DEVSKIM.sarif` | `megalinter-devskim` |
| `REPOSITORY_DUSTILOCK.sarif` | `megalinter-dustilock` |
| `REPOSITORY_GITLEAKS.sarif` | `megalinter-gitleaks` |
| `REPOSITORY_GRYPE.sarif` | `megalinter-grype` |
| `REPOSITORY_KICS.sarif` | `megalinter-kics` |
| `REPOSITORY_KINGFISHER.sarif` | `megalinter-kingfisher` |
| `REPOSITORY_SECRETLINT.sarif` | `megalinter-secretlint` |
| `REPOSITORY_SYFT.sarif` | `megalinter-syft` |
| `REPOSITORY_TRIVY.sarif` | `megalinter-trivy` |
| `REPOSITORY_TRIVY_SBOM.sarif` | `megalinter-trivy-sbom` |

These are naming examples, not assertions of DD parser compatibility.  The original filenames and bytes remain untouched in storage.  Store the native analyzer ID in manifests and persistent Test bindings.  Detect collisions where different ML categories/native IDs or configured scanner instances normalize to the same title; do not merge unrelated observation streams merely because their names match.  The exact resolution policy for analyzer title collisions is an implementation question, distinct from the explicitly agreed numeric suffix allocation policy for project names.

### 11.4 Complete, partial, failed, and empty observations

A successful scanner process or the existence of syntactically valid SARIF is insufficient evidence of complete analysis.  Conversely, nonzero scanner exit may represent findings rather than infrastructure failure, and a missing file may be unsupported, inapplicable, or a genuine failure.  Interpret ML behavior in the scanner plugin using selected version's documented/observed exit codes, analyzer statuses, applicability, report generation, and logs.  Record expected analyzers, outcomes, supported artifacts, and coverage evidence; do not assume file absence means zero findings.

| Outcome | Meaning and handling |
| --- | --- |
| Complete with findings | Valid observation; ingest supported reports |
| Complete without findings | Valid observation if execution and empty semantics established |
| Partial | Preserve all output; consume independently valid observations; mark run failed |
| Failed | Preserve available diagnostics; do not assert absence/remediation |
| Skipped by policy | Expected exclusion, not an operational failure |
| Legitimately not applicable | Expected lack of observation for that analyzer; not a failure |
| Missing/unexpected output or unknown coverage | Do not assert success or closure; report failure/uncertainty as appropriate |

Example: analyzer A formerly reported 12 findings, now validly reports 8; analyzer B reports 7 both nights; analyzer C formerly reported 5, fails tonight and produces no valid observation.  The aggregate count appears 9 lower, but C's five are unknown, not remediated.  Even A's four absent findings are only candidates for resolution subject to validated comparison semantics.  Do not close findings from failed/incomplete/missing observations.  Stable per-analyzer Test associations and checkpoints allow valid A and B results to proceed without modifying C's previous findings.

Automatic closure of old findings is disabled initially pending controlled validation, even for apparently complete observations.  If closure is later enabled, require comparable scope and known completeness for the particular stream, not merely a successful project or global scan status.  A scanner with changed rule sets, exclusions, or dependency database can produce a different count without code remediation.  DD triage remains authoritative.  Finding a critical vulnerability is an operational success if observation and required delivery succeeded; a scan producing no findings due to failure is not.

## 12. DefectDojo integration and existing uploader

### 12.1 Destination object hierarchy and provisioning

DD is the sole MVP consumer.  Configurable URL/hostname, base/API paths, credential reference, product type, engagement name, import policy and timeouts must be supported.  The product type and engagement examples (`Source Repositories`, `nightly-security`) are illustrative.  A Noctis project UUID binds to one appropriate DD Product per configured destination instance.  Use a persistent Engagement association for recurring nightly observations and an independently bound Test per analyzer stream.  Persist destination-native IDs (as scoped external IDs) after confirmed creation/adoption.  Use native IDs to continue association across DD renames; if a bound object disappears or is inconsistent, report it and reconcile explicitly.  Do not automatically bind a new project to a preexisting name or silently recreate a deleted bound Product without policy/authorization.

```text
DD Product: bashlog (persisted Product ID)
    Engagement: nightly-security (persisted Engagement ID)
        Test: megalinter-checkov (persisted Test ID)
        Test: megalinter-gitleaks (persisted Test ID)
        Test: megalinter-trivy (persisted Test ID)
        ...
```

Automatic provisioning is necessary for zero-touch onboarding.  Earlier external documentation discussion identified DD's `auto_create_context=true` support for creating missing context and `/api/v2/import-scan/` and `/api/v2/reimport-scan/` endpoints.  These are candidate mechanisms, not a mandate to trust name-based context creation.  The plugin must ensure identity-safe provisioning, distinguish a new object from an existing unrelated object, and reliably record/resolve native IDs.  Validate exact fields, matching semantics, product types, endpoint paths, response/error handling, and permissions against the deployed DD version.  Use explicit object creation and lookup by ID if automatic context creation cannot meet the identity invariants.  Treat ambiguous outcomes conservatively rather than guessing.

Do an initial import/create as required, then reimport into the same stable Test for each analyzer stream.  Avoid routinely creating new Tests for the same observation stream.  The aggregate SARIF file is never an ingestion input even though retained.  Individual per-analyzer SARIF files are consumed from the original stored report tree.  Auxiliary SBOM JSON/logs are not uploaded in the MVP.  The DD plugin validates artifacts and compatibility, not a generic core filename transform.  Do not let one analyzer's result close or modify findings belonging to a different stream.

### 12.2 Existing uploader inspection (historical evidence)

The user initially requested use of their existing `upload-sarif-to-defectdojo` tool: <https://github.com/wesley-dean/upload-sarif-to-defectdojo>.  Earlier in this conversation the GitHub connector retrieved the repository metadata, `README.md`, `AGENTS.md`, decision digest, ADR index, and maintained source `src/upload_sarif_to_defectdojo.bash` on `main`.  The maintained Bash source, rather than the generated root compatibility executable, is the appropriate location for any changes.  The following are observations from that inspection; the upstream repository may have changed since and must be reread before changes.

- Public root executable `upload_sarif_to_defectdojo.bash` is a generated standalone compatibility artifact.  The documented CLI accepts one or more SARIF paths, `-p/--product`, `-e/--engagement`, `-s/--server`, `-b/--branch`, `-d/--date`, `-t/--scan-type`, `-u/--url`, `-c/--config`, `-D/--dryrun`, and other options.  It can be downloaded or run as a container.
- Configuration supports `DD_TOKEN`, `DD_PRODUCT`, `DD_ENGAGEMENT` (default `cicd`), `DD_SERVER_PROTO` (default `https`), `DD_SERVER_HOST`, `DD_SERVER_PATH` (default `/api/v2/import-scan/`), `DD_BRANCH`, `DD_COMMIT_HASH`, `DD_SCM_URL`, `DD_MINIMUM_SEVERITY` (default `Info`), `DD_ACTIVE`, `DD_VERIFIED`, `DD_CLOSE_OLD_FINDINGS`, `DD_CLOSE_OLD_FINDINGS_PRODUCT_SCOPE`, `DD_PUSH_TO_JIRA`, and scan/file type/date settings.
- The inspected source constructed multipart form fields including `active`, `close_old_findings`, `close_old_findings_product_scope`, `engagement_name`, `minimum_severity`, `product_name`, `push_to_jira`, `scan_date`, `scan_type`, `verified`, and file, plus branch, commit hash, and SCM URI when available.  It defaulted to `curl -X POST .../api/v2/import-scan/`, with authorization token and multipart `-F` fields.
- It did not, in the inspected implementation, expose the required `auto_create_context`, stable Test ID/title selection, or complete recurring reimport/reconciliation semantics.  Endpoint path was configurable, but changing a path alone does not establish safe reimport behavior.
- The inspected `curl` construction did not include `--fail` or equivalent HTTP status validation.  An HTTP 4xx/5xx could therefore be mistaken for transport success by the caller.  A targeted fix or independent status validation is necessary before relying on it for checkpoint success.
- The uploader intentionally sources trusted executable Bash configuration; discovery searches current directory, repository root, and home locations for `uploadsarifdd.conf` or `.uploadsarifdd.conf`.  Explicit `--config` is supported and missing explicit configuration fails rather than silently choosing a discovered config.  Never allow it to source configuration from untrusted scanned repositories.  Use a trusted explicit configuration/working directory and restrict secrets.  Default `DD_VERIFIED=true` in that existing tool is not Noctis' desired conservative human-verification policy.
- A glob with no matching files is a successful no-op under the uploader contract; a missing explicit filename is an error.  Noctis must independently validate expected coverage and explicit artifacts rather than accepting no-op as evidence of successful scanning or ingestion.
- Repository governance observed in AGENTS.md requires preserving the public root artifact and documented flags, Bash 4.3+ runtime, network-free behavior tests, credential redaction, dry-run without network, pinned bashdeps dependencies and generated build products.  The trusted executable configuration boundary is governed by ADR-003.  Existing ADRs also address runtime/testing, release classification, bashlog integration, adrctl inventory, Doxygen, distribution artifacts, Dependabot and centralized Renovate.  Review current authoritative documentation before any modification; do not edit generated root script directly or silently override accepted ADRs.

Example historical README usage:

```bash
export DD_TOKEN="${DEFECT_DOJO_AUTH_TOKEN}"
./upload_sarif_to_defectdojo.bash \
  -p "${PRODUCT}" \
  -e "${ENGAGEMENT}" \
  -s "${DEFECT_DOJO_SERVER}" \
  /path/to/SARIF/files/*.sarif
```

The initial design intent remains to reuse this existing tool where practical rather than rewrite it solely because Noctis is Python.  The DD plugin may wrap a pinned, compatible release of the tool.  Necessary changes belong in the uploader repository, with its own reviewed governance, tests, and release.  Whether the uploader or a separate DD-specific adapter operation should provision/resolve objects and reconcile ambiguous imports must be decided from integration evidence.  Do not rely on the tool until its behavior satisfies the Noctis contract; if it cannot, explicitly justify an alternative implementation rather than silently abandoning the reuse request.  No changes to the uploader were made in this discussion.

### 12.3 Finding lifecycle and human decisions

DD is authoritative for triage, false-positive classification, accepted risk, verification, and mitigation status.  Noctis supplies observations and should not indiscriminately reactivate or verify findings merely because they are present again.  Set new machine-observed findings unverified by default as a proposed conservative policy and validate actual DD semantics (including what reimport flags do to existing triage).  Initially disable close-old-findings; later closure policy must be explicitly justified by coverage and comparison evidence.  Use correct scanner stream association and documented DD finding deduplication behavior.  Do not promise that DD will deduplicate arbitrary reports correctly before testing actual analyzer outputs.

### 12.4 Remote mutation, idempotency, and reconciliation

A local checkpoint and a remote HTTP operation are not a shared transaction.  DD may accept a Product creation, Test creation, or reimport before the client loses the connection, crashes, or fails to write a checkpoint.  Treat that as `indeterminate`, not definite failure or success.  Stable destination IDs and observable operation identifiers, where supported, are needed to reconcile.  A retry of a known successful unit should skip by default; a known failed unit may retry according to policy; an indeterminate operation must first reconcile or require operator intervention when the remote API cannot establish what happened.  Never claim exactly-once delivery across arbitrary external services.

Prevent historical reports from superseding newer observations for the same destination/Test stream by default.  Compare durable generation ordering under effective coordination; do not rely solely on timestamps supplied by remote machines.  A late retry after a newer successful import is not automatically safe.  Explicit replay should not silently roll back current findings; an intentionally historical or override mode would require documented and authorized semantics, and possibly a separate destination/Test stream.  DD operations must be serialized as needed across scheduled and manual jobs and across relevant destination associations.

## 13. Execution, checkpoints, orchestration, and failure semantics

### 13.1 Processing phases and independent operation

Originally the user considered separate scheduled jobs for discovery/scanning, DD, and SQ, then asked whether one pipeline or downstream-trigger chaining would be better.  The agreed direction is a single scheduler/orchestrator with independently callable phases.  A job should not hardcode knowledge of the next job.  The orchestrator owns dependencies and aggregation.  Current MVP phases are:

| Phase | Inputs | Durable outputs |
| --- | --- | --- |
| Discovery | Current approved configuration, forge APIs, registry | Reconciled registry/default configs, resolved run inventory, coverage/error records |
| Scan | Run inventory, authorized project state, exact source, scanner config | Complete copied report directories, manifests, per-project/analyzer status |
| Consumption (DD) | Published generation, manifests, registry bindings, current authorization | Confirmed DD associations, per-analyzer ingestion checkpoints, run outcomes |

The design supports new consumer instances later.  DD and future SQ are independent consumers, not prerequisites for one another.  A later post-processing phase could run after consumption without changing observation or evidence semantics.  It is deferred.

The Python CLI should support a complete run and direct phase invocation, with explicit run selection and structured results.  Illustrative commands (not implemented):

```bash
noctis preflight
noctis plugins list
noctis discover
noctis scan --run-id "$RUN_ID"
noctis consume --run-id "$RUN_ID" --consumer defectdojo-local
noctis run
noctis projects list --state archived
noctis projects show bashlog
noctis projects locate bashlog
noctis projects config show bashlog --effective
noctis projects archive bashlog
noctis projects restore bashlog
```

A run identifier is generated at start and passed to every subordinate job.  A timestamp such as `20261202T060000Z` was suggested for readability; guarantee actual uniqueness if concurrent/manual starts occur.  A distinct generation/attempt identifier may be required for immutable repeated scans.  Do not use `latest` for authoritative resume inputs.  A new run captures a resolved inventory, config snapshot, plugin/tool versions, and relevant exact source revisions.  Discovery should be independently restartable; avoid creating new UUIDs or inconsistent run snapshots on restart.

### 13.2 Recovery modes and checkpoint granularity

The user specifically asked how to restart DD if ML succeeds and DD fails without repeating the expensive scan.  Read the exact run's preserved reports and checkpoints; the DD phase can be invoked alone.  Support an orchestrator parameterization analogous to:

```text
RUN_ID=20261202T060000Z
START_PHASE=defectdojo
STOP_PHASE=defectdojo
FORCE=false
```

Parameter names/phase labels are illustrative (generic `consume` plus consumer selection may be preferable).  A direct subordinate DD job with the same run identifier must accomplish the same work.  Optional project filter and explicit force/replay semantics are useful.  Never force reuse of an immutable generation or bypass authorization/freshness safeguards just because a user requests rerun.

Checkpoint progress at run, project, and where necessary analyzer/Test/report operation levels.  If 100 projects were scanned and 73 imported successfully before DD outage, retry only the remaining 27 by default.  If one of a project's four analyzer imports failed, retain the three successful checkpoints and retry the affected unit.  Record artifact digest/generation, destination instance, project UUID, Test/remote IDs, operation result, timestamps and attempts.  A checkpoint must distinguish accepted submission from confirmed completion; mark success only after required remote completion evidence.  Write records atomically and preserve sufficient attempt history for reconciliation and audit.

Suggested states for operations: `pending`, `running`, `success`, `failed`, `skipped`, `indeterminate` (exact vocabulary not fixed).  Coverage and lifecycle states are separate dimensions.  On restart, an abandoned `running` remote mutation may be indeterminate, not simply pending.  Distinguish:

| Operation | Meaning |
| --- | --- |
| Resume | Complete pending/incomplete work with the original resolved run configuration |
| Retry | Reattempt a known failed or reconciled operation, without repeating unrelated successful work |
| Replay | Deliberately consume an existing generation again, potentially under a new explicitly resolved mapping/policy |
| Rescan | Produce a new observation/generation; do not overwrite previous evidence |

Retries preserve original run configuration/mapping, scanner snapshot, and source revision where applicable.  Current credential values are resolved by reference (so rotation works); current authorization/lifecycle restrictions override stale run permission.  Explicitly changed destination bindings/configuration require reconciliation or deliberate replay, not accidental use of newly mapped names.  Record plugin/installed version identity and refuse silent changes that invalidate reproducibility.  The same revision may no longer be retrievable after source removal or history rewrite; fail explicitly when a source-dependent operation cannot obtain it.  DD ingestion of retained SARIF does not require recloning the source, subject to current policy.

### 13.3 Continue valid work, fail incomplete runs

This is an explicit user decision and supersedes the early assistant recommendation to use `UNSTABLE` for partial results.  A nightly run may be partially useful but **must have final FAILURE status** if required discovery, analysis, preservation, or ingestion work is incomplete.  Continue independent safe work, publish valid findings, then report the failure so Jenkins can notify the operator.  Do not stop merely because one repository or analyzer failed; do stop if registry/storage integrity or authorization makes further work unsafe.  The application exposes structured summaries and nonzero exit status for incomplete required work; Jenkins implements notifications.  Do not turn security findings into an operational failure merely because they are severe.

| Condition | Behavior | Overall status if otherwise complete |
| --- | --- | --- |
| Complete scan and ingestion; findings present or absent | Publish valid observations | Success |
| Account discovery fails, others succeed | Process valid authorized discoveries | Failure |
| One repo fails checkout or scanning | Continue others; retain available diagnostics | Failure |
| One analyzer fails | Ingest independently valid analyzer reports; leave failed stream findings unchanged | Failure |
| One DD import fails | Continue independent safe imports; preserve reports | Failure |
| No valid scans available after failures | No invalid ingestion; report failure | Failure |
| Intentionally excluded/archived/deleted project | Skip with reason | Success if no other failure |
| Analyzer legitimately not applicable | Record no applicability; no invented report | Success if no other failure |
| Credential revoked or authorization absent | Do not process affected scope; report unexpected required-work failure | Failure if incomplete required work |
| Registry integrity or persistent storage unavailable | Stop affected/unsafe work; fail closed | Failure |
| Severe findings, complete valid execution | Make findings available; do not treat count/severity as execution failure | Success |

For example, 100 eligible projects, 97 scanned successfully, 95 with completed DD imports: valid findings are published for those completed imports; the overall nightly run fails; failed operations are independently retryable.  In reality the metric should also distinguish project-level success and analyzer-level coverage, not assume one report per project.  Preserve original failed attempt history even if a later resume completes missing work; report recovered status separately rather than rewriting history.

### 13.4 Jenkins deployment

Use one nightly Jenkins scheduling entry, preferably parent orchestration with independently callable Discovery, Scan, and DD subordinate jobs, or an equivalent pipeline that exposes direct phase execution.  The earlier proposal used four subordinate jobs including SQ; current MVP needs three subordinate jobs plus orchestrator if using that model.  The parent can use `agent none` to avoid holding an executor while waiting for downstream jobs, `build(wait: true, propagate: false, ...)` or suitable equivalents to collect outcomes, and aggregate final status after all safe dependent work.  If scan returns partial failure, still invoke DD for validated artifacts.  Do not chain by having each child call the next, or use approximate time-offset cron schedules to guess when upstream is finished.  Avoid `UNSTABLE` as the terminal result for incomplete required work.

An exact schedule is not approved.  An earlier example used `TZ=America/New_York` and `H 1 * * *`; the user's requirement is nightly during otherwise quiet hours.  Make timing an operator-managed Jenkins setting.  Use a run ID parameter, start/stop phase or equivalent direct job invocation, optional repository filter, and explicit resume/replay flags as appropriate.  The CLI should be usable without Jenkins; Jenkinsfiles should be thin wrappers for scheduling, runner assignment, credential bindings, phase orchestration and result notification.  Use appropriate Jenkins credentials IDs (secret text) with phase-scoped binding; do not call a Jenkins API from the core to retrieve secrets.  Test dynamic credential selection with the actual Jenkins pipeline environment.

Initial worker count should be conservative and configurable (two ML workers and one DD worker were suggested).  Use bounded concurrency and measure scan durations, CPU/RAM/disk/network contention, and DD processing.  A sequential portfolio scan is already plausible overnight at the reported 35 seconds per repo.  Scheduler `disableConcurrentBuilds()` can prevent overlapping parent invocations but is insufficient to serialize independently invoked subordinate/manual commands.  Establish real coordination for registry mutations, destination/Test operations, generation publication, and retention across participating runners.  Jenkins locks may be sufficient for a Jenkins-only execution path, but standalone CLI operations must honor the same safety contract or be explicitly prohibited from bypassing coordination.  Avoid implementing a general-purpose distributed scheduler or database before a demonstrated need.

## 14. Security boundaries, credential resolution, and supply chain

### 14.1 Credential references and scoping

All forge accounts and DD destinations need configurable credential identifiers.  Future SQ requires its own token.  The initial deployment has at least one GitHub PAT, one Gitea PAT, and one DD API token; multiple accounts can require many credentials.  The user explicitly requested credential names rather than token values in config.  Use Jenkins secret bindings in Jenkins deployments and externally injected environment values or a credential-provider implementation for independent CLI operation.  Credential resolution is an application port; the core need not know Jenkins.  No secret values in config, registry, manifests, CLI args, logs, or persisted requests/responses.

Example IDs: `github-personal-token`, `github-business-token`, `gitea-personal-token`, `defectdojo-api-token`; all are illustrative.  Use dedicated read-only forge credentials with only authorized scope for repository metadata and checkout.  Noctis has no legitimate requirement to create branches, push commits, open PRs, or modify source repositories.  DD credentials require only the authority necessary to inspect/provision designated context and import/reimport findings.  Exact permission scopes and whether separate provisioning/ingestion identities are necessary remain deployment validation questions.  Prefer least privilege, TLS verification and controlled endpoint configuration, not blanket access or insecure TLS flags.

| Operation | Secret scope |
| --- | --- |
| Discovery for one account | That authorized forge account credential |
| Source checkout | Selected authorized forge credential, outside scanner container |
| MegaLinter scanning | No forge/DD credentials; only explicitly authorized scanner-specific resources if needed |
| DD consumption | Appropriate DD credential only; no source checkout credential required |
| Future source-dependent SQ | Relevant source checkout credential and SQ token in separate scoped operations |

Construct a minimal subprocess environment rather than inheriting all parent variables.  Mask and redact credentials in diagnostics and avoid exposure via command lines, shell tracing, credential-bearing clone URLs, or untrusted plugin output.  Jenkins masking is not by itself isolation.  Prototype dynamic multi-account binding and test that unrelated secret values are absent in scanner and plugin environments.  The existing Bash uploader passes a token to curl via a header argument; its process exposure and logging behavior should be assessed in the trusted ingestion context, not assume it is safe for arbitrary untrusted co-tenants.

### 14.2 Trusted versus untrusted execution

The trusted control plane comprises the Python core, trusted installed plugins, operator configuration, orchestration, credentials, and publication mechanism.  Treat repositories, repository-local config, scanner outputs, dependency metadata, SARIF, and logs as untrusted input.  The scanning environment should be constrained: temporary workspaces, appropriate container security and resource limits, read-only central config, controlled network egress, no unnecessary host mounts or Docker socket, no access to permanent NFS registry/artifact tree, no unrelated jobs' secrets or workspaces.  Do not let scanner configuration from arbitrary source override the operator's centrally managed security policy or execute unintended repository commands.  Some analyzers may need network/data caches; determine actual requirements and permit only needed resources.  Assess cache poisoning and cross-project contamination when sharing scanner caches.

Plugins themselves are trusted executable dependencies.  A separate process is an organizational/runtime boundary, not an OS sandbox.  Search directories must be operator-managed and protected from untrusted modification, not scanned source or artifact locations.  Validate manifest and executable paths, contract versions, configured selection, provenance, and plugin installation identity; avoid remote auto-discovery/install/update.  A compromised installed plugin may exercise granted privileges, so apply dependency management, version pinning, code review, limited credentials, timeout/output bounds, and execution environment controls.

Copying a full report directory does not authorize following malicious symlinks, special devices, FIFOs, hardlink tricks, path traversal, or executing content.  Treat reports as sensitive and untrusted before validation and ingestion.  Prevent tampering by scanner after copy/publication.  Verify artifact paths and digests when consuming, ensure records refer to the intended project/generation and analyzer stream, and fail conservatively when integrity is uncertain.

### 14.3 Organizational and deployment isolation

A deployment is the primary administrative/security boundary.  User access to an organization does not automatically authorize security scanning or copying its results to a privately operated DD/NAS.  Use explicitly permitted accounts/namespaces, inclusion/exclusion policies, least privilege, and current authorization checks.  Multiple deployments may share the software distribution but must be capable of separate configuration, storage, credentials, runners, scanner config, destination instances, and retention.  If contractual isolation is required, do not rely solely on different JSON files; enforce appropriate physical/logical isolation of data and execution environments.

SARIF, logs, auxiliary JSON, and SBOMs can expose source snippets, secrets, private hostnames, identifiers, infrastructure details and exploitable findings.  Complete retention increases evidence value and sensitivity, not an objection to the user's retention decision.  Apply appropriate NAS permissions, backup security, encryption policy, restricted access, and secure retention/destruction.  Keep the registry protected against corruption or malicious edits.  No external upload or client scope should be enabled merely because the operator has a configured account.

### 14.4 Software engineering governance

Noctis itself will have access to sensitive source and security reporting infrastructure and is a supply-chain target.  Adopt the user's released coding standards where applicable after repository creation.  Do not invent the current contents of those standards or override governance.  Establish reproducible/pinned deployment dependencies, versioned and checksummed releases, secure review gates, structured credential-redacted diagnostics, deterministic offline tests, and explicit authorization for live integration tests.  Record actual versions/digests of external images, plugins and dependencies; use centrally managed Renovate for applicable dependency maintenance as appropriate.  The user's project conventions emphasize inspectability, auditability, readability, maintainability, and surgical changes over minimizing files/commits.  A new meaningful architecture decision should be recorded in an ADR; do not silently supersede an accepted ADR.

## 15. Operational interfaces and open implementation choices

### 15.1 Preflight and diagnostics

A common preflight should verify configuration/schema versions, plugin search paths/manifests, configured plugin availability and contracts, required executables, persistent storage identity/read/write/rename expectations, registry integrity and uniqueness, shared ML config readability, credential reference resolution, and destination/forge connectivity where appropriate.  A preflight for one phase should not require unrelated credentials or dependencies.  Expose actionable errors, not an apparently successful empty inventory.  Distinguish failures of preflight from failures discovered during actual work.

CLI operations should support project and registry inspection (by UUID and unambiguous name), effective configuration, locating reports, listing plugins/capabilities, inspecting a run's inventory and progress, and authorized lifecycle operations.  The proposed CLI spellings in this document are examples; formal interface and exit status contracts are not yet fixed.  Use structured output suitable for Jenkins and automation, and useful human-readable diagnostics.  A project's human description may reflect its current path; it should never be an identity key.

A run summary should report authorized eligible projects, exclusions and reasons, account/namespace coverage, new registrations, collisions/reconciliation errors, scan and analyzer coverage, valid artifact counts, DD provisioning/import outcomes, retries/indeterminate results, skipped/failed projects and analyzers, and overall operational status.  Separate security findings from execution status.  Do not include secrets, sensitive finding details by default in notifications, or claims that a successful run means security is guaranteed.  Jenkins sends notifications on failure, ideally with a run identifier and enough safe context to inspect and resume.  The original failed run remains auditable even after a later recovery.

### 15.2 Reversible implementation choices deliberately left open

The following details were not settled and should not be elevated into immutable decisions without justification:

- Exact minimum Python version, dependency manager and dependency set, package build/publish tooling, Python class/module layout, and logging format.
- Final schema versions and field names for manifest, config, plugin protocol, registry records, operation state, and run summaries; exact command-line flags and exit codes.
- Slugification and encoding rules, collision handling for analyzer titles, default name namespace/prefix, maximum lengths, and how name lookup interacts with multiple consumer instances.
- Exact DD Product Type and Engagement names, first-import and reimport API fields, native ID adoption mechanism, deduplication and triage behavior, and policy for empty reports.
- Credential-provider implementation details, environment binding convention, per-account access selection/fallback, token scope, and optional split of provisioning vs ingestion privileges.
- Atomic registration and registry locking mechanism under the actual filesystem, crash recovery strategy, generation ordering/attempt IDs, and authoritative state publication boundaries.
- Default retention period, exception handling for unfinished work, NAS mount identity verification, backup strategy, and exact runner labels/worker counts/nightly time/notification channel.
- MegaLinter version, reporter/analyzer capabilities, central configuration enforcement, database-update egress requirements, exact exit/log semantics and compatibility for per-analyzer SARIF.
- Which reference plugins are bundled in the first release and how operator-managed plugin packages are installed; the runtime contract remains installation-agnostic.

Do not let open implementation choices delay foundational ADRs.  Instead, preserve governing constraints, use proofs of concept to resolve external unknowns, and document subsequent decisions with new or superseding ADRs when consequential.

## 16. Architectural risk register and early validation plan

The Owl Mode review identified no fundamental blocker, but several high-impact uncertainties.  The following risk register consolidates the review and later refinements.  Severity indicates consequences if the issue is unresolved; it is not a measured probability or confidence score.

| Risk | Severity | Required mitigation / evidence |
| --- | --- | --- |
| DD creates duplicates or attaches findings to the wrong Test/Product | Critical | Verify stable native bindings, creation/adoption, per-analyzer initial import/reimport, collision behavior and actual DD API responses. |
| Missing/failed analyzer incorrectly treated as zero findings and closes historical findings | Critical | Establish analyzer status and empty/report support semantics; preserve diagnostics, do not infer remediation, disable closure initially. |
| Registry loss or corruption leads to new UUIDs or accidental destination adoption | Critical | Backup/restore procedures, registry validation, explicit initialization, tombstone preservation, fail-closed corruption tests. |
| Unauthorized organization scanning or export of sensitive evidence | Critical | Explicit authorization scope, deployment isolation, current authorization checks, scoped credentials, documented operator duties. |
| Untrusted source gains access to runner/Docker socket/secrets/NFS | Critical | Constrained scan execution, trusted central config, minimal mounts/env, no Docker socket to scanner, tested isolation and safe report copy. |
| Remote mutation accepted but no successful checkpoint recorded | High | Indeterminate state, remote reconciliation, stable IDs, documented non-exactly-once delivery, controlled retries. |
| Concurrent processes claim the same name/UUID or reimport out of order | High | Single-writer registry mutation, cross-runner coordination, destination stream locks, remote occupancy/reconciliation checks. |
| Old generation supersedes newer DD observations | High | Durable freshness/generation ordering and default rejection of stale replay. |
| Plugin injection or version drift changes trusted behavior | High | Operator-only install paths, inert manifests, versioned contracts, pinned identity, no auto-download, path validation and controlled upgrades. |
| Artifact paths/links or malformed/huge reports compromise consumer | High | Safe copy, file type/path validation, checksums, response/output limits, trusted staging and constrained access. |
| Incomplete account enumeration reported as complete zero repositories | High | Per-account/page/namespace coverage, partial failure reporting, no implicit lifecycle changes. |
| DD reimport changes human triage or verification state | High | Validate parser/reimport behavior with explicit analyst changes, use conservative flags and preserve human decisions. |
| Shared storage unavailable or silently becomes local mountpoint | High | Preflight identity and write/read/rename tests, stop unsafe work, cross-runner visibility and failure simulations. |
| Retention deletes work still pending or destroys identity history | High | Preserve unfinished work by policy, separate registry retention, coordinate readers/expiration. |
| Config or authorization changes between scan and consumption | High | Immutable run snapshot plus current lifecycle/authorization checks; explicit reconciliation/replay. |
| Scanner cache/database/network behavior changes without source change | High | Record available versions, nightly scan unchanged source, explicitly control egress and caches, validate scope. |
| Future SQ source-dependent replay cannot retrieve old source | Deferred/high for SQ | Keep exact revision and capability contract; validate source retention/retrieval before implementing SQ. |
| ML or DD runtime exceeds expected nightly window | Moderate | Benchmark actual deployment and tune bounded concurrency; do not promise runtime. |
| Development becomes overengineered before end-to-end validation | High | Vertical slices, early live POCs, defer speculative integrations and infrastructure. |

### 16.1 Proofs of concept to perform early

**POC A: Contract and restartability.**  Install synthetic forge, scanner, and consumer executables in a configured plugin path; discover them without code changes, run a complete workflow with deterministic fixtures, simulate consumer failure after partial work, and resume without repeating successful scan/import operations.  Verify invalid contract/version/output/timeout handling, credentials absent from unrelated subprocess environments, and persisted state.  No network required.

**POC B: MegaLinter observation integrity.**  Run the intended pinned security image and shared configuration against authorized representative repos (Bash, Python, infrastructure/container configuration were suggested).  Capture the actual `megalinter-reports` tree and validate exact per-analyzer SARIF selection.  Exercise findings, no findings, analyzer unsupported/not-applicable, scanner or analyzer crash, timeouts, and partial coverage.  Establish what exit codes/logs/file existence mean for the selected version, and confirm no repository-local configuration can undermine the central policy.  Use the user-provided tree as a deterministic fixture.  Determine whether Syft/Trivy SBOM reports are valid and appropriate for DD's SARIF parser; preserve all output regardless.  Measure actual durations and directory sizes.

**POC C: DefectDojo lifecycle.**  In an authorized test context, create a Product and Engagement, bind native IDs, import two independent analyzer reports into correctly named Tests, reimport new results, and confirm stable Test IDs and finding behavior.  Test collisions with an unrelated preexisting Product, explicitly approved adoption, destination rename/missing object, manual triage, empty/missing/failed analyzer observations, HTTP error status, timeout/connection loss after accepted mutation, reconciliation, and stale generation rejection.  Verify API fields/permissions against installed DD.  Determine required changes and released version of the user's existing uploader; don't change its public contract without governance.  Leave closure disabled until evidence supports it.

**POC D: Distributed persistence.**  Copy/publish from one Jenkins runner and read/retry from another.  Verify original scanner tree byte contents and structure, manifests/digests, failed-scan diagnostics, interrupted copy behavior, missing/wrong NFS mount handling, cross-runner registry mutation coordination, lock recovery, simultaneous scheduled/manual consumption, and retention interaction.  Restore a sample registry with historical names/IDs from backup and prove new allocations respect reservations.

**POC E: Credentials and isolation.**  Use multiple GitHub/Gitea accounts with test tokens and allowed scopes, verify per-operation secret binding and no leakage through scanner environment, reports, clone URL, logs, or saved config.  Exercise plugin manifest injection from untrusted source, unsafe report links/paths, attempted scanner access to shared storage, central config enforcement, and safe network/resource policy.  Verify permitted namespace restrictions and that credential failures cause incomplete discovery rather than registry deletion.

**POC F: End-to-end zero-touch nightly workflow.**  Create or use a newly authorized repository with no existing registry/config/DD Product.  Observe automatic project UUID/name/config creation, scan, full preservation, DD context/Test provisioning, and valid findings.  Repeat with same repo (including unchanged source), rename, archived/deleted project, reused old name with distinct native ID, and partial failures.  Demonstrate failed nightly status and notification while valid independent findings are accessible in DD.  No manual per-repository setup should be required within approved scopes.

The original Owl review included a separate SQ proof of concept (automatic project creation, `sonar.sarifReportPaths`, source path normalization, analysis completion and timings).  This now belongs to the backlog.  Do not treat validation of SQ as a prerequisite for Noctis MVP acceptance.

## 17. ADR drafting inventory and guidance

The prior discussion proposed a 28-ADR list during Owl Mode and a revised 35-ADR list after identity and lifecycle refinements.  The following is the revised inventory to use as a drafting starting point.  These are **not yet actual ADR files**, and titles/numbers may be consolidated as long as no substantive decision or rationale is lost.  The revised numbering supersedes references to ADR-009 or ADR-010 from earlier planning conversations.  No existing Noctis ADR corpus was provided or inspected.  Once created, follow the repository's actual ADR tooling and governance.

Use `Accepted` status for ADRs intended for incorporation, per the user's established project convention: review and incorporation constitute acceptance.  This handoff itself is not an acceptance action.  Each ADR should thoroughly record context, constraints, decision, rationale, assumptions, considered/rejected alternatives, consequences/tradeoffs, expected outcomes, compatibility/migration implications, validation requirements and links to related ADRs.  Avoid prescribing reversible implementation details without necessity.  Distinguish architecture decisions from evidence still to be collected.

### 17.1 Foundational architecture

| ADR | Title | Required substance, rationale and relationships |
| --- | --- | --- |
| 001 | Adopt Python as the Primary Implementation Language | Python suits structured domain, API, state and testing complexity; Bash considered and remains valid for existing tools/plugins.  No mandatory rewrite.  Relate to 002, 007, 008, 005 and 035. |
| 002 | Adopt Clean Architecture and a Plugin-Based Microkernel | Domain/application-owned ports, external adapters, composition/runtime separation; no product-specific core; reject hardcoded integrations and unnecessary framework abstractions.  Relate to 006-010, 017, 027. |
| 003 | Establish Independently Executable Processing Phases | Discovery, scan, consume (DD initially); durable interfaces; source and evidence independence; future optional phases without speculative implementation.  Relate to 004, 018-025. |
| 004 | Separate Application Execution from External Orchestration | Installable CLI independent of Jenkins; single nightly scheduler, thin orchestrator and independently callable jobs; reject guessed schedules and chained child triggers.  Relate to 003, 005, 021, 024, 025, 027. |
| 005 | Distribute the Application as an Installable Python Package | Isolated install and console command; upstream tool containers; reject mandatory custom application image and privileged nested Docker; publication channel/minimum version open.  Relate to 001, 004, 035. |

### 17.2 Plugins and integrations

| ADR | Title | Required substance, rationale and relationships |
| --- | --- | --- |
| 006 | Discover Operator-Installed Plugins at Runtime | Configured search paths, inert manifest discovery/registry, no hardcoded registration or auto-install; missing/duplicate/incompatible error handling; distinguish discovery component from core.  Relate to 002, 007-008, 029. |
| 007 | Establish Versioned, Language-Independent Plugin Contracts | JSON request/response, kinds/capabilities, configuration validation, contract versioning and conformance; no implicit Python-only plugin requirement.  Relate to 006, 008-010, 034. |
| 008 | Execute Plugins as Independent Processes | Subprocess boundaries, scoped env, diagnostic/exit semantics, timeouts and limits; not security sandbox; reject arbitrary in-process imports/sourcing.  Relate to 007, 027-029. |
| 009 | Normalize Multi-Forge, Multi-Account Repository Discovery | Uniform GitHub/Gitea model; arbitrary hosts/API paths; namespaces including potential nested groups; authorized scopes; dedup by native ID; account failures partial, not deletion.  Relate to 011-016, 025, 027, 030, 033. |
| 010 | Establish Scanner, Artifact, and Consumer Capability Contracts | Scan/consume integration-specific behavior, evidence vs selection; generic consumer with future requires-source capability; SARIF first-class without speculative formats.  Relate to 002, 003, 007, 018-019, 026, 031, 033. |

### 17.3 Identity and lifecycle

| ADR | Title | Required substance, rationale and relationships |
| --- | --- | --- |
| 011 | Adopt Application-Owned UUIDs and External Identity Bindings | Immutable UUIDs, native opaque IDs scoped to stable forge/consumer instance, mutable names, rename/recreate/migration reconciliation; reject names/credentials as IDs.  Relate to 009, 012-015, 026. |
| 012 | Establish Persistent Project Registry and Lifecycle Management | Active/archived/deleted, lifecycle vs availability vs coverage, operator authority; registry governs eligibility; recheck current authorization/lifecycle; no destructive remote effects.  Relate to 011, 014-015, 020, 024-025, 030. |
| 013 | Allocate Project Names and Resolve Naming Collisions Deterministically | Persistent default slug, `-1`, `-2`, etc., historical reservations and DD occupancy, explicit mappings keyed by stable identity/UUID, explicit adoption, no auto-suffix for explicit conflict.  Relate to 011-012, 015-016, 024, 026. |
| 014 | Automatically Register Authorized Repositories and Generate Default Configuration | Zero-touch onboarding, UUID/config creation, inheritance and no clobber, recoverable initialization; no reactivation of archived/deleted projects.  Relate to 009, 011-013, 015-016, 024-026, 030. |
| 015 | Preserve Historical Identities, Bindings, and Tombstones | Old IDs/names retained by default, logical deletion, no automatic reuse; explicit migrations/rebindings; separate report retention, registry recovery.  Relate to 011-014, 020, 026. |

### 17.4 Configuration and persistence

| ADR | Title | Required substance, rationale and relationships |
| --- | --- | --- |
| 016 | Use Layered Declarative JSON Configuration | JSON, inherited defaults, runtime > env > JSON > built-in; no embedded secrets; central native ML YAML; immutable per-run resolution with current auth override.  Relate to 006, 009, 013-014, 019, 023, 027. |
| 017 | Delegate Persistent Storage Provisioning to the Operator | Filesystem contract, NFS deployment not dependency, detect wrong/unavailable mount; reject application-owned SCP/SFTP, mandatory container/storage provisioning; cross-runner semantics.  Relate to 018-021, 024, 030. |
| 018 | Preserve Complete Scanner Output Directories Verbatim | Copy entire `megalinter-reports` as-is, no renames/ETL/selection during copy, include aggregate/logs/SBOM/failed evidence; safe object handling; consumption independent.  Relate to 010, 017, 019-020, 026, 028, 031. |
| 019 | Establish Immutable Scan Generations, Manifests, and Provenance | Atomic publication, UUID/run/attempt, full checksums, exact revision/image/config/analyzer outcomes; current vulnerability intelligence; separate manifest; no overwrite.  Relate to 016-018, 021, 023, 031, 035. |
| 020 | Establish Retention, Backup, and Recovery Responsibilities | Operator backup/restore, registry critical, no silent reset, report lifecycle/unfinished work protection, no registry expiration or remote destructive action, compression deferred.  Relate to 012, 015, 017-019, 021, 024, 033. |

### 17.5 Execution and consumption

| ADR | Title | Required substance, rationale and relationships |
| --- | --- | --- |
| 021 | Support Checkpointed Execution and Independent Phase Recovery | Persistent run/project/analyzer state; retry DD only; skip confirmed work; atomic updates, independent valid progress.  Relate to 003-004, 019, 022-025. |
| 022 | Establish Idempotent Consumption and Remote State Reconciliation | Remote/local nontransactionality, indeterminate status, reconcile, no exactly-once promises; prevent stale generation overwrite.  Relate to 021, 023-024, 026. |
| 023 | Distinguish Resume, Replay, and Rescan Operations | Original immutable run config vs explicit new replay, new generation, current lifecycle/auth and credentials, old result restrictions.  Relate to 012, 016, 019, 021-022, 030. |
| 024 | Establish Bounded Concurrency and Coordinated Registry Mutations | Bounded worker pools, single-writer registry and cross-runner locks, destination stream coordination, avoid overlapping manual/scheduled work; no unnecessary database.  Relate to 012-015, 017, 019-022, 025-026. |
| 025 | Continue Independent Work While Reporting Incomplete Runs as Failures | Partial discovery/scan/import continues safely; final FAILURE, notification, structured summary; fatal integrity/authorization stops; security findings distinct.  Relate to 003-004, 009, 021, 031-032. |
| 026 | Establish Persistent DefectDojo Product, Engagement, and Test Associations | Auto provisioning/adoption, native scoped bindings, per-analyzer slug title (`megalinter-semgrep`), consume individual SARIF only, original directory unchanged, stable reimport, triage and closure safety; reuse existing uploader where proven.  Relate to 010-015, 018-019, 021-024, 027, 031-032. |

### 17.6 Security and observation integrity

| ADR | Title | Required substance, rationale and relationships |
| --- | --- | --- |
| 027 | Abstract Credential Resolution and Enforce Least Privilege | Credential names, Jenkins binding/CLI injection, multiple accounts, minimal scoped env, no secrets in state or scanner, read-only forge, limited DD authority.  Relate to 004, 008-009, 016, 028-030. |
| 028 | Isolate Untrusted Source Analysis from Trusted Orchestration | Constrained scanner, no Docker socket/forge/DD secrets/permanent report store, central config, controlled egress, safe artifact copy, cache and untrusted source boundaries.  Relate to 018-019, 027, 029-031. |
| 029 | Establish Plugin Trust and Software Supply-Chain Boundaries | Plugins trusted executable dependencies, inert manifest discovery, protected paths, verified version/contract, pinning and no auto-install; process not sandbox.  Relate to 006-008, 027-028, 035. |
| 030 | Preserve Deployment and Organizational Data Isolation | Explicit authorized namespace scope, current lifecycle/auth checks, sensitive full reports, isolated client deployments; no inference from read access alone.  Relate to 009, 012, 016-017, 023, 027-028. |
| 031 | Distinguish Complete, Partial, and Failed Security Observations | Analyzer-level outcomes, applicability, empty vs missing, unchanged commit still scans, closure disabled until tested, no claims from absent reports.  Relate to 010, 018-019, 025-026, 032, 035. |
| 032 | Separate Operational Execution Status from Security Posture | Vulnerability count/severity not execution failure, no findings not security guarantee, DD analyst triage authority, independent summary/reporting.  Relate to 025-026, 031, future FIP. |

### 17.7 Engineering governance

| ADR | Title | Required substance, rationale and relationships |
| --- | --- | --- |
| 033 | Define Initial Integration Scope and Extension Policy | GitHub/Gitea/ML/DD only; SQ/GitLab/GHE validation/FIP/SBOM/compression/postprocessing/backlog; no speculative implementation.  Relate to 002-005, 009-010, 020, 026. |
| 034 | Establish Deterministic Testing Through Synthetic Plugins | Offline core/conformance and mocked external boundaries; unknown plugin end-to-end, recovery and isolation tests; explicit live POCs; no mutable service dependency in unit tests.  Relate to 007-008, 019-026, 027-032. |
| 035 | Establish External Tool and Dependency Version Management | Pin/version/digest images, plugin/runtime/deps, preserve actual run config, governed upstream uploader changes, reviewed releases, reproducible dependencies and Renovate.  Relate to 001, 005-008, 019, 029, 031, 034. |

Suggested future repository documents: `doc/architecture.md`, `doc/decisions.md` (3-5 sentence contextual summaries linking governing ADRs), `doc/adr/README.md` (inventory in the form governed by repository ADR tooling), `doc/development-plan.md`, `doc/backlog.md`, `doc/risk-register.md`, and `doc/glossary.md`.  If the repository adopts adrctl-generated inventory conventions, follow its existing tooling and do not hand-edit generated portions.  The actual ADR archive should be directly extractable at repository root and should not include unrelated implementation or governance files unless requested.  The next request may be to produce that archive from this handoff; do not confuse this document with the finished ADRs.

## 18. Development plan: feature and user-story level

This is the planning basis for GitHub milestones and user stories, not an instruction to create issues, approve them, or implement them automatically.  The conversation proposed 10 features and 65 user stories; the inventory below retains that structure and expands the proposed acceptance criteria while incorporating the final design.  Story IDs are planning identifiers, not GitHub issue numbers.  Feature and story names may be refined during review.  Technical tasks and PRs are deliberately not defined yet.

### 18.1 Development governance

Apply the user's established development workflow when creating the new repository and its issues:

- Features and milestones are interchangeable concepts; one feature corresponds to a milestone.  Issues and tickets are interchangeable.
- User stories describe stakeholder value and observable acceptance criteria.  They are not preapproved technical tasks.  Review user stories before decomposition.
- The `approved` label is the authoritative approval signal.  For a user story it authorizes decomposition; for a technical task it authorizes execution.  Material changes require removing approval until renewed.
- Technical tasks must be sized to correspond one-to-one with a single PR.  If a task is too large for one reviewable PR, split before implementation.  Prefer cohesive, surgical changes, `agent/` branches, and the established review/merge process.
- Keep unapproved work in backlog; approved tasks move to Todo, started work to In Progress, completed work to Done.  Any in-progress child technical task implies the parent story is In Progress.  Use the user's project/milestone conventions, including stories and tasks in milestones and excluding PRs.
- Track progress by completed versus remaining equal-weight technical tasks at story and feature/milestone after each merged PR; do not invent task counts before decomposition.  Group related stories appropriately.
- Follow current repository standards and ADR governance after creation.  Read README, AGENTS, documentation, ADRs, and decision summaries before implementing changes.  Use existing standards adoption workflow where applicable.  Do not create unrelated cleanup or silently supersede accepted decisions.  The code owner/review workflow remains independent of issue approval.

The acceptance criteria below are proposed observable outcomes, not exhaustive test cases.  In later issue drafting, each story should have context, actor/value, acceptance criteria, dependencies, relevant ADRs, scope boundaries, validation, and links to its parent milestone.  No technical tasks should be generated until the story is approved.

### Feature 1: Project foundation

**Objective:** Establish a governed, installable and testable Python application with a stable CLI and maintainable engineering baseline.  **Depends on:** founding ADRs and repository creation.  **ADR focus:** 001-005, 033-035.  **Exit evidence:** clean installation, basic commands, offline tests, and documented standards.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 1.1 | As a maintainer, I can develop the application under established engineering standards. | Applicable released standards adopted and recorded; ADRs and repository instructions define authority; checks and release expectations documented without contradicting local decisions. |
| 1.2 | As an operator, I can install the application into an isolated Python environment. | A versioned package builds and installs into a clean environment; console command is available; prerequisites and supported Python version are documented; no custom orchestration image is required. |
| 1.3 | As an operator, I can invoke the application through a documented CLI. | Help/version and initial command structure work; errors have meaningful exit status and diagnostics; CLI operates independently of Jenkins; no secrets required for help. |
| 1.4 | As a maintainer, I can execute deterministic tests without external services. | Ordinary tests execute offline with fixtures/fakes; no real token, forge, scanner container or DD required; tests are repeatable and failure evidence is actionable. |

### Feature 2: Plugin architecture

**Objective:** Establish the stable public extension contract without hardcoded integrations.  **Depends on:** Feature 1 (installable core and test baseline).  **ADR focus:** 002, 006-010, 027-029, 034-035.  **Exit evidence:** POC A with previously unknown synthetic plugins.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 2.1 | As an operator, I can configure locations containing installed plugins. | Multiple trusted search paths supported; manifests discovered without execution; missing or unsafe paths handled according to documented policy; no network install/update. |
| 2.2 | As an operator, I can enumerate available plugins and their capabilities. | Registry lists IDs, kinds, versions and capabilities; unconfigured plugins are not executed; duplicate IDs and incompatible manifests are explicitly reported. |
| 2.3 | As a plugin developer, I can implement a documented, versioned integration contract. | Versioned JSON envelopes and forge/scanner/consumer semantics documented; subprocess protocol defines stdout/stderr, exit, limits, secret handling; synthetic plugin works with no core edits. |
| 2.4 | As a plugin developer, I can validate my plugin against contract-conformance tests. | Reusable fixtures validate manifest, requests/responses, capability and failure semantics; a language-independent executable demonstrates conformance offline. |
| 2.5 | As an operator, I receive meaningful errors when plugins are missing, incompatible, or malfunctioning. | Missing configured plugin, bad version/response, nonzero exit, timeout and output-limit cases fail explicitly; no silent fallback or false success; unrelated safe work can continue where appropriate. |

### Feature 3: Configuration and persistence

**Objective:** Provide operator-owned deployable configuration, persistent storage, and secret-reference resolution.  **Depends on:** Features 1-2 interfaces; some work may proceed in parallel with Feature 2.  **ADR focus:** 016-020, 027, 030.  **Exit evidence:** validated configuration and shared storage contract with no embedded credentials.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 3.1 | As an operator, I can configure deployments through JSON files. | Versioned schema supports plugin instances, settings, allowed scopes, storage, references and overrides; invalid configurations identify actionable problems; central ML YAML path remains configurable. |
| 3.2 | As an operator, I can override configuration using environment variables and runtime parameters. | Documented precedence is exercised including unset/false/empty cases; project defaults inherit correctly; effective config can be inspected with secrets absent. |
| 3.3 | As an operator, I can provide persistent storage through an operator-managed filesystem. | Configurable storage root and layout; local and intended shared filesystem operations meet contract; missing/wrong storage fails visibly; no automatic NFS/SCP provisioning. |
| 3.4 | As an operator, I can reference externally managed credentials without storing secret values in configuration. | Credential IDs resolve through an injected provider; separate account/destination scopes; missing reference fails affected operation; no values in persisted records or unrelated subprocesses. |
| 3.5 | As an operator, I can validate my deployment before processing repositories. | Phase-aware preflight checks schema, plugins, storage, registry, dependencies/config paths and applicable connectivity/credentials; no unrelated secret binding needed; failures actionable. |

### Feature 4: Project registry

**Objective:** Preserve identities and associations over repository, destination, and lifecycle changes, with zero-touch onboarding.  **Depends on:** Features 1, 3 and common identity/discovery contract from Feature 2.  **ADR focus:** 011-016, 020, 024, 026, 030.  **Exit evidence:** registry tests for rename, transfer, recreation, collision, archival/deletion, recovery and automatic default generation.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 4.1 | As an operator, I can maintain durable project identities independent of external repository names. | New project receives immutable UUID; source/destination IDs scoped to instances; duplicate source binding resolves to one UUID; registry is durable and inspectable. |
| 4.2 | As an operator, I can preserve project associations across repository renames. | Same native ID with changed path/authorized namespace updates metadata only; UUID, name and previous DD binding remain; recreated name with new ID does not merge. |
| 4.3 | As an operator, I can map repositories to existing or preferred project names. | Native-ID bootstrap and UUID overrides support preferred name; explicit adoption validates existing DD association; conflicts or mapping changes require reconciliation, no silent merge. |
| 4.4 | As an operator, I can rely on automatic numeric suffixes to resolve naming collisions. | Occupied `example`, `example-1` results in `example-2`; check registry history and remote occupancy; stable ordering and serialized allocation; no silent suffix of explicit override. |
| 4.5 | As an operator, I can archive, restore, or logically delete projects. | Active/archived/deleted supported; non-active excluded; restore is explicit; ordinary transitions do not delete DD objects; current lifecycle checked before consequential operations. |
| 4.6 | As an operator, I can retain historical identities and prevent unintended reuse. | Old native bindings/names and deleted tombstones retained independently of report expiry; explicit migration preserves history; missing source/destination cannot implicitly reassign identity. |
| 4.7 | As an operator, I can inspect projects, their configuration, and their external associations. | CLI lists by state and locates UUID/name/path; displays effective config, bindings and historical reservation/availability metadata safely; ambiguous names are not guessed. |
| 4.8 | As an operator, I can automatically register newly discovered repositories using inherited defaults. | New authorized repo gets UUID, persistent name and minimal editable config without intervention; retries recover interrupted registration; existing edits preserved; archived/deleted records not reactivated. |

### Feature 5: Repository discovery

**Objective:** Enumerate authorized GitHub and Gitea repositories consistently across installations, accounts, and namespaces.  **Depends on:** Features 2-4 contracts and credential resolution.  **ADR focus:** 009, 011-016, 025, 027, 030, 033.  **Exit evidence:** normalized inventory, multi-account deduplication and safe partial failure.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 5.1 | As an operator, I can discover repositories hosted on GitHub. | GitHub adapter handles authenticated enumeration/pagination, private/archived/fork metadata, REST native ID, default branch/commit and configured API URL; validates actual GitHub.com behavior. |
| 5.2 | As an operator, I can discover repositories hosted on Gitea. | Gitea adapter returns the same normalized contract, native ID and revision metadata; handles pagination/auth and configurable instance URLs; no core-specific branch required. |
| 5.3 | As an operator, I can configure multiple forge instances and accounts. | Multiple accounts/installations of either type are supported through config alone; each uses its scoped credential; equal native IDs in different installations remain distinct. |
| 5.4 | As an operator, I can authorize and restrict discovery across namespaces and organizations. | Explicit scope, include/exclude globs and account policies are validated; exclusions take precedence; unauthorized scopes not scanned; nested namespace model can accommodate later adapters. |
| 5.5 | As an operator, I can avoid duplicate projects when multiple accounts discover the same repository. | Multiple authorized access records consolidate on forge-scoped native ID; deterministic credential selection; one registration and scan, not one per account. |
| 5.6 | As an operator, I can reconcile discovered repositories with the persistent registry. | Metadata updates, new registration, rename/reuse behavior and explicit migrations obey identity/lifecycle invariants; upstream absence does not silently delete or reactivate. |
| 5.7 | As an operator, I can continue processing valid discovery results when another account fails. | Account/page failures are distinguishable from complete empty inventory; valid authorized results remain eligible; no registry deletion; run summary and final result indicate failure. |

### Feature 6: Scanning and artifact preservation

**Objective:** Generate trustworthy security observations and preserve the complete report output unchanged.  **Depends on:** Features 2-5 interfaces; POC B can begin early with authorized fixtures/repositories.  **ADR focus:** 010, 017-019, 024-025, 027-028, 031-035.  **Exit evidence:** real ML output and deterministic fixture coverage, failed scan diagnostics, exact report copy.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 6.1 | As an operator, I can scan eligible projects using MegaLinter's security flavor. | ML plugin uses pinned configured image/config and exact recorded revision; authorized active project only; checkout and scanner isolated; findings not treated as infrastructure failure; unchanged commit still eligible nightly. |
| 6.2 | As an operator, I can configure the MegaLinter image, tag, and shared configuration path. | Deployment/project policies resolve configurable image/tag/config; actual digest and config checksum recorded; central config authoritative; limits and supported version documented. |
| 6.3 | As an operator, I can retain complete `megalinter-reports` directories without transformation. | Whole tree copied unchanged, including aggregate SARIF/logs/SBOM/aux files; no rename/partition/ETL; safe copy rejects unsafe objects; atomic publication prevents partial reads. |
| 6.4 | As an analyst, I can inspect the provenance and integrity of a historical scan. | UUID, run/generation, source SHA, actual tool/plugin/config identity, analyzer outcomes and checksums recorded; verification detects corruption; no credential values in provenance. |
| 6.5 | As an analyst, I can distinguish successful, empty, incomplete, and failed security observations. | Validated ML semantics distinguish findings, zero, unsupported/not applicable, missing and failed; no file-existence-only success; per-analyzer coverage evidence; partial run marked failed. |
| 6.6 | As an operator, I can retain diagnostic artifacts from failed scans. | Available output preserved with failure/coverage metadata; invalid or partial observation not asserted complete; valid independent reports eligible for ingestion; failure remains auditable. |
| 6.7 | As an operator, I can constrain concurrent scanning and resource consumption. | Configurable bounded workers/timeouts/resource controls; isolated workspaces and appropriate network policy; failed scans do not block others unnecessarily; measured deployment behavior documented. |

### Feature 7: DefectDojo integration

**Objective:** Publish valid individual analyzer observations to durable DD associations without manual onboarding or corruption of human triage.  **Depends on:** Features 2-4 identity/config, Feature 6 artifacts, Feature 8 checkpoint primitives as needed.  **ADR focus:** 010-015, 018-019, 021-027, 031-035.  **Exit evidence:** POC C in installed DD, stable IDs across repeated imports, safe handling of ambiguity and failure.  The existing uploader may need its own separately governed upstream work before this feature is complete.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 7.1 | As an operator, I can configure my DefectDojo instance, API paths, and credential references. | URL/base/import/reimport paths, token ID, product/engagement/policy settings configurable; scoped auth and response validation; no secret in state; actual installed API version tested. |
| 7.2 | As an operator, I can automatically provision DefectDojo Products and Engagements. | New authorized project obtains correct Product/Engagement without manual UI; persistent native IDs; existing unrelated Product treated as collision; explicit adoption; ambiguous creation reconciled. |
| 7.3 | As an operator, I can automatically provision analyzer-specific Tests. | One stable Test per analyzer stream with slug title like `megalinter-semgrep`; native ID and stream identity retained; distinct streams not merged; repeated execution does not create duplicate Tests. |
| 7.4 | As an analyst, I can access findings from individual MegaLinter SARIF reports. | Select validated original `sarif/*.sarif` artifacts; ignore aggregate and aux files for ingestion; map appropriate analyzer and commit metadata; actual DD parser compatibility demonstrated. |
| 7.5 | As an analyst, I can receive updated findings through recurring reimports into stable Tests. | Initial import and reimport target correct Test ID; repeated runs update intended findings; no duplicate routine Tests; HTTP/remote completion failures not reported as success. |
| 7.6 | As an analyst, I can preserve existing finding triage and disposition decisions. | Controlled tests with analyst triage verify reimport behavior; unverified defaults and closure disabled initially; missing/failed analyzer cannot imply remediation or reset independent stream. |
| 7.7 | As an operator, I can reconcile interrupted or indeterminate imports. | Simulate remote accepted/local checkpoint missing; mark indeterminate and query/reconcile before retry; unresolved ambiguity requires operator intervention; no exactly-once assertion. |
| 7.8 | As an operator, I can prevent historical results from inadvertently superseding newer observations. | Compare durable generation ordering at destination stream; concurrent/manual and scheduled operations coordinated; older retry rejected by default; explicit replay semantics documented. |

### Feature 8: Recovery and orchestration

**Objective:** Coordinate independently callable phases with durable checkpointing and accurate failure semantics.  **Depends on:** Features 2-4 infrastructure; develops alongside Features 5-7.  **ADR focus:** 003-004, 019, 021-025, 031-032, 034.  **Exit evidence:** synthetic and real partial-failure recovery without repeated successful scans.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 8.1 | As an operator, I can execute all processing phases through a single invocation. | New unique run ID, resolved inventory/config, discovery -> scan -> consume dependency order; no timing guess; summaries and final status reflect required work. |
| 8.2 | As an operator, I can execute individual phases independently. | Direct CLI for discovery, scanning and named consumer; prerequisites validated; specific run ID and durable inputs; no reliance on earlier workspace or Jenkins. |
| 8.3 | As an operator, I can restart incomplete work using a persistent run identifier. | Checkpoints loaded from storage, original resolved config retained, current auth/lifecycle checked; abandoned running operations classified/reconciled; no silent overwrite. |
| 8.4 | As an operator, I can retry failed imports without repeating successful scans. | Scenario: 100 scans, DD succeeds for 73 then fails; restart only remaining 27 projects/analyzer units; no ML invocation or successful import repeat by default. |
| 8.5 | As an operator, I can deliberately replay previously preserved artifacts. | Explicit replay distinct from resume/rescan; artifact integrity and current authorization validated; mappings and stale generation protections enforced; original evidence unchanged. |
| 8.6 | As an operator, I can continue independent work after recoverable failures. | Partial account/scan/analyzer/import failure does not block independent valid work; unsafe registry/storage failures stop; no fabricated observations. |
| 8.7 | As an operator, I receive a failed run status whenever required processing is incomplete. | Nonzero result and explicit failure for partial required work; no `UNSTABLE` final substitute; valid findings still delivered; expected exclusions/not applicable distinguished; vulnerabilities alone do not fail run. |
| 8.8 | As an operator, I can inspect structured execution summaries. | Run/project/analyzer coverage, provisioning and import status, pending/failed/indeterminate operations, skipped reasons and safe retry information available; attempt history retained. |

### Feature 9: Jenkins integration

**Objective:** Operate Noctis nightly with controlled resources, secret bindings and failure notification.  **Depends on:** Features 1-8 executable phase interface (can prototype bindings and runner behavior early).  **ADR focus:** 004, 017, 021-025, 027-030.  **Exit evidence:** scheduled end-to-end run, cross-runner persistence, failed-but-useful results and notification.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 9.1 | As an operator, I can schedule nightly security scanning. | Single operator-configured nightly trigger, no guessed child offsets; run IDs unique; orchestrator does not unnecessarily occupy runner executor while waiting. |
| 9.2 | As an operator, I can execute phases through independently callable Jenkins jobs. | Discovery/scan/DD callable with run ID; parent coordinates dependencies and results; direct DD retry uses same stored reports; jobs do not invoke one another implicitly. |
| 9.3 | As an operator, I can bind Jenkins-managed credentials to their appropriate operations. | Multiple configured secret-text IDs resolve for correct forge account or DD operation; scanner receives no forge/DD token; no secret in logs or snapshots; CLI remains independent. |
| 9.4 | As an operator, I can receive notifications when a nightly run fails. | Partial required work yields Jenkins FAILURE after valid work is consumed; notification includes safe run/resume context; actual notification channel configurable; findings alone not operational failure. |
| 9.5 | As an operator, I can prevent conflicting scheduled and manually initiated operations. | Parent concurrency and cross-job/CLI registry, destination and retention coordination tested; competing runs cannot duplicate identities or regress newer results; locks recover safely. |
| 9.6 | As an operator, I can distribute scanning across appropriately configured Jenkins runners. | Runner selection configurable; shared storage validation; artifact written by one runner can be consumed by another; bounded resource policy and missing-mount handling demonstrated. |

### Feature 10: Operational readiness

**Objective:** Make the MVP safely operable, recoverable, documented, and releasable.  **Depends on:** Features 1-9, with security/backup checks performed throughout development.  **ADR focus:** 017-020, 024-035.  **Exit evidence:** tested operations/recovery, controlled live integration, documented deployment, versioned release.

| Story | User story | Proposed acceptance criteria |
| --- | --- | --- |
| 10.1 | As an operator, I can expire complete scan generations according to retention policy. | Configurable expiry of eligible complete generations; no silent deletion of pending/indeterminate work; preserve registry/tombstones; coordinate readers; compression remains backlog. |
| 10.2 | As an operator, I can validate and recover the persistent project registry. | Corrupt/missing registry fails closed; documented backup/restore and explicit initialization; restored UUID/bindings/reservations verified; no auto-adoption or new registry over existing data. |
| 10.3 | As an operator, I can deploy the application without exposing privileged credentials to scanned repositories. | Trusted plugin paths, minimal env/mounts, no scanner Docker socket or permanent store access, central config enforcement, safe artifact handling; isolation tests demonstrate constraints. |
| 10.4 | As an operator, I can maintain isolated deployments for separate organizational contexts. | Separate configuration, approved scopes, storage, credentials and destinations supported; document enforceable runner/data isolation; no accidental cross-deployment association or export. |
| 10.5 | As an operator, I can install, configure, upgrade, and troubleshoot the application using maintained documentation. | Deployment/preflight/config examples, plugin install, Jenkins setup, failure/retry, retention, backups, security and upgrade instructions; limits and unsupported integrations explicit. |
| 10.6 | As a maintainer, I can verify the complete workflow against supported integration environments. | Authorized live tests prove ML/DD behavior, GitHub/Gitea discovery, zero-touch onboarding, partial-failure recovery, and repeated imports; supported versions/evidence documented; SQ/GitLab not required. |
| 10.7 | As a maintainer, I can publish versioned, validated application releases. | Package and reference plugin distribution versioned; tests and contract compatibility verified; dependency/tool provenance and checksums available; release follows applicable governance. |

**Total:** 10 features; 65 proposed user stories (4 + 5 + 5 + 8 + 7 + 7 + 8 + 8 + 6 + 7).  Do not create or approve issues merely because this document contains them.

### 18.2 Delivery strategy and dependency sequencing

Use vertical slices to test the highest-risk integrations early.  The feature numbering is logical grouping rather than a rigid waterfall.  Some stories in Features 6-8 must be exercised early to avoid building a complete abstract registry and only then discovering integration constraints.

| Slice | Purpose | Evidence |
| --- | --- | --- |
| A: Architecture proof | Minimal Python core, config, contracts, synthetic plugins, durable run state | Unknown synthetic plugin runs without core changes; failure and resume proven offline. |
| B: Integration proof | One authorized GitHub repo -> ML -> complete report copy -> DD | Actual individual SARIF import/reimport and native Test associations; status semantics and no false closure. |
| C: Portfolio expansion | Registry, zero-touch config, multiple accounts, Gitea, identity/history | Renames, collision suffixes, tombstones, dedup and partial discovery demonstrated. |
| D: Operational integration | Independent phases, shared storage, Jenkins, notification, retention | Cross-runner restart, partial failure publishes valid findings and reports FAILURE; current auth and locks honored. |
| E: Production readiness | Hardening, recovery, docs, controlled live tests, release | Acceptance criteria and POCs evidenced; backup restore, supported versions and known limitations documented. |

Feature dependencies should be resolved at story level during review; avoid circular hard dependencies such as requiring all of Feature 7 before implementing the checkpoint primitives it uses in Feature 8.  Shared contracts and minimal state primitives enable the initial vertical slice, then more sophisticated behavior can be added incrementally.  Do not assign delivery estimates until scope and POC outcomes support them.

### 18.3 MVP acceptance checklist

The project is not ready merely because a nightly job launches.  The MVP is complete when the following observable outcomes are demonstrated in an authorized environment:

- Installable Python CLI operates without Jenkins; runtime discovers unknown compatible executable plugins without core changes.
- GitHub and Gitea support configurable installations/accounts/authorized namespaces and deduplicate by native repository identity.
- Internal UUIDs, historical bindings, stable names, numeric suffix collisions, lifecycle states and tombstones behave correctly.
- New authorized repository obtains default editable config and DD findings without manual UI or per-repo configuration; old inactive records remain inactive.
- Exact source revision and configured ML security scan executed with scoped isolation; full report directory copied verbatim and immutable, with separate checksummed provenance.
- Individual analyzer SARIF ingested into correct persistent DD Product/Engagement/Test IDs; aggregate retained but not ingested; repeated reimports avoid routine duplicate Tests and preserve triage.
- Coverage distinguishes findings, empty, missing, partial and failed observations; closure conservative; severe findings do not cause false operational failure.
- Failed DD operations restart from persistent artifacts/checkpoints without ML rerun; indeterminate operations reconcile; older results cannot silently regress newer ones.
- Independent valid work continues through partial failures; nightly Jenkins status is FAILURE and operator notified when required work incomplete.
- Shared filesystem and registry coordination, backups/recovery, current authorization/lifecycle, credential isolation, safe copying and retention tested.
- Configurable endpoints, paths, images/tags, credential IDs, retention and deployment scopes documented; supported versions verified and backlog explicitly deferred.

## 19. Glossary and conventions

| Term | Meaning in Noctis |
| --- | --- |
| Deployment | Independently configured operational/security boundary, including allowed sources, storage, execution and destinations. |
| Forge | Source hosting platform, such as GitHub or Gitea. |
| Forge instance | Stable operator-defined identifier for one forge installation, with configurable URLs. |
| Account | Authentication identity/credential reference with an authorized discovery scope. |
| Namespace | User/org/group path containing a repository; may be nested for future adapters. |
| Native repository ID | Opaque forge-provided identity scoped to a forge instance; source external binding, not internal primary key. |
| Project | Noctis-owned durable record identified by UUID, representing an authorized source association and its observation/destination history. |
| Project name | Persistent human-readable reporting label, explicitly mapped or automatically assigned; not identity. |
| Registry | Durable application-owned project records, lifecycle, bindings and historical reservations. |
| Tombstone | Logically deleted record retained to reserve identity/history and prevent accidental reuse. |
| Plugin | Operator-installed executable integration conforming to a versioned contract. |
| Plugin instance | Configured use of an installed plugin, e.g., `github`, `nightly-security`, `defectdojo-local`. |
| Scanner | Integration producing observations/artifacts (MegaLinter in MVP). |
| Analyzer | Individual tool/check executed by scanner, e.g., `REPOSITORY_CHECKOV`. |
| Artifact | Untrusted scanner-produced file/tree preserved verbatim as evidence. |
| Scan generation | Immutable preserved output and associated manifest for a particular observation; distinct from a retry that creates new output. |
| Manifest | Separate metadata and checksummed inventory describing scan inputs, execution, coverage and artifact provenance. |
| SARIF | Static Analysis Results Interchange Format; individual files are MVP DD ingestion inputs. |
| Consumer | Integration selecting and delivering artifacts, potentially managing remote objects and findings. |
| DD Product / Engagement / Test | DefectDojo destination hierarchy; persistent associations per project and analyzer stream. |
| Analyzer stream | Stable identity of an observation series within project/scanner/consumer scope; slugified Test title is a label. |
| Run | An orchestration invocation/identified inventory of required work; persisted independently of Jenkins workspace. |
| Checkpoint | Durable state of a unit of work, including confirmation or indeterminate outcomes and relevant identity/digest. |
| Resume / retry / replay / rescan | Distinct operations for finishing work, retrying failure, re-consuming old evidence, or producing new evidence. |
| Coverage | Completeness/applicability of actual security observations; independent of vulnerability count and project lifecycle. |
| Operational failure | Required execution incomplete or unsafe; final nightly status FAILURE, even if valid findings were delivered. |
| FIP | Fewer Incidents Playbook, prospective downstream security intelligence use case. |
| Feature / milestone | Planning grouping; user stories require approval before technical-task decomposition. |

## 20. Chronological design record and selected conversation excerpts

This appendix preserves the evolution of the discussion.  The user statements in blockquotes are verbatim or selected verbatim excerpts (omissions are indicated when applicable).  Assistant responses are condensed paraphrases unless explicitly identified as quotations.  Earlier responses are historical context, not governing decisions where they conflict with the consolidated design.  The real MegaLinter file tree is reproduced in Section 11 instead of duplicated here.

### 20.1 Initial idea: local nightly security observation

User:

> I'm thinking out loud here..  I have a bunch of repos, as you know, and I'm wondering what the effort would be to setup a service locally that would run the MegaLinter security image against each of the nightly on my local hardware, then upload the results to DefectDojo (also hosted locally).  I don't want to have to create project manually through the DefectDojo (DD) user interface, so I'm wondering if it would be possible to slugify a repo's name, then query the DD API to see if that project exists; if not, created it.  Then, upload the results using my [https://github.com/wesley-dean/upload-sarif-to-defectdojo](https://github.com/wesley-dean/upload-sarif-to-defectdojo) tool.  What do you think?  Alternatively, I also run a Sonarqube (SQ) instance locally, but that can involve some tweaking to get right on an arbitrary project.  Ideally, it would be both DD and SQ, possibly configured the same way with regards to slugified repo names.  It would run through my local Jenkins instance in the middle of the night when everything else is quiet.  MegaLinter has a SARIF reporter that can be used to feed DD.  I don't recall if SQ accepts SARIF or not.

Assistant direction: A central Jenkins pipeline can discover repositories, execute scanner containers, and publish independently to DD and SQ without changing every repository.  The discussion identified DD automatic context creation and recurring reimport capabilities and SQ's `sonar.sarifReportPaths` analysis parameter.  The assistant inspected the existing uploader via GitHub and identified the current import endpoint, missing context/Test parameters, and HTTP status validation gap.  It recommended a separate orchestration project, keeping the uploader a single-purpose dependency.  It raised security isolation, coverage, provenance, separate destination outcomes, and actual-version testing.  SQ was originally part of the plan and later deferred.  Estimated hours at this point were only exploratory.

### 20.2 Shared report storage, separate phases, and deterministic scheduling

User:

> Ok.  Suppose that we create a volume on the NAS mounted via NFS on each runner.  The volume would be used to store SARIF output.  For example, `/mnt/main/volumes/sarif/data/reports/<slugified-repo-name>` .  We would run MegaLinter with its security flavor for each repo and store the results on that share.  After the SARIF reports are produced, then we would run a second job to do the DD (re-)importing.  I suspect it will run comparatively quickly.  After that, similarly, we would run yet another job that would do the SQ (re-)importing.  Only the security scans would be run, so the resulting SARIF files, while they could contain arbitrary findings, would only be security-related by nature of how it's run here.  Since we can get the MegaLinter security scanner down to ~35 seconds per repo, we're looking at maybe an hour or two a night for the SARIF generation and maybe a few minutes for the DD and SQ ingestion.  I'm wondering if it doesn't make sense to have one pipeline that does all three phases so that we're not doing odd scheduling to increase the probability that a given job has completed when we need it done.  Alternatively, perhaps we have the last step of one pipeline (e.g., MegaLinter) call the next pipeline (e.g., DD).

Assistant direction: One scheduled orchestrator and independently executable child jobs; do not schedule by guessed time offsets or have children invoke their successor.  Treat reports as persistent intermediate artifacts, not transient CI outputs.  Capture run IDs, exact revision, image digest, per-report checksums, and checkpoints.  Use durable run-specific input rather than `latest`; publish completed staging directories atomically.  A failed DD ingestion should be retryable without scanning again.  SQ would need exact historical source and path mapping for SonarScanner; defer certainty about its timing.  Suggested 30-day retention and conservative worker counts were examples, not user commitments.  Original example Jenkinsfile used `UNSTABLE` for partial work, superseded later by explicit FAILURE requirement.

### 20.3 Repository-to-project mappings and restartability

User:

> Interesting.  I think that we ought to also include a mapping of repos to project names with the project names defaulting to the slugified repo names.  That way, if, for example, `wesley-dean/bashlog` could be mapped to `bashlog` even if `bashlog` isn't the slugified named (`wesley-dean-bashlog`).  We would store that configuration locally in a YAML or JSON file.  Probably JSON for `jq` purposes.
>
> I see four phases now: discovery, scanning with MegaLinter (ML), DD, and SQ.  I'm wondering if ML succeeds but DD fails for some reason, how could I restart the DD phase without having to go through the (expensive) ML phase again?

Assistant direction: Separate discovery from scan, each phase accepts common run ID and uses durable artifacts.  Keep repository identity, storage slug, and mapped project name separate.  JSON configuration stores exceptions/default inheritance, not exhaustive manually maintained inventory.  Parameterized start/stop phase, project filter, force flag; direct DD child job also supported.  Per-project checkpointing means retry remaining 27 rather than all 100 if 73 succeeded.  A remote accepted operation followed by local crash is ambiguous; safe reimport and reconciliation matter.  Use immutable resolved run config by default and reject stale imports.  Later refined to per-analyzer checkpoints and UUID-keyed storage; SQ removed from MVP.

### 20.4 Operator-owned storage and configurable integrations

User:

> This sounds very good.  The SQ and DD hostnames and paths would need to be configurable, as would the ML image and tag.  A shared ML configuration file (also on the shared volume) with a configurable path would be needed.  Auth tokens for DD and SQ which would be stored as credential names.
>
> I wonder if it makes more sense to scp/sftp the files around instead of relying on NFS.  Or, the process is containerized and we opt not to expose the transport mechanism and, instead, leave it to the operator to manage the storage.  If we went with a container, then it's on us to build and store an image, so we may be trading one storage problem for another.

Assistant direction: Operator supplies persistent filesystem, with NFS natural for current infrastructure; no SCP/SFTP transport in app, no mandatory custom orchestrator image.  Keep upstream tool containers, external orchestration, JSON settings and shared ML YAML.  Runtime > env > JSON > built-ins, reference Jenkins credentials rather than actual tokens.  Scope credentials and paths to phase; scan temporary local workspace then trusted copy to permanent storage.  A CLI and preflight make Jenkins a thin wrapper.  The storage contract needs atomic publication, visibility, permissions and failure detection, not merely a path.

### 20.5 Multiple GitHub and Gitea accounts, organizations, future GHE and GitLab

User:

> we'll also need credentials for interacting with GitHub and Gitea.

User:

> also, I have multiple GitHub accounts plus my accounts typically belong to multiple organizations.

User:

> the same could be said about my gitea accounts (although it isn't at the moment)

User:

> I may be accepting a project in the near future that relies on GitLab.  I'm not prepared to do work on that now as it's not yet billable; it's just an example.  Some projects I've had are hosted on GHE, too.

Assistant direction: Separate forge instance, account identity, and discovery scope.  Same schema/contract for GitHub and Gitea, multiple installations, configurable API base, multi-account and multi-organization discovery, include/exclude policies, native IDs and deduplication across accounts.  Use dedicated read-only credentials.  Normalize namespace rather than one-level organization to allow future nested GitLab groups.  GHE configuration can fit GitHub adapter; actual compatibility must be tested.  GitLab implementation deferred until needed.  Client/employer read access is not permission to scan and export results; explicit scope and deployment isolation are essential.  Different deployments can share software without commingling data or secrets.

### 20.6 Runtime-discovered plugins and choice of Python

User:

> I'm thinking in terms of a clean architecture, modular approach.  The adapters would be "plugins" that would be discovered at runtime.  The tooling we build wouldn't be responsible for finding those plugins or importing them, just knowing which location(s) to scan to find them.

Assistant direction: Core consumes abstract registry; a separate discovery/runtime component enumerates configured trusted locations and validates inert manifests.  Operator installs and updates plugins; no hardcoded product-specific registry or remote automatic retrieval.  Extend plugin model to forge, scanner, consumer.  Language-independent executable subprocess protocol with JSON input/output, stderr diagnostics, scoped credential injection, versioning and limits.  Separate process is not a security sandbox.  Test with a previously unknown synthetic plugin.  Reference plugins may initially reside together but must use the same public contracts as external ones.

User:

> I'm considering building this in Python instead of Bash.  What do you think?

Assistant direction: Python is better suited to the now-substantial domain/config/state/HTTP/validation/test complexity.  Bash remains useful and existing uploader need not be rewritten.  Retain language-independent process plugin protocol instead of importing arbitrary modules into core.  Standard library plus minimal justified dependencies; isolated installable package, CLI, bounded workers, no unnecessary service frameworks or database.  Earlier example tree separated domain/application/ports/infrastructure and plugins.  Revised subjective estimates were 53-92 engineering hours for Python versus 76-134 for Bash at the then-current scope; not a benchmark or final estimate.

### 20.7 Owl Mode architecture review

User:

> Can you use Owl Mode to look at this idea and think through perspectives we may have missed?  Assuming none, my next request would be to ask for an archive of ADRs that I can ingest into a brand new repo.

Assistant invoked the Owl Mode skill and reviewed the visible design from multiple perspectives.  Its central finding was that integrity of security observations is at least as important as generating them.  The review identified:

- Repository name/path is not lifetime identity; retain native IDs and independent destination mappings.
- A syntactically valid report does not establish completeness; failed/skipped analyzer output must not imply remediation.
- Local checkpoint and remote mutation are not atomic; indeterminate status/reconciliation needed, no exactly-once promise.
- Unchanged commits can become vulnerable; scanner rules and DB versions matter.
- Scanner/source are high-risk boundaries; isolate credentials, Docker socket, shared storage and config.
- Dynamic plugins are executable supply-chain dependencies, not automatically safe.
- SARIF/logs can expose sensitive data; separate deployment contexts and explicit authorization.
- Filesystem contract must support visibility, atomicity, coordination, mount failure detection, retention and recovery.
- SQ is source-dependent, requiring exact revision access and more validation; historical SHA alone is not a guarantee of retrieval.
- Credential provider is an abstraction; dynamic Jenkins binding and minimal child environments need testing.
- Operational success and security posture are separate dimensions.
- Run config snapshot is immutable; resume/replay/rescan differ and stale imports are dangerous.

The review recommended limiting initial scope and testing six early areas (plugin contract, ML coverage, DD lifecycle, SQ lifecycle, shared persistence, credential isolation).  It proposed 28 ADRs before later refinements.  No fundamental blocker was found; risks need explicit conservative constraints and early experiments.  The subsequent project decisions remove SQ from MVP and further clarify UUID identity, lifecycle, zero-touch onboarding and preservation.

### 20.8 Narrowing MVP to DD; using repository IDs

User:

> Ok.  This is excellent.  As much as I enjoy the UI of SonarQube more, I think it may be worthwhile to put SQ into the backlog and, instead, focus on DD.
>
> You raised a good point about repo renaming.  My initial thinking was that our ability to map repos to project names would allow us to work around that situation.  I can use `gh repo view --json id` to get the id for a repo; perhaps it may be best to retain the repo IDs and map those to project names rather than repo names.

Assistant direction: DD sole MVP consumer, keep general contract for SQ later.  GitHub's `gh repo view --json id` is GraphQL global ID; suggested REST numeric repository ID via `gh api ... --jq '{id, node_id, full_name}'`, and equivalent Gitea native IDs.  Treat as opaque strings scoped to stable forge instance.  Native-ID keyed mappings survive rename; assigned default project name persists rather than recomputing from path.  Preserve DD native Product ID.  New repository reusing deleted name is a new project, not old findings.  Names alone do not establish association; explicit adoption of manually maintained DD objects is needed.  Initially suggested filesystem keyed by native identity, superseded by internal UUID.

### 20.9 Deterministic naming collisions

User:

> under 5 (default project names); given a new project with a name conflict, give it a new name like `example-1` ; if that's taken, `example-2` (etc.)

Assistant direction: Allocate once, check local historical reservations and remote occupied names, increment suffix from 1; deterministic order and serialized allocation.  Do not shift earlier assignments or silently suffix explicit operator mapping conflicts.  Require explicit adoption for an unrelated manually created Product, reserve historical names indefinitely by default.  Automatic collisions are routine, not failures.

### 20.10 UUIDs and lifecycle states

User:

> That looks good.  Yes, I would retain old project IDs.  In fact, I'm wondering if we should use our own IDs instead (e.g., a guid) for use internally.  Regardless, retain the old IDs, even if only to placehold against reuse.  Perhaps we include a field, `state` that accepts values like `active` or `archived` or `deleted`; a run through the projects would select on projects where `state == 'active'`.

Assistant direction: Internal UUIDv4 owns identity; forge and DD native IDs are external bindings, preserved historically; one proposed JSON record per project.  Lifecycle active/archived/deleted, deleted as tombstone.  Discovery availability separate; absent repository or failed credential not deletion.  Explicit migrations can preserve internal UUID while retaining old external IDs.  UUID-keyed reports/config/checkpoints, CLI navigation by name/UUID.  Archived/deleted excluded; no automatic remote deletion.  Single writer needed for registry-wide uniqueness.  Discovery informs registry; registry governs processing.

### 20.11 Remaining near-show-stoppers

User:

> This looks good.  Are there any other high-level or near-show-stoppers that we need to discuss?

Assistant direction: Registry now critical backup/recovery data; DD Test identity as important as Product identity; preserve per-analyzer findings and human triage; ownership matrix; current authorization/lifecycle overrides immutable run snapshot; cross-runner single-writer registry; partial account failure should continue valid work; scan reproducibility and explicitly limited coverage; secure engineering/release baseline.  Proposed MVP acceptance criteria and risk register.  No fundamental architectural redesign required.  The then-proposed DD Test hierarchy led directly to the user's refinements below.

### 20.12 Individual SARIF, failed run semantics, and automatic onboarding

User:

> re item 2, yes, generate, retain, and ingest the scanner-specific SARIF files, not the single, large SARIF file.  Tests should be named per the scanner, slugified (e.g., `megalinter-semgrep`).
>
> re item 6, I think that if a nightly run is partially successful, definitely ingest the results; however, mark the nightly run as having failed.  The operator would receive a notification that the run failed, but any findings that were discovered would be accessible through DD.
>
> I think that auto-discovered repos should have basic configuration files generated with default values.  A new repo on GitHub.com under wesley-dean ought to be picked up and its results should become accessible in my DD instance without my havaing to manually configure it.

Assistant direction: Persistent analyzer-specific Test IDs and independent import checkpoints.  Valid findings from completed analyzers may proceed when others fail.  Final Jenkins FAILURE rather than UNSTABLE for incomplete required execution, external notification.  Zero-touch onboarding within authorized scope is an MVP acceptance criterion; generate UUID-keyed editable config skeleton once, inherited defaults instead of freezing duplicated settings, preserve operator edits and inactive tombstones.  Early suggestion of partitioning aggregate SARIF if individual files absent was immediately rendered unnecessary by user evidence.

User:

> ML, when the SARIF reporter is enabled, automatically generates a single SARIF file for everything, but also individual SARIF files for each scanner that ran.

Assistant direction: No partitioning needed; preserve analyzer-specific data and record execution evidence independently of file existence; determine zero-finding output behavior.  At this point, assistant still recommended discarding aggregate and normalizing retained filenames; later explicitly superseded.

User supplied a real `tree megalinter-reports/` output from a run in `~/src/wesley-dean/examples` on `yaoguai` (see Section 11.2).  Assistant counted 14 analyzer logs and 11 individual SARIF files, noted JSCPD/Git diff/Trufflehog lack of SARIF in that example, and observed auxiliary SBOM outputs.  It proposed a deterministic fixture and deferred SBOM consumption.  These observations are preserved in Section 11; no claim that all 11 files have been tested with DD.

### 20.13 Entire report tree preservation and deferral of compression

User:

> Why not keep all logs from MegaLinter?  That is, store the entire `megalinter-reports` directory.

Assistant direction: Agreed, retain full directory exactly as produced including aggregate, logs, SBOMs, IDE config and future auxiliary output.  Manifest identifies eligible files without modifying them.  Retention and consumption are separate; no need for selective reconstruction.  Retain failed scan diagnostics.  Treat all preserved files as untrusted and sensitive; safe path handling and checksums required.

User:

> This also makes the artifact retention mechanism much simpler: just copy that one directory.  Don't move anything, much anything, ETL anything.. just copy it as-is.
>
> The NAS's storage capacity is expressed in terrabytes; a few gigs here or there for log data isn't consequential at this time.  We may wish to `tar -czf` directories after processing (a post-processing phase?), but that could be moved to post-MVP.

Assistant direction: Verbatim preservation, copy into staging, separate manifest, atomic publication of destination generation, no movement/renaming/ETL of original scanner output.  DD consumes individual SARIF directly.  Compression and post-processing deferred; if introduced later require verified archival, replay accessibility and coordination.  This final preservation decision supersedes selective artifact retention, normalization and aggregate exclusion from storage.  The aggregate is excluded from ingestion only.  The assistant summarized the principle as "Preserve broadly; consume selectively."

### 20.14 ADR corpus and development plan

User:

> Very good.  Do you have everything that you need to produce those ADRs?  Would you also be able to draft a development plan on a feature and user story level?

Assistant direction: Yes, enough architecture to draft without further prerequisites.  Proposed repository-ready archive with `doc/architecture.md`, `doc/decisions.md`, `doc/development-plan.md`, `doc/backlog.md`, `doc/risk-register.md`, `doc/glossary.md`, `doc/adr/README.md` and ADR files.  Revised 35 decisions and 10 features/65 stories, with approval before technical-task decomposition.  Use Accepted status for proposed merge-ready ADRs according to established convention.  Vertical slice strategy and risk-driven POCs.  Deployment versions, actual hosts/tokens, retention, runner labels, and schedule remain configurable/unknown.  No archive was generated then.  This handoff includes the detailed revised planning material in Sections 17-18.

### 20.15 Naming and downstream value

User:

> what do we call it?

Assistant suggested ScanMarshal, ScanHarbor, ScanKeeper, ScanRelay, Scanfolio, Scanwarden, ScanLedger, Vigil, Argus and Noctua.  ScanMarshal originally favored as descriptive; Noctua linked to nocturnal observation/Owl Mode.

User:

> how about `noctis` ?

Assistant favored the name, explained Latin *noctis*, reported an existing unrelated PyPI `noctis` distribution, and proposed distinct distribution/CLI/repository names (not all availability verified).

User:

> what's the Latin for security?

Assistant identified *securitas* and alternatives (custodia, vigilantia, praesidium, tutela, vigilia, custos); suggested combinations with *noctis*.

User:

> `noctis securitas` would be awkward grammatically, but I like the way it flows.

Assistant: Latin word order permits the genitive before the noun; formal name Noctis Securitas, short Noctis, proposed `noctis-securitas` distribution and `noctis` CLI, repo `wesley-dean/noctis`; tagline "Vigilance while you sleep."  This is working project nomenclature, not evidence that package/repository names have been reserved.

User:

> tangentially, what's "fewer incidents" in Latin?

Assistant: *Pauciores Casus* (fewer incidents/occurrences/misfortunes), retaining the emphasis on reducing incidents rather than promising elimination.

User:

> the data produced and ingested by noctis could be fed directly into the Fewer Incidents Playbook tool.

Assistant direction: Noctis supplies observations/provenance/raw evidence; DD provides normalized findings, triage and remediation status; FIP can contextualize and prioritize interventions, with subsequent scans providing feedback.  Aligns with KDA Knowledge/Discernment/Actualization.  Keep independent applications; potential future FIP consumer or integration using DD API and raw manifests.  This is backlog, not MVP scope, and actual incident reduction requires incident/operational evidence as well.

### 20.16 Context preservation request

User:

> how much headroom do we have left in this chat?

Assistant reported no reliable numerical context utilization meter, but access to substantive design history; recommended preserving it before further implementation work.

User:

> Very good.  Can you produce a single document that captures everything we've discussed just in case we run out of headroom?  Ideally, that single document could be read, studied, and then used to produce the ADRs, issues, etc. in the new repo.  Therefore, please be as detailed as possible, up to and potentially including as much of a transcription of what we've discussed as possible.

This document is the response to that request.  It intentionally includes consolidated requirements, rationale, examples, actual evidence, unresolved risks, ADR drafting material, feature/story definitions, and this chronological record.  It does not purport to be an exact export of every assistant message or UI visualization in the conversation.

## 21. Supersession and consistency checklist for the next author

Before drafting any ADR or issue, verify that the following final decisions are applied rather than older historical proposals:

| Earlier idea | Current direction |
| --- | --- |
| Run ML and upload to DD and SQ in MVP | DD only; SQ backlog with consumer capability extension preserved |
| Schedule multiple jobs at estimated offsets or chain child jobs | One scheduler/orchestrator, independently callable phases, durable dependencies |
| Four phases including SQ | Three MVP phases: discovery, scan, consume (DD); future post-processing deferred |
| Bash orchestration application | Python core; executable plugin protocol language-independent; existing Bash tool reuse |
| GitHub/Gitea hardcoded adapters | Runtime-discovered operator-installed plugins of common contracts |
| One token per forge or one account per installation | Multiple accounts, scopes and installations, scoped credential references |
| Automatically scan all organizations visible to token | Only explicitly authorized deployment scopes; automatic onboarding within those scopes |
| Repository path/slug as identity | Immutable internal UUID, forge-scoped native ID binding, names mutable |
| Name mapping keyed only by current path | Native-ID bootstrap and UUID-keyed config; persist assignment and external IDs |
| Recompute default name nightly | Assign once; numeric suffixes for automatic conflicts; preserve reservations |
| Remove deleted project records | Logical tombstones, historical IDs/names/bindings retained; no auto-reactivation |
| User manually registers each repo | Zero-touch registry and basic inherited config generation for new authorized source |
| NAS paths/NFS-specific logic | Operator-supplied filesystem contract; NFS deployment choice |
| Custom container or SCP/SFTP transport | Not required; operator-managed storage and upstream tool containers |
| Retain only selected SARIF, rename/partition reports | Copy entire `megalinter-reports` directory verbatim, preserve original filenames and bytes |
| Exclude aggregate report from storage | Retain aggregate but never use it for MVP DD ingestion |
| One aggregate Test or generic project-level imports | Stable slugified per-analyzer DD Tests and native IDs/checkpoints |
| Absence of findings implies remediation | Coverage evidence required; closure disabled initially; missing/failed unknown |
| Partial work marked Jenkins UNSTABLE | Continue safe valid work; overall FAILURE and notification |
| Resume using latest reports or current changed config | Specific run/generation, original config plus current lifecycle/auth, explicit replay |
| Successful HTTP transport means import succeeded | Validate HTTP and remote outcome, indeterminate reconciliation |
| Compress/optimize logs immediately | No storage optimization in MVP; full directory copy, configurable retention |
| Integrate FIP immediately | Strategic future consumer/data source, independent products |

## 22. Suggested instructions for a new conversation or repository implementation agent

The following handoff instructions can be copied into a new conversation with this document attached.  They are guidance for a future user-authorized task, not authorization to perform repository modifications now.

> Read the entire Noctis Securitas architecture handoff before proposing work.  Treat its latest confirmed direction as authoritative planning input and older excerpts as historical rationale.  Preserve all material constraints, explicitly identify proposed details and open empirical questions, and do not revive deferred or superseded design choices.  Draft the foundational ADR corpus and consolidated `doc/decisions.md`, using the established Accepted status convention for review-ready ADRs.  Include architecture, ADR index, risk/validation plan, glossary, backlog and a development plan at feature/milestone and user-story level.  The proposed inventory is 35 ADRs, 10 MVP features, and 65 stories; consolidate only if no decision is lost.  Follow the actual repository's governing standards/ADRs when available.  Do not implement code, create technical tasks, approve issues, or create PRs until separately authorized.  Preserve the DD-only MVP, UUID identity/lifecycle/tombstone and automatic naming/onboarding behavior, runtime-discovered plugins, verbatim preservation of full MegaLinter output, per-analyzer DD Tests, durable retries, and partial-run FAILURE semantics.  Make unresolved integration assumptions explicit and prioritize early proofs of concept against the installed tool versions.  Do not claim any compatibility or testing that has not occurred.

When the repository exists, identify the actual repository and review its authoritative governing documentation before proposing or making changes.  If no ADR corpus exists, the new foundational ADRs should be the first source of architecture governance, alongside the adopted applicable standards.  Follow the user's normal approval workflow: features/milestones and user stories first; decompose approved stories into technical tasks; one PR per approved technical task; preserve inspectability and report actual results and blockers.  Do not assume the user has created a repository merely because the proposed URL is documented here.

## 23. Source references and limitations

The primary source for this handoff is the visible architecture conversation, including the user-supplied MegaLinter output tree and earlier GitHub connector results described in Section 12.  The document is a consolidation, not a fresh external technical audit.  The following links are useful starting points for a future implementer to verify behavior; their current contents and exact API compatibility have not been rechecked while preparing this handoff:

- Existing uploader: <https://github.com/wesley-dean/upload-sarif-to-defectdojo>
- Existing uploader maintained source: <https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/main/src/upload_sarif_to_defectdojo.bash>
- Shared coding standards: <https://github.com/wesley-dean/coding_standards>
- MegaLinter documentation: <https://megalinter.io/>
- DefectDojo documentation: <https://docs.defectdojo.com/>
- GitHub REST API documentation: <https://docs.github.com/en/rest>
- Gitea documentation: <https://docs.gitea.com/>
- Jenkins Pipeline documentation: <https://www.jenkins.io/doc/book/pipeline/>
- SonarQube documentation (future integration only): <https://docs.sonarsource.com/sonarqube-server/>

Exact supported versions, DD parser/import semantics, ML analyzer output/completeness semantics, Jenkins credential/locking behavior, shared filesystem behavior, package name availability, and deployment values remain unverified in the actual target environment.  Examples in this document use fictional IDs/URLs/credentials, indicative CLI flags, and proposed schema names; they are not tested deployment artifacts.  This document intentionally does not include actual secret values, executable configuration, Jenkinsfiles, source code implementing Noctis, GitHub issue numbers, or the actual individual ADR files.

The central architectural principle, after all refinements, remains: **observation, preservation, and interpretation are independent responsibilities.**  A reliable Noctis deployment must preserve trustworthy evidence, make valid findings accessible even during partial failures, and report the limits of its observations truthfully.
