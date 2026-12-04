# Runtime scanner image and central YAML identity

[ADR-096](adr/ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md) defines the pre-execution identity boundary.
Supply the independently selected effective scanner and a trusted
read-only inspector. The local Docker inspector requires an explicitly
selected canonical executable and Unix daemon socket, plus an empty
protected configuration directory. It does not pull or execute images.

~~~python
from noctis_lorica.adapters.megalinter_identity import (
    DockerImageInspector, resolve_scanner_identity, verify_scanner_identity,
)

inspect = DockerImageInspector(trusted_docker_cli, trusted_socket, protected_empty_config)
identity = resolve_scanner_identity(
    effective, instance_id=selected_instance, plugin_id=trusted_plugin_id,
    inspect=inspect,
)
verify_scanner_identity(identity, effective, inspect=inspect)
~~~

The original tag, repository digest and local image ID are distinct.
Tag resolution requires the exact configured tag and one unambiguous
digest for the configured repository spelling. Digest resolution
requires its exact association. Independently inspect the pinned
repository reference and require the same local image ID. No implicit
pull, alias selection or latest fallback occurs. The local image ID is
the later execution selector with pulling disabled, on the same daemon.
The repository digest (hexadecimal only) is the ADR-090 manifest image
digest. An OCI version label is optional declared metadata, not the
actual running MegaLinter version.

The central YAML checksum covers exact bytes, including line endings,
up to 16 MiB. Use the selected configuration path as identity. Reject
unsafe paths, changed file metadata or changed checksum. Revalidate
the pinned reference and original policy without resolving the tag
again. The trusted runtime must ensure the exact verified bytes are
mounted read-only and the verified local image is selected. No
time-of-check/time-of-use guarantee or publisher verification is
established by inspection. Synthetic tests do not prove actual Docker
or scanner compatibility, version, isolation or execution behavior.

[ADR-097](adr/ADR-097-establish-raw-megalinter-executable-boundary.md) uses this identity in the
[raw scanner executable](megalinter-scanner.md). Runtime qualification
and semantic coverage remain separate.
