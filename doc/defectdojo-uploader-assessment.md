# DefectDojo uploader compatibility assessment

Task [#177](https://github.com/wesley-dean/noctis-lorica/issues/177)
evaluates the existing Bash uploader for the specific Noctis delivery
contract, not its general fitness as a standalone CI upload utility.
[ADR-114](adr/ADR-114-select-scoped-native-defectdojo-multipart-transport.md) records the integration choice.

## Inspected baseline and evidence

On 2026-12-04 (local project date), the upstream main branch and
[v0.1.9 release tag](https://github.com/wesley-dean/upload-sarif-to-defectdojo/releases/tag/v0.1.9)
both resolved to the verified signed commit
[`6675e87739029fee4a64ea6a47151f9db14ae3eb`](https://github.com/wesley-dean/upload-sarif-to-defectdojo/commit/6675e87739029fee4a64ea6a47151f9db14ae3eb).
The release was published 2026-11-27 UTC. GitHub reports the ordinary
standalone release asset digest:

```text
sha256:86216eaaf10765cced076a481d7668a73037428bfa20d580a54d8edc13663e3d
```

The asset metadata is recorded for identification, not as a runtime pin
or independent checksum verification. No release binary was downloaded,
executed or introduced as a dependency. The signed source revision and
release metadata were inspected through the repository API.

Review scope includes the upstream README, AGENTS, decision summaries,
ADR inventory and relevant ADRs, maintained source, Dockerfile and
CLI/configuration/upload/logging tests and fake curl helper.
Upstream ADR-002 establishes Bash 4.3+ on Linux and offline Bats tests;
ADR-003 deliberately retains trusted executable configuration;
ADR-008 establishes three standalone release representations and
checksum companions. The maintained source is
`src/upload_sarif_to_defectdojo.bash`, not the generated compatibility
artifact. The upstream release commit's recorded check runs include
successful Validate release artifacts and Publish validated release.
These are observed upstream results, not tests rerun for this assessment.

Noctis's comparison baseline is ADR-027, ADR-028, ADR-036, ADR-087,
ADR-093, ADR-094, ADR-107 and ADR-113, plus the
[POC C journals](../tests/fixtures/empirical/defectdojo/README.md).
POC C used a separate operator-run local standard-library client and
DefectDojo 3.5.400. It did not qualify the Bash uploader or the Noctis
reference transport against a live server.

## Contract comparison

| Requirement | v0.1.9 source evidence | Disposition |
| --- | --- | --- |
| Native context and stream | [Lines 729–742](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L729-L742): product_name and engagement_name; no native engagement, test_title or test fields | Incompatible |
| Recurring reimport | [Lines 762–773](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L762-L773): configurable method/path, same fixed name-based multipart fields | Incompatible; changing path alone cannot select native Test |
| Explicit conservative policy | [Lines 729–739](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L729-L739): closure and Jira default false, Info, active and verified default true; configurable | Partial; verified must be false; no explicit auto_create_context or do_not_reactivate |
| Attempt correlation and completion | [Lines 729–773](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L729-L773): no build_id or deduplication_execution_mode; curl stdout, no status extraction or semantic verification | Incompatible |
| Immutable evidence | [Lines 659–679](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L659-L679): existence and regular-file tests, including followed symlinks; [line 742](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L742): path-based curl file form | Requires independent validation; no checksum binding or protected read |
| Source metadata | [Lines 737–760](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L737-L760): file mtime and optional Git discovery, caller overrides | Partial; original generation metadata must be supplied independently; no ambient source discovery |
| Configuration | [Lines 592–620](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L592-L620), [680–712](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L680-L712): sourced executable config, explicit selection takes precedence over discovery | Can constrain to a trusted explicit file; ambient discovery is not acceptable |
| Credential exposure | [Lines 541–562](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L541-L562): redacted dry run; [762–773](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L762-L773): token passed as curl argv header | Incompatible with ADR-028 |
| Scoped HTTP | [Lines 762–773](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L762-L773): curl invocation has no explicit status check, response size limit, timeout, default curl config suppression or proxy disabling | Incompatible with ADR-087 |
| No-op status | [Lines 659–672](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L659-L672), [866–869](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/src/upload_sarif_to_defectdojo.bash#L866-L869): unmatched pattern succeeds; empty positional list performs no upload | Incompatible as a delivery completion signal |

The Bash argument arrays and dry-run redaction are useful safeguards
within the upstream contract. They do not prevent curl's own form
interpretation (for example, file form syntax), child process argv
exposure or ambient curl configuration. No exploitation or live
credential disclosure was attempted. The source supplies no explicit
redirect option, but does not establish the Noctis no-redirect,
no-proxy and exact-origin contract independently of ambient curl
configuration. A successful curl transport exit can occur for HTTP
rejection because no fail/status handling is requested. Even adding
a fail option would not establish remote no effect or completion.
These are source-derived conclusions, not recorded runtime experiments.

The existing [upload tests](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/tests/upload.bats)
assert redacted dry run, separate form arguments, default endpoint,
verified=true and Git metadata. The
[fake curl helper](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/tests/test_helper.bash)
captures arguments rather than returning realistic HTTP statuses,
response framing or asynchronous completion evidence.
[CLI tests](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/tests/cli.bats)
explicitly expect unmatched-glob success. The
[configuration tests](https://github.com/wesley-dean/upload-sarif-to-defectdojo/blob/6675e87739029fee4a64ea6a47151f9db14ae3eb/tests/configuration.bats)
verify explicit configuration, precedence and repository discovery.
These assertions establish what the tests exercise, not that a
passing upstream release proves the Noctis contract.

## Safe invocation and integration choice

A constrained wrapper could pin independently verified release bytes,
supply exactly one protected validated file (no glob), a minimal
environment and a reviewed explicit trusted configuration file,
avoid repository/current-directory/HOME discovery, set all supported
policy and source metadata explicitly, and apply a whole-process
deadline. These measures are necessary for a future wrapper but
insufficient for this release. No safe operational invocation of
v0.1.9 satisfying all Noctis requirements was established; do not
execute it as a Noctis delivery fallback. An environment-only token
does not solve the downstream curl argv issue. A curl interception
shim that replaces fields, credentials and response handling would
implement another transport while retaining an unnecessary shell
execution surface.

Select a narrowly scoped multipart extension to Noctis's existing
standard-library DefectDojo client, rather than replace the standalone
uploader or introduce an unqualified external dependency. Keep
existing JSON/GET and scoped HTTPS semantics. Subsequent approved
delivery tasks implement and test this extension, explicit native
identity, immutable individual SARIF, policy and semantic completion
verification. This review does not implement any upload.

A future upstream reuse proposal would need independently approved
work preserving its existing CLI and generated artifacts, and a
pinned released contract for explicit native IDs and conservative
policy, exact protected artifact bytes, safe credential transfer,
scoped bounded transport and structured outcome evidence. Reuse
requires independent conformance and controlled installed-version
validation. No upstream issue, code, release or settings were changed.

## Verification limits

The source, test assertions, release metadata and signed commit
identity were inspected; the upstream release artifact bytes and
checksums were not independently fetched or verified. No Bats suite,
Noctis test suite, live API request or uploader subprocess was run
for this documentation assessment. The rejected compatibility
requirements follow directly from the inspected request construction
and POC C contract; a release pin would not add the absent fields.
Production permissions, parser behavior, TLS and multipart
implementation remain separately qualified work.
