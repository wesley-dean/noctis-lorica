"""Derive DefectDojo analyzer stream identities and title candidates.

ADR-112 keeps the native identity independent of the human-readable
title and the mutable generation provenance. These pure operations
neither select eligible artifacts nor establish provider compatibility,
remote occupancy, durable binding, or authorization.
"""

import re
from dataclasses import dataclass

from noctis_lorica.coordination import LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import RegistryValidationError, _identifier, _text, _uuid

MAX_TEST_TITLE_LENGTH = 128
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


class StreamIdentityError(ApplicationError):
    """Indicate invalid stream identity or conflicting title declarations."""


@dataclass(frozen=True, slots=True, repr=False)
class StreamKey:
    """Identify one analyzer stream within an independently selected deployment.

    The configured scanner instance identifies the stable configuration
    scope. Its per-generation configuration digest, tool version, source
    commit and generation UUID are provenance rather than identity.
    Distinct native analyzer IDs remain distinct even if their labels
    coincide. Reusing an instance for an incompatible semantic scope
    requires an independently reviewed decision, not automatic rebinding.
    """

    consumer_instance_id: str
    project_id: str
    scanner_instance_id: str
    analyzer_id: str

    def __post_init__(self) -> None:
        """Validate the existing registry and coordination identity grammar.

        :raises StreamIdentityError: Invalid identity component.
        """
        try:
            if any(type(value) is not str for value in (
                    self.consumer_instance_id, self.project_id,
                    self.scanner_instance_id, self.analyzer_id)):
                raise StreamIdentityError("invalid stream identity")
            _identifier(self.consumer_instance_id)
            _uuid(self.project_id)
            _identifier(self.scanner_instance_id)
            _text(self.analyzer_id)
        except RegistryValidationError:
            raise StreamIdentityError("invalid stream identity") from None

    @property
    def slot(self) -> tuple[str, str, str, str]:
        """Return the existing ConsumerBinding slot within this project.

        :returns: Consumer instance, stream kind, scanner instance, native analyzer.
        """
        return self.consumer_instance_id, "stream", self.scanner_instance_id, self.analyzer_id

    @property
    def lock_key(self) -> LockKey:
        """Return the existing exact destination-stream coordination key.

        :returns: Validated key, not acquired coordination.
        """
        return LockKey("destination-stream", (self.consumer_instance_id, self.project_id,
                                             self.scanner_instance_id, self.analyzer_id))


def megalinter_test_title(stream: StreamKey) -> str:
    """Derive a bounded display candidate for a trusted MegaLinter stream.

    The caller independently establishes the scanner implementation.
    Remove one leading uppercase ASCII category followed by underscore,
    when present. Convert ASCII uppercase to lowercase and collapse runs
    of non-ASCII-alphanumeric characters to a single hyphen. Reject an
    empty or overlong candidate rather than invent, truncate or suffix
    a label. The original opaque native identity is never normalized.

    :param stream: Exact stream key associated with MegaLinter.
    :returns: Human-readable candidate, not a native Test identity.
    :raises StreamIdentityError: Invalid stream or unsupported title.
    """
    if type(stream) is not StreamKey:
        raise StreamIdentityError("invalid stream key")
    native = re.sub(r"^[A-Z][A-Z0-9]*_", "", stream.analyzer_id, count=1)
    slug = re.sub(r"[^a-z0-9]+", "-", native.translate(_ASCII_LOWER)).strip("-")
    title = "megalinter-" + slug
    if not slug or len(title) > MAX_TEST_TITLE_LENGTH:
        raise StreamIdentityError("unsupported analyzer title")
    return title


def validate_megalinter_titles(streams: tuple[StreamKey, ...]) -> tuple[tuple[StreamKey, str], ...]:
    """Derive unique candidates within each consumer/project context.

    The trusted caller supplies the complete relevant stream inventory,
    including other scanner instances and retained/historical stream
    identities, not only current successful analyzer results. Identical
    keys can repeat across generations and are returned once in first
    occurrence order. Distinct keys with the same derived title in the
    same context fail closed. Different projects or consumers have
    independent candidate namespaces under the recurring context model.

    This is only a local candidate collision check. Actual remote title
    occupancy, legacy or renamed labels, provider collation, all other
    scanner implementations and concurrent creation require independently
    validated evidence and applicable project coordination.

    :param streams: Immutable complete relevant MegaLinter stream inventory.
    :returns: Unique stream/title pairs in first occurrence order.
    :raises StreamIdentityError: Invalid input or collision.
    """
    if type(streams) is not tuple:
        raise StreamIdentityError("invalid stream inventory")
    selected = {}
    owners = {}
    for stream in streams:
        title = megalinter_test_title(stream)
        namespace = (stream.consumer_instance_id, stream.project_id, title)
        if namespace in owners and owners[namespace] != stream:
            raise StreamIdentityError("distinct analyzer streams share a title")
        owners[namespace] = stream
        selected[stream] = title
    return tuple(selected.items())
