# Exact source checkout

[ADR-085](adr/ADR-085-establish-exact-isolated-git-checkout.md) governs
the shared Git checkout boundary and reference adapter operation.

Compose checkout_workspace with the existing coordinated registry,
exact planned ProjectWork, admitted ConsolidatedSource and selected
CheckoutAccess, current effective configuration and independently current
source evidence, full-request authorization and the trusted plugin
registry/runner/provider. The authorization collaborator must verify the
actual full request and return an exact fresh credential grant. It runs
under registry coordination; no network calls or nested mutation.
The context manager yields a verified source directory only after
successful correlated plugin checkout and independent local verification.
Recheck scanner eligibility and isolation before use. Never pass the
forge credential, private attempt parent, control plane or durable
storage to the scanner.

Provision a dedicated canonical private local scratch root (mode 0700,
owned by the execution UID) separate from the trusted control directory.
Protect its ancestors and ensure exclusive ownership of each attempt.
The operator supplies a trusted Git installation and explicit tool PATH
(or the platform default system search path). Reference manifests now
require git. Install updated manifests and executables together.
The runner controls overall checkout time; Git commands also use bounded
timeouts. Disk, process and network resources require external containment.

The adapter checks native identity and approved HTTPS clone URL before
and after exact object retrieval. Direct object fetch may fail if the
server refuses the requested object; no branch fallback occurs.
Authentication is fetch-only and not in arguments or persistent Git
config. No ambient Git settings, hooks, submodule recursion or remote
mutation. The scanner-facing source tree has no Git control directory,
symlinks or special objects. Unpopulated submodules and LFS pointers
are not expanded; no full-content claim is made for them. Normal and
exceptional exits remove the owned temporary attempt. Live permissions,
Git compatibility and scanner isolation are not established by offline
fixtures.

Run the canonical suite using `python -I -B tests/run_tests.py`.
Git is required for the local exact-object fixtures.
