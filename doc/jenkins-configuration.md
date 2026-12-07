# Jenkins deployment and scheduling configuration, version 1

[ADR-102](adr/ADR-102-establish-jenkins-deployment-configuration-boundary.md) refines ADR-005.
This is an external orchestration configuration contract, not a working
Jenkinsfile or a supported operational CLI. The
[example](jenkins-v1.example.json) is deliberately disabled and the
[JSON schema](jenkins-v1.schema.json) describes its structural shape.
No actual Jenkins controller, runner or credential has been qualified.

## Configuration ownership

An operator selects a protected JSON document outside untrusted source
checkouts. Version one is separate from the closed Noctis deployment
schema; never insert Jenkins settings into the application document.
Do not load this example as a Noctis deployment configuration.

| Field | Type and meaning |
| --- | --- |
| schema_version | Integer 1; reject unsupported versions |
| enabled | Boolean; false disables Jenkins scheduling and dispatch |
| deployment_id | Explicit deployment identifier, matching the selected application configuration |
| deployment_config_path | Canonical absolute path to the protected Noctis deployment JSON |
| expected_storage_id | Independently provisioned canonical non-nil storage UUID |
| expected_registry_id | Independently provisioned canonical non-nil registry UUID |
| schedule.cron | Operator-selected Jenkins cron expression |
| schedule.timezone | Operator-selected IANA timezone identifier |
| jobs | Four distinct full Jenkins job names for parent, discovery, scan and consume |
| runner_labels | Explicit nonempty Jenkins label expressions for each child phase |
| credential_bindings | Explicit reference, Jenkins credential ID and environment-name records |

The schedule fields and expected identities may be null only in a disabled
configuration. Disabled is not a successful empty execution. The example
uses fictional names and paths; replace all placeholders before enabling.
No time, timezone, runner label or credential is a production default.
Changing the schedule requires changing operator configuration and
reconciling the parent trigger, not application source changes.

Structural validation alone is insufficient. Before activation, the future
trusted orchestration adapter must reject unknown fields, duplicate JSON
members, unsupported versions, invalid types, blank strings, placeholder
values, noncanonical paths or UUIDs, duplicate job names and ambiguous
credential bindings. Paths and deployment IDs must satisfy the existing
[deployment contract](deployment-configuration.md). Validate the cron
expression and timezone against the installed Jenkins scheduler, ensure the
expression actually represents the intended nightly cadence, and review
daylight-saving behavior. The cron field contains the expression only; the
adapter must explicitly apply the selected timezone and never silently use
a controller default. Validate job identities, label selection and credential
scope against independent operator authority. The local validator described below is implemented under ADR-167;
actual trigger reconciliation remains separate.

## Parent and child boundary

Only the parent has the nightly trigger. Children do not schedule themselves
or trigger one another. The parent coordinates discovery, scan and consume
in actual dependency order; there are no estimated time offsets. It does
not reserve an application runner while waiting for child execution. Each
child selects its own configured runner label and uses trusted installation
and phase-local preflight before consequential work. No arbitrary runner
fallback is permitted. Jobs and labels are protected operator settings,
not values supplied by repositories or unrestricted build parameters.

The parent supplies the same explicit string parameter RUN_ID to each
child. For a new nightly run the independent controller selects a canonical
UUIDv4 candidate bound to discovery authority; the discovery runtime
reserves the original header once under ADR-091/166. A candidate alone
is not durable uniqueness. Child jobs use that exact durable run identity
and original inputs. Independent recovery selects the original explicit
run UUID and validated inventory/generation evidence under the existing
recovery contracts; missing or invalid identities fail rather than
creating another run or selecting latest output. Do not use Jenkins build
numbers, workspace paths or timestamps as run identities. The parameter
does not authorize execution. Operational commands, header initialization
wiring and child job implementation remain subsequent tasks.

Continue independent safe work under ADR-100 and aggregate independently
established expected coverage under ADR-101. Missing or incomplete required
work produces FAILURE and operator notification; findings alone do not
cause operational failure. Unknown shared integrity stops admission.
Parent overlap prevention does not replace application coordination
across independent children, runners or standalone CLI invocations.

## Persistent storage and preflight

The authoritative root is storage.root in the validated Noctis deployment
document; do not duplicate it as a Jenkins override. For example, the
[disabled application example](deployment-v1.minimal.json) illustrates
a root of /var/lib/noctis/data. Every participating runner must see the
same independently identified durable state under that configured root,
with separately protected workspaces. Preserve the original run inputs
and reject mismatched deployment, storage or registry identity. Never
fall back to a local workspace, another mount or a newly initialized
registry. Phase-local preflight requires the independently expected UUIDs
and trusted tool directories; supply any separate operator authority
and schema selection required by [ADR-089](adr/ADR-089-establish-preflight-cli-and-independent-operator-authority.md).
Local preflight is not authorization or evidence of cross-runner
durability. POC D remains required before shared-storage use.

## Credential references

Each binding record has three nonempty strings: credential_id is the
Noctis reference ID, jenkins_credential_id is the external Jenkins
credential identifier, and environment_name is the explicit
NOCTIS_SECRET_ name defined by ADR-057. The example uses fictional
references corresponding to the [multi-instance example](deployment-v1.multi.json)
and fictional Jenkins IDs. Match exact references to independently
approved account or destination scopes. Reject duplicate references,
environment names and ambiguous credential reuse; never infer a name,
fall back to another credential or accept values in configuration.
A binding is routing metadata, not a grant. Keep this metadata protected.

The parent needs no forge or consumer credentials. Discovery and trusted
checkout may bind only the appropriate read-only forge credential for
the authorized attempt. Consumption binds only its authorized destination
credential. Scanner execution receives neither. Resolve current secrets
by exact reference, inject only for the necessary trusted scope, and
enforce ADR-047's minimal child environment. Do not pass secret values
as build parameters, CLI arguments, logs, URLs, or durable records.
Jenkins masking is not isolation. The protected preflight authority
document is separate and must agree with the binding metadata for any
authorized probe; connectivity is opt-in. Actual Jenkins credential
binding, isolation, rotation and permissions require POC E.

## Verification boundary

The example and schema describe nonsecret configuration metadata only.
Review the field types, disabled state, existing deployment contract and
explicit run and credential conventions before merge. The schema does not
validate Jenkins cron/timezone semantics, job existence, runner placement,
storage identity, authorization or actual credential handling. Those are
subsequent implementation and authorized empirical verification tasks.

## Scoped Jenkins binding helper

[ADR-103](adr/ADR-103-establish-scoped-jenkins-credential-binding.md) defines the reviewed
[Groovy helper](../jenkins/scoped-credentials.groovy). Load it only from
trusted orchestration tooling, not an analyzed repository or an
untrusted build workspace. This is a reusable script, not an installed
shared library or a phase job. It requires the Jenkins Pipeline and
Credentials Binding steps when invoked in Jenkins.

The trusted caller validates the complete configuration under ADR-102
and independently authorizes the full ADR-047 operation context before
calling. It supplies two exact routing projections, derived separately
from the actual attempt and independent authority. Each map contains
exactly phase, deployment_id, instance_id, kind, operation, request_id,
credential_id, forge_instance_id and account_id. Forge identities are
required for forge operations and null for consumers. Never obtain
the authorized projection by copying an untrusted request or use it
instead of an exact application grant. These are internal in-memory
records, not parameters accepted from arbitrary builds.

The helper validates the phase-operation pairing, exact matching scope,
enabled deployment and all credential metadata before calling the
single secret-text binding. It denies duplicate Jenkins IDs in addition
to duplicate references and environment names. The trusted body receives
a one-entry reference-to-environment-name map for explicit composition
with ADR-057; no secret value is passed as an argument. The binding
scope must cover only the trusted authorized attempt, not an entire
nightly run or scanner process. The caller must ensure no unrelated
secret binding or ambient runner credential is present.

For example, the following is a composition pattern, not a complete job:

~~~groovy
def scoped = load('jenkins/scoped-credentials.groovy')
scoped.call(validatedConfig, requestedScope, independentlyAuthorizedScope) { names ->
    trustedAttempt(names)
}
~~~

Here trustedAttempt stands for future trusted operation composition,
which must enforce the full grant and child environment contract. It is
not an existing CLI command. If a body needs a shell, use fixed trusted
script text (single-quoted Groovy strings), turn tracing off before
handling secrets, and never interpolate a secret into Groovy strings,
shell command arguments, or diagnostic output. Secret-text binding
does not itself prove process isolation; never allow untrusted code
or another tenant to run in its scope.

An offline [mock harness](../tests/jenkins/test_scoped_credentials.groovy)
can be run from a checkout with a provisioned Groovy runtime:

~~~sh
groovy tests/jenkins/test_scoped_credentials.groovy
~~~

It is separate from the canonical Python test suite and substitutes
in-memory Pipeline steps and synthetic secret values. It checks selection,
scope mismatch, absent/ambiguous metadata, failed binding, body failure,
and absence of unrelated mock environment entries. The mock is not an
actual Jenkins runtime and does not test real shell quoting, credential
masking, CPS execution or runner isolation. POC E remains mandatory.

## Protected input validation

[ADR-167](adr/ADR-167-validate-protected-jenkins-configuration-and-original-phase-inputs.md) defines the external
[Python helper](../jenkins/job_inputs.py). Import it only from trusted
reviewed orchestration tooling with the matching installed Noctis
package. Load configuration via load_configuration(location) with
an operator-selected canonical absolute protected path. The helper
rejects disabled configuration and checks strict JSON, shape, identities,
binding uniqueness, job names, explicit schedule and local timezone.
It uses the existing protected reader; stable trusted ancestry and
independent selection remain operator obligations.

The reserved placeholder check splits metadata on slash, backslash,
whitespace, comma, parentheses, ampersand, vertical bar, exclamation,
angle brackets and equals. It rejects the tokens example, placeholder,
changeme, replace-me, todo and tbd and the prefixes example-,
placeholder- and replace-me-, case-insensitively, and angle-bracket
markers. Replace the illustrative configuration before enabling it.
A locally available timezone and a lexical five-field numeric/H
expression (or @daily/@midnight) do not qualify Jenkins scheduling.
Provision local zoneinfo; actual nightly cadence and controller
timezone/label semantics still require installed verification.

For select_phase_job(location, phase, run_id, selection), phase is
fixed by trusted child composition. The explicit RUN_ID must match
an independently authenticated ADR-166 selection. The exact common
projection has phase, mode, deployment_id, storage_id, registry_id,
run_id, header_sha256, authority_path, authority_sha256,
evidence_directory and implementations (an ordered list of explicit
PLUGIN=SCHEMA strings). Discovery mode new requires a UUIDv4 and
null header; pending requires a header digest. Scan and consume use
mode original with the exact header digest. Scan adds
supervision_directory. Consume adds consumer_id, plan_path,
plan_sha256 and project_id (null or exact UUID). No other fields
are allowed. A non-null project must still satisfy the actual
independently selected complete single-project plan.

The result is a PhaseJob with protected job_name and runner_label
and an immutable arguments tuple for the existing CLI, including
JSON output selection. It does not select an executable, run a
command, read the authority bytes, establish current admission,
bind credentials, or validate actual storage. Never turn the vector
into an interpolated shell script; a future trusted executor must
select its reviewed installation and preserve argument boundaries.
No arbitrary overrides or handoff producer capability are accepted.
The original application authorization, ADR-165 external delivery
and ADR-166 independent handoff remain mandatory.

The canonical offline Python suite discovers the new synthetic
input tests. No live Jenkins job or real credential is required
or qualified by these tests.
