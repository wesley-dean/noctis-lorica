# Gitea read-only REST client

[ADR-078](adr/ADR-078-establish-read-only-gitea-rest-transport.md)
governs the reference transport and shared adapter-local HTTPS boundary.
It is not yet an installed executable or normalized discovery adapter.

## Integration configuration

```json
{
  "server_url": "https://forge.example.invalid:8443/git",
  "api_url": "https://forge.example.invalid:8443/git/api/v1",
  "account_identities": {
    "work": {"login": "team.user", "native_id": "42"}
  },
  "timeout_seconds": 30,
  "max_pages": 100
}
```

These settings are fictional. Explicitly authorize both HTTPS endpoint
bases, including nondefault port and path prefix. The integration schema
and bounds follow the shared transport; the Gitea login must match the
configured canonical remote login and positive decimal native user ID.
Use the trusted implementation schema collaborator to call
validate_gitea_settings. Independently authorize the account, credential
and exact read routes; the schema and identity check do not verify actual
remote token permissions.

## Transport usage

```python
from noctis_lorica.adapters.gitea_client import GiteaClient

client = GiteaClient(settings, authorized_account_id, scoped_environment)
client.authenticate()
for page in client.pages("user/repos"):
    consume_adapter_local_page(page)
```

This is an illustrative transport invocation, not a working discovery
workflow. Only the selected NOCTIS_CREDENTIAL is read, and it travels
in the Authorization token header. No credentials in URLs, ambient
fallback, impersonation, redirects, write methods or automatic retries.
Use verified TLS and enforce the whole-attempt deadline in the runner.

The transport requests page and limit, with a limit of 50. Validate
sequential same-origin links. A present X-Total-Count must remain
consistent and agree with the accumulated rows and next links. Without
a count, continue bounded sequential probing until an empty page without
a next link. Server caps can produce short pages; do not infer completion
from short pages or absent Link alone. Only normal exhaustion indicates
paging completion; do not treat an error as empty success.

Run the canonical offline suite with `python -I -B tests/run_tests.py`.
Synthetic HTTP fixtures cover scoped authentication, custom path prefixes,
counts, links, bounded paging and fixed failures. No live Gitea compatibility,
permission or completeness guarantee follows.

The [Gitea discovery adapter](gitea-forge.md) composes this transport
into normalized discovery and revision responses under ADR-079.

## References

- [Gitea API usage](https://docs.gitea.com/1.26/development/api-usage/)
- [Gitea API reference](https://docs.gitea.com/api/)
