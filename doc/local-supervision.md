# Bounded local supervision wire contract

[ADR-176](adr/ADR-176-define-bounded-local-supervision-wire-contract.md) defines the unprivileged client foundation
for [ADR-175](adr/ADR-175-select-bounded-local-independent-supervision.md).
It is not a supervisor implementation, deployment procedure or live
authorization. The existing file-only transport remains unchanged.

## Independently selected session

Select one exact root-owned canonical JSON file and its SHA-256
digest independently of candidate input. The closed version-one
document contains these members:

| Member | Meaning |
| --- | --- |
| schema_version | Integer 1. |
| session_id | Non-nil canonical session UUID. |
| scope | Existing complete scan PhaseScope. |
| authority_sha256 | Exact phase authority digest. |
| supervisor_id | Selected configured supervisor identifier. |
| execution_identity | Exact non-root numeric UID and GID. |
| socket_path | Canonical absolute local filesystem Unix socket. |
| record_directory | Canonical absolute independent record directory. |
| image_reference | Exact reference MegaLinter repository plus digest. |
| local_image_id | Exact nonzero local image SHA-256. |
| scanner_instance_id | Selected scanner instance identifier. |
| issued_at | Canonical UTC seconds. |
| expires_at | Canonical UTC seconds, at most 24 hours after issue. |

The Linux client requires the actual effective UID/GID to match
execution_identity, root-owned non-group/other-writable ancestry and
regular selection/observation files, single file links, and a
root-owned socket not accessible to other users via its mode bits.
The socket and record directory must be disjoint. Reread the
selection and check selected endpoint/directory identities on each
exchange. Actual ACL, mount alias and independent protection checks
remain operator/supervisor obligations. Root is trusted. This
foundation does not authorize installing a root-controlled server.

## Framing and correlation

Every request and response is one four-byte unsigned big-endian
length followed by exactly that many canonical ASCII JSON bytes.
Require lengths from 1 through 1048576. Close the writing side after
one frame and require EOF from the peer after its response. Reject
partial, oversized, additional or noncanonical data. Canonical JSON
uses the existing sorted-key compact encoding with no trailing
newline. Before sending, authenticate the root peer via Linux
SO_PEERCRED. The future supervisor must authenticate the executor
peer against the independently selected session.

The request object contains exactly schema_version (integer 1),
session_id, selection_sha256, request_id (fresh non-nil UUID),
operation and parameters. The response contains exactly
schema_version (integer 1), session_id, selection_sha256, request_id,
request_sha256 (hash of exact unframed request), outcome and result.
Outcome is success or denied; denied requires null result. No raw
error, arbitrary command output or credential is forwarded. A
request ID is correlation, not a grant or replay protection by
itself. The producer must enforce its session state machine.

Use a single finite monotonic exchange deadline across connect,
send, receive and EOF, bounded by session expiry. Observations
have a 30 second budget. No implicit retry or fallback. A lost
response does not authorize repeating a mutation; independent
reconciliation is required. The independently enforced whole-session
deadline and cleanup remain producer obligations.

## Typed operations

For observe, parameters are exactly the existing parent query from
[scan-runtime](scan-runtime.md) or child query from
[offline-scan-handoff](offline-scan-handoff.md). A success result is
exactly an object with record_sha256. The client reads the root-owned
record at the canonical query digest filename in record_directory,
checks the exact record digest, query, schema version, identifier,
affirmative status and current interval (at most five minutes and
not beyond session expiry). The existing claim-specific runtime
validators must also check the current administrative authority.
Corroboration rereads the retained exact record without contacting
the peer; historical-stage interval checking remains ADR-174's
responsibility. Neither an acknowledgement nor this client provides
independent evidence of actual conditions.

For the eight scanner operations, parameters contain exactly attempt
and container_id. The attempt contains exactly generation (existing
GenerationIdentity), attempt_id (UUID), workspace (absolute path)
and request_sha256 (exact raw scanner request digest). Only parent
image_identity may use null attempt; all child calls require the
complete binding. The selected image is fixed by the session.
Container identity is null for image_identity, image_volumes and
create; otherwise a full nonzero lowercase 64-hex-character ID.

| Operation | Success result |
| --- | --- |
| image_identity | Existing bounded Docker image identity projection. |
| image_volumes | Null or empty object; declared volumes denied. |
| create | Actual full daemon-returned container ID. |
| inspect_identity | Exact image_id and numeric user object. |
| inspect_mounts | Bounded exact Docker Mounts projection. |
| start | Same exact container ID. |
| wait | Integer container exit status 0 through 255. |
| remove | Same exact container ID. |

The client never sends arbitrary CLI arguments or API requests.
The supervisor must derive actual fixed commands from independent
selected policy and actual durable state, check mount source
stability, enforce the state machine and independently verify all
required controls. This wire contract alone does not constrain the
daemon, establish actual effective identity, protect storage, or
establish former-writer absence.

## Current implementation boundary

Task #480 implements the client and shared representation with
synthetic fixtures. Task #481 implements the independently controlled
mediator, #482 composes the selected profile into managed execution,
and #483 qualifies the actual environment. #459 remains the actual
native scanner qualification gate. The managed prepared profile
continues to require existing file-mode observations until a
separately reviewed explicit local composition is available.

## Restricted attempt core

[ADR-177](adr/ADR-177-bind-restricted-scanner-attempt-and-effect-state.md) defines one protected
root-owned exact request file, independently retained raw digest and
current phase/session selection for a single admitted attempt.
Obtain the actual complete request by controlled handoff; the
supervisor independently reconstructs and compares authorized
intent before pinning. The 64 KiB protected reader bounds the
initial supported request. Never select the file from wire data.
The fixed vector and mount role projection are shared with the
existing direct scanner; parsing does not establish protection.

The dispatcher verifies typed operations, exact binding, serial
state, request replay, actual metadata and mandatory independent
control callbacks. It issues no affirmative records. The control
port receives the exact immutable attempt, claim, actual container
ID, mount digest and finite absolute deadline. Normal command
claims use the operation name before invocation and after_ plus
that name afterward; create and start are checked again after
metadata reinspection. The three child stage claims use their
existing names. Cleanup has a separate exact-ID control and budget.

The future supervisor must establish actual durable intent and
current authority, selected input integrity/freshness, stable
sources, actual enforcement and current former-writer absence.
It must own independent stop even if the dispatcher is blocked,
handle parent claims and pre-attempt image inspection, and publish
exact current records only after independently establishing them.
The dispatcher lock, fake controls and successful Docker output
are not proof of those obligations. No privileged host operation
is authorized or performed by this task.
