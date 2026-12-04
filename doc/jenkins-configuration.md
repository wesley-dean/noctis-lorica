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
scope against independent operator authority. No runtime validator or
trigger reconciliation is implemented by this task.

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
child. For a new nightly run allocate a canonical UUIDv4 candidate and
reserve the original run header once using ADR-091; a candidate alone is
not durable uniqueness. Child jobs use that exact durable run identity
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
