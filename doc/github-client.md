# GitHub read-only REST client

[ADR-076](adr/ADR-076-establish-read-only-github-rest-transport.md)
defines the GitHub-specific transport used by subsequent discovery work.

## Integration configuration

The closed configuration object requires these fields:

```json
{
  "server_url": "https://github.com",
  "api_url": "https://api.github.com",
  "account_identities": {
    "personal": {"login": "ExampleUser", "native_id": "12345"}
  },
  "timeout_seconds": 30,
  "max_pages": 100
}
```

The account identity above is fictional. Map the explicit configured
account ID to the exact canonical remote login and positive decimal user
ID string. Both URL bases require HTTPS, with no credentials, query,
fragment, trailing slash or encoded path components. Configure the
operator-approved bases independently. A base path such as /api/v3 is
permitted; actual GHES compatibility remains deferred. Bounds are 1–300
seconds per socket wait, 1–1000 pages and 8 MiB per response. These are
ceilings rather than resource recommendations.

Use the trusted implementation-specific schema collaborator to call
`validate_github_settings`. Validate the selected account against the
deployment's own account declaration and authorize the endpoint and
credential independently. Obtain only the already scoped child
environment; do not pass a credential value in JSON or arguments.

## Transport usage

Within the trusted GitHub plugin implementation:

```python
from noctis_lorica.adapters.github_client import GitHubClient

client = GitHubClient(settings, authorized_account_id, scoped_environment)
client.authenticate()
for page in client.pages("user/repos", query={"type": "owner"}):
    # Normalize and enforce the exact authorized source scope separately.
    consume_adapter_local_page(page)
```

This is a transport example, not a runnable discovery workflow.
The caller must authorize each route and apply current namespace/repository
policy; raw API results are not authorized normalized observations.
The client never writes to the forge. The current token is sent only in
the Authorization header. TLS hostname and CA verification are mandatory.
Redirects and environment proxies are not followed. GET /user must match
the expected login and REST user ID. Use one client per invocation;
the runtime must enforce the total deadline.

Only normal exhaustion of the paging iterator establishes completed
paging. A malformed or changed-origin/path/filter Link, exceeded bound,
HTTP failure or rate limit fails the sequence. Do not interpret failure as
empty successful coverage. No automatic retry occurs. Fixed failure
codes never reflect remote bodies, credentials, or exception messages.

The [GitHub discovery adapter](github-forge.md) composes this transport
into normalized discovery and revision responses.

[ADR-078](adr/ADR-078-establish-read-only-gitea-rest-transport.md) extracts
shared HTTPS safeguards into an adapter-local transport; the GitHub settings,
identity and pagination interface remains unchanged. Sudo query parameters
and duplicate total-count headers are rejected at the shared boundary.

## Verification

Run the canonical offline suite with `python -I -B tests/run_tests.py`.
Synthetic HTTP fixtures verify the transport boundary without network
access. Live GitHub.com behavior, actual token permissions, normalized
discovery and executable plugin deployment remain separate requirements.

## References

- [GitHub REST API pagination](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api)
- [GitHub REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
- [GitHub REST API troubleshooting](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api)
