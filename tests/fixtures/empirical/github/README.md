# GitHub.com live adapter qualification (Task #225)

The operator ran three bounded, read-only probes on Yaoguai on
2026-12-07 against the installed reference GitHub executable from
revision `fea9e29de6cd81aa6b7e38fa4665b90c1b1e6a11`.
The [selected observations](observations.json) transcribe the supplied
terminal outputs and installation provenance. They are not complete
wire responses or independently collected raw journals.

## Actual observations

- Python 3.14.4; installed Noctis 0.0.0.dev0. The operator reported the
  wheel digest retained in the fixture.
- The operator authorized owner-namespace enumeration and revision
  reads, with consequential processing and retained repository evidence
  limited to the three designated public test repositories. A local
  read-only PAT was supplied by hidden prompt; its value was not retained.
  Exact effective token grants and all accessible private resources
  were not independently established.
- At 11:50 ET, the reference executable reported successful authentication
  and complete discovery of 171 observations across two pages (100 and
  71 rows). All three designated native IDs agreed with the independently
  obtained repository metadata.
- The separate exact revision and checkout probe reported PASS for
  each designated commit. The harness checked the original requested
  revision again with the installed GitWorkspace verifier. Temporary
  workspaces were removed; no checkout content was retained.
- At 11:56 ET, repeated discovery reported the same page counts.
  The installed repository-policy evaluator allowed exactly the three
  designated repositories and returned not_included for 168 others.
  All three native IDs and revision OIDs agreed with the first discovery.
  Unrelated repository identities and raw responses were not published.

## Scope and limits

This qualifies the observed GitHub.com adapter operations for the
selected account, source set and installed build. It does not qualify
the independently authorized managed phase, external supervision,
egress enforcement, scanner isolation, full account visibility, or
persistent registry/onboarding behavior. The repository named empty
has a resolved commit; it is not a commitless-repository test.

Live duplicate visibility across accounts, cross-namespace denial,
authentication failures, rate exhaustion, interrupted pagination,
and changed-source failures were not exercised. The existing offline
tests in test_github_client, test_github_forge, test_repository_policy,
test_discovery_consolidation and test_forge_checkout cover synthetic
failure and policy cases. Do not deliberately exhaust the provider
rate limit or broaden live credential scope to manufacture evidence.
No GHES qualification or universal GitHub compatibility is claimed.

The additional offline regression checks the recorded page counts,
native identities, exact checkout and repeat correlation, and evaluates
the three recorded source observations using the actual policy with a
deliberately synthetic excluded control. It makes no remote requests.
The fixture is a selected transcription, not a complete valid forge
response; do not replay the 171-row count as a three-row response.
