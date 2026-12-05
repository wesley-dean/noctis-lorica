"""Observe destination occupancy and existing native bindings under ADR-108.

The trusted caller supplies a currently authorized scoped GET client,
the corresponding consumer instance ID and independently verified API
version. Name evidence never creates a binding. This module cannot
allocate names, adopt objects, authorize mutations or persist state.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from noctis_lorica.adapters.defectdojo_client import DefectDojoClient, DefectDojoClientError
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ConsumerBinding, RegistryValidationError, _identifier

_VERSION = "3.5.400"
_MAX_NATIVE_ID = 2**63 - 1


class DefectDojoLookupError(ApplicationError):
    """Indicate invalid local lookup inputs without reflecting their contents."""


@dataclass(frozen=True, slots=True, repr=False)
class LookupResult:
    """Represent a bounded read observation, not authorization or allocation.

    Missing means an exhausted exact-name query returned no records.
    Occupied never supplies a binding. Bound echoes only an independently
    supplied existing binding after detail verification. Ambiguous requires
    reconciliation; a reason is fixed local metadata, not a remote message.
    """

    status: Literal["missing", "occupied", "bound", "ambiguous"]
    binding: ConsumerBinding | None = None
    reason: str | None = None


def _name(value: object) -> str:
    """Validate an exact bounded name without normalizing its spelling.

    :param value: Candidate or observed name.
    :returns: Unchanged valid name.
    :raises DefectDojoLookupError: Invalid name.
    """
    if (type(value) is not str or not 1 <= len(value) <= 1024
            or value != value.strip()
            or any(unicodedata.category(char).startswith("C") for char in value)):
        raise DefectDojoLookupError("invalid destination name")
    return value


def _native(value: object) -> int:
    """Require a positive bounded JSON integer, excluding Boolean values.

    :param value: Observed native ID or independently selected parent ID.
    :returns: Valid native integer.
    :raises DefectDojoLookupError: Unsupported native identity.
    """
    if type(value) is not int or not 1 <= value <= _MAX_NATIVE_ID:
        raise DefectDojoLookupError("invalid native identity")
    return value


def _binding_id(binding: ConsumerBinding, instance: str, kind: str) -> int:
    """Validate an existing registry binding before constructing a detail path.

    Require the exact independently selected consumer and object kind.
    The generic registry stores opaque strings; this version-specific
    adapter accepts only canonical positive decimal native IDs.

    :param binding: Independently supplied active binding.
    :param instance: Current authorized consumer instance.
    :param kind: Expected project or context binding kind.
    :returns: Native ID suitable for a fixed resource detail path.
    :raises DefectDojoLookupError: Invalid or mismatched binding.
    """
    if (type(binding) is not ConsumerBinding
            or binding.consumer_instance_id != instance or binding.kind != kind
            or type(binding.native_id) is not str
            or re.fullmatch(r"[1-9][0-9]{0,18}", binding.native_id) is None):
        raise DefectDojoLookupError("invalid destination binding")
    return _native(int(binding.native_id))


class DefectDojoLookup:
    """Read exact occupancy and verify existing Product and Engagement IDs.

    Trusted composition must independently associate the current client,
    credential, instance, installed version and authority for every fixed
    endpoint and query. Construct the transport with the exact GET scope;
    the version argument is an independent observation, not self-reported
    compatibility discovery. The caller owns a whole-attempt deadline and
    reservation checks. Neither this class nor an empty result proves
    provider-wide visibility, snapshot isolation, name collation or ownership.
    """

    def __init__(self, client: DefectDojoClient, *, consumer_instance_id: str,
                 observed_version: str) -> None:
        """Retain the trusted scoped read client and verified instance context.

        :param client: Authorized reference transport for the selected instance.
        :param consumer_instance_id: Independently selected configured instance.
        :param observed_version: Independently established installed API version.
        :raises DefectDojoLookupError: Invalid instance or unsupported version.
        """
        try:
            _identifier(consumer_instance_id)
        except RegistryValidationError:
            raise DefectDojoLookupError("invalid consumer instance") from None
        if type(observed_version) is not str or observed_version != _VERSION:
            raise DefectDojoLookupError("unsupported DefectDojo version")
        self._client = client
        self._instance = consumer_instance_id

    def product_occupancy(self, name: str) -> LookupResult:
        """Exhaust the observed name_exact Product filter without adopting.

        Validate each row's exact name, native ID and Product Type ID.
        Any unexpected name (including case variants), duplicate row or
        multiple candidates is ambiguous. A single matching row is
        occupied regardless of its Product Type; no binding is returned.
        Exhaust all pages even after observing a match, because subsequent
        pagination or response failures must not become successful evidence.

        :param name: Independently authorized exact candidate name.
        :returns: Missing, occupied or ambiguous read observation.
        :raises DefectDojoLookupError: Invalid local candidate name.
        """
        name = _name(name)
        matches = 0
        try:
            for page in self._client.pages("products/", query={"name_exact": name}):
                for row in page:
                    _native(row.get("id"))
                    _native(row.get("prod_type"))
                    if _name(row.get("name")) != name:
                        return LookupResult("ambiguous", reason="unexpected_name")
                    matches += 1
        except DefectDojoClientError:
            return LookupResult("ambiguous", reason="read_failed")
        except DefectDojoLookupError:
            return LookupResult("ambiguous", reason="invalid_response")
        if matches == 0:
            return LookupResult("missing")
        if matches == 1:
            return LookupResult("occupied")
        return LookupResult("ambiguous", reason="multiple_matches")

    def _verify(self, path: str, binding: ConsumerBinding, identity: int,
                parent_key: str, parent_id: int) -> LookupResult:
        """Verify the native detail identity and independently expected parent.

        The current name may change. A missing or unreadable bound object
        remains ambiguous; it is never permission to recreate or rebind.

        :param path: Exact resource detail endpoint derived from validated ID.
        :param binding: Current existing binding to echo only on verification.
        :param identity: Expected native object ID.
        :param parent_key: Fixed provider parent field.
        :param parent_id: Independently expected native parent ID.
        :returns: Bound or ambiguous observation without raw response data.
        """
        try:
            row = self._client.get(path)
            _name(row.get("name"))
            if (_native(row.get("id")) != identity
                    or _native(row.get(parent_key)) != parent_id):
                return LookupResult("ambiguous", reason="identity_mismatch")
        except DefectDojoClientError:
            return LookupResult("ambiguous", reason="read_failed")
        except DefectDojoLookupError:
            return LookupResult("ambiguous", reason="invalid_response")
        return LookupResult("bound", binding=binding)

    def bound_product(self, binding: ConsumerBinding, *, product_type_id: int) -> LookupResult:
        """Retrieve an existing Product by its exact native binding, not name.

        :param binding: Current project binding for the selected instance.
        :param product_type_id: Independently validated expected Product Type ID.
        :returns: Bound or ambiguous observation; renames do not change identity.
        :raises DefectDojoLookupError: Invalid local identity or scope.
        """
        identity = _binding_id(binding, self._instance, "project")
        return self._verify(f"products/{identity}/", binding, identity,
                            "prod_type", _native(product_type_id))

    def bound_engagement(self, binding: ConsumerBinding, *,
                         product: ConsumerBinding) -> LookupResult:
        """Retrieve an existing Engagement and verify its native Product parent.

        The caller must have independently established the current Product
        binding, including its remote verification and ownership. This
        method verifies the Engagement relationship, not Product continuity.

        :param binding: Current context binding for the selected instance.
        :param product: Independently verified Product binding for the same project.
        :returns: Bound or ambiguous observation.
        :raises DefectDojoLookupError: Invalid local identity or scope.
        """
        identity = _binding_id(binding, self._instance, "context")
        parent = _binding_id(product, self._instance, "project")
        return self._verify(f"engagements/{identity}/", binding, identity,
                            "product", parent)
