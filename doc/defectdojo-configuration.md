# DefectDojo consumer configuration

[ADR-086](adr/ADR-086-establish-defectdojo-consumer-instance-configuration.md) governs the reference adapter's nonsecret
configuration schema. Use the existing deployment version-one consumer
instance record. The instance ID scopes destination-native bindings;
the credential ID is an external reference at the instance level, not
inside the integration configuration.

Example instance (fictional, disabled; not an operational configuration):

```json
{
  "id": "dojo-local",
  "plugin": "defectdojo",
  "kind": "consumer",
  "enabled": false,
  "required_capabilities": ["consume_sarif"],
  "credential_id": "dojo-local-reference",
  "configuration": {
    "server_url": "https://dojo.example.invalid/security",
    "api_path": "/api/v2/",
    "import_path": "import-scan/",
    "reimport_path": "reimport-scan/",
    "product_type": "Source Repositories",
    "engagement": "nightly-security",
    "timeout_seconds": 30,
    "minimum_severity": "Info",
    "verified": false,
    "close_old_findings": false
  }
}
```

The implementation ID is illustrative until an executable consumer is
installed. Each instance has its own configured identity and credential
reference, even when endpoints coincide. The deployment allowlist and
current independent authorization must permit the exact destination.

| Setting | Contract |
| --- | --- |
| server_url | Required HTTPS URL; DNS/IPv4-style host, optional port and literal deployment prefix, no trailing slash |
| api_path | Required literal prefix with leading and trailing slash |
| import_path, reimport_path | Required distinct API-relative literal paths; optional trailing slash |
| product_type, engagement | Required bounded names, not native IDs or implicit adoption requests |
| timeout_seconds | Required integer 1–300, HTTP I/O timeout distinct from the outer invocation deadline |
| minimum_severity | Optional Info (default), Low, Medium, High, Critical |
| verified | Optional false only |
| close_old_findings | Optional false only |

Compose the API prefix by concatenating the validated base URL and API
path, then append the selected relative operation path. A leading slash
in the API prefix does not discard the deployment prefix. No URL
normalization, redirects, credential-bearing URLs, percent escapes,
query strings, fragments, traversal or insecure TLS overrides are
permitted. This is a lexical restriction, not endpoint authorization,
DNS validation or a TLS implementation.

Call `validate_defectdojo_settings` from the independently trusted
plugin-settings collaborator for the selected reference implementation
and consumer kind. The core validator is unchanged and preserves the
operator's declared JSON. Call `parse_defectdojo_settings` at the adapter
boundary to materialize fresh scalar defaults. Explicit null and unknown
fields are rejected. The ordinary standalone inspection command has
no production collaborator and still fails closed on nonempty settings.

The initial policy prohibits automatic verification and closure.
Severity values describe configured intent, not verified remote filtering
behavior. Product type and engagement names guide later authorized
provisioning; they never authorize name-only adoption or replacement of
existing bindings. No API requests, remote objects, secrets or permission
checks are involved here. Installed API version, TLS transport, actual
parser and triage semantics remain separate verification work.

See the [scoped HTTP client](defectdojo-client.md) for the separate transport contract.

[ADR-107](adr/ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md) records the bounded operator-run POC C evidence for DefectDojo 3.5.400. These observations support later implementation; they do not qualify this reference client against the live API or modify its transport and authorization constraints.

## Qualified submission policy

[ADR-136](adr/ADR-136-establish-conservative-defectdojo-import-policy-mapping.md) establishes the pure
`map_import_policy` boundary. Only the tested Info severity is currently
qualified for submission, although ADR-086 still accepts other lexical
severity settings. Pass the trusted independently selected original
individual SARIF, exact stream and generation, independently observed
3.5.400 version, and explicit recurring Boolean. The mapper returns fresh
fixed policy fields: SARIF, Info, false verification, both closure flags
false, no implicit context creation and no ticket push; reimport adds
`do_not_reactivate=true`. Complete zero and positive observations use
identical policy. Missing or inconsistent selections fail closed.
No native context, build ID, execution mode, transport, authorization,
completion or analyst mutation is provided by this mapping. The trusted
submission layer must preserve the fixed fields and independently validate
the selected artifact, native identity, current authority and attempt.
