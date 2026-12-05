"""Test DefectDojo lookup with the actual client and synthetic HTTPS responses."""

import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_client import DefectDojoClient
from noctis_lorica.adapters.defectdojo_lookup import DefectDojoLookup, DefectDojoLookupError
from noctis_lorica.project_registry import ConsumerBinding
from test_defectdojo_client import response, settings

_INSTANCE = "dojo-local"
_PRODUCT = ConsumerBinding(_INSTANCE, "project", "42", None, None)
_CONTEXT = ConsumerBinding(_INSTANCE, "context", "7", None, None)
_PREFIX = "/security/custom/api/"
_ORIGIN = "https://dojo.example.invalid:8443"


def _page(rows, *, count=None, next_link=None):
    """Make a synthetic DRF page; observed POC lists had one page only."""
    return {"count": len(rows) if count is None else count, "next": next_link,
            "previous": None, "results": rows}


class DefectDojoLookupTests(unittest.TestCase):
    """Exercise validated destination observations without any network access."""

    def setUp(self):
        """Install a fake HTTPS connection and exact GET-only transport scope."""
        self.connection = Mock()
        patcher = patch("noctis_lorica.adapters.defectdojo_client.http.client.HTTPSConnection",
                        return_value=self.connection)
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        client = DefectDojoClient(
            settings(), {"NOCTIS_CREDENTIAL": "dojo-synthetic-token"},
            allowed_endpoints=(("GET", "products/"), ("GET", "products/42/"),
                               ("GET", "engagements/7/")), max_pages=2)
        self.lookup = DefectDojoLookup(client, consumer_instance_id=_INSTANCE,
                                       observed_version="3.5.400")

    def tearDown(self):
        """Check all attempted provider methods were GET."""
        self.assertTrue(all(call.args[0] == "GET"
                            for call in self.connection.request.call_args_list))

    def test_empty_and_unrelated_occupancy(self):
        """A matching unbound name is occupied, not an adoption candidate."""
        self.connection.getresponse.side_effect = [
            response(_page([])),
            response(_page([{"id": 42, "name": "example", "prod_type": 9}]))]
        empty = self.lookup.product_occupancy("example")
        occupied = self.lookup.product_occupancy("example")
        self.assertEqual((empty.status, occupied.status), ("missing", "occupied"))
        self.assertIsNone(empty.binding)
        self.assertIsNone(occupied.binding)
        self.assertEqual(self.connection.request.call_args.args,
                         ("GET", _PREFIX + "products/?name_exact=example&limit=100&offset=0"))

    def test_ambiguous_rows(self):
        """Reject duplicate IDs, competing matches, malformed or unexpected names."""
        row = {"id": 42, "name": "example", "prod_type": 9}
        for rows in ([row, row], [row, dict(row, id=43)], [dict(row, name="Example")],
                     [dict(row, name="unrelated")], [dict(row, id=True)],
                     [dict(row, id="42")], [dict(row, prod_type=None)],
                     [{"name": "example", "prod_type": 9}]):
            with self.subTest(rows=rows):
                self.connection.getresponse.return_value = response(_page(rows))
                result = self.lookup.product_occupancy("example")
                self.assertEqual(result.status, "ambiguous")
                self.assertIsNone(result.binding)

    def test_bound_details_allow_rename(self):
        """Read native IDs, validate parent relationships and tolerate rename."""
        self.connection.getresponse.side_effect = [
            response({"id": 42, "name": "renamed-product", "prod_type": 2}),
            response({"id": 7, "name": "renamed-engagement", "product": 42})]
        product = self.lookup.bound_product(_PRODUCT, product_type_id=2)
        context = self.lookup.bound_engagement(_CONTEXT, product=_PRODUCT)
        self.assertEqual((product.status, context.status), ("bound", "bound"))
        self.assertEqual((product.binding, context.binding), (_PRODUCT, _CONTEXT))
        self.assertEqual([call.args for call in self.connection.request.call_args_list],
                         [("GET", _PREFIX + "products/42/"),
                          ("GET", _PREFIX + "engagements/7/")])

    def test_missing_bound_and_inconsistent_parent(self):
        """Never reinterpret a missing or inconsistent existing binding as free."""
        for reply in (response({}, status=404),
                      response({"id": 42, "name": "example", "prod_type": 3}),
                      response({"id": 43, "name": "example", "prod_type": 2}),
                      response({"id": 42, "name": "example"}),
                      response({"id": True, "name": "example", "prod_type": 2})):
            self.connection.getresponse.return_value = reply
            result = self.lookup.bound_product(_PRODUCT, product_type_id=2)
            self.assertEqual(result.status, "ambiguous")
            self.assertIsNone(result.binding)
        self.connection.getresponse.return_value = response(
            {"id": 7, "name": "example", "product": 43})
        self.assertEqual(self.lookup.bound_engagement(_CONTEXT, product=_PRODUCT).status,
                         "ambiguous")

    def test_pagination_exhaustion(self):
        """Never return an occupied observation before traversing every page."""
        rows = [{"id": number, "name": "example", "prod_type": 2}
                for number in range(1, 101)]
        link = _ORIGIN + _PREFIX + "products/?name_exact=example&limit=100&offset=100"
        first = _page(rows, count=101, next_link=link)
        self.connection.getresponse.side_effect = [
            response(first), response(_page([{"id": 101, "name": "example", "prod_type": 2}],
                                            count=101))]
        result = self.lookup.product_occupancy("example")
        self.assertEqual((result.status, result.reason), ("ambiguous", "multiple_matches"))
        self.assertEqual(self.connection.request.call_count, 2)
        self.connection.getresponse.side_effect = [response(first), response({}, status=503)]
        result = self.lookup.product_occupancy("example")
        self.assertEqual((result.status, result.reason), ("ambiguous", "read_failed"))
        self.assertEqual(self.connection.request.call_count, 4)

    def test_failed_read(self):
        """Do not infer absence from an HTTP error or invalid pagination."""
        for reply in (response({}, status=403), response({}, status=404),
                      response({}, status=500), response(_page([], count=1))):
            self.connection.getresponse.return_value = reply
            result = self.lookup.product_occupancy("example")
            self.assertEqual(result.status, "ambiguous")
            self.assertIsNone(result.binding)

    def test_invalid_local_scope(self):
        """Reject invalid local identity and unqualified versions before I/O."""
        for binding in (ConsumerBinding("other", "project", "42", None, None),
                        ConsumerBinding(_INSTANCE, "context", "42", None, None),
                        ConsumerBinding(_INSTANCE, "project", "042", None, None),
                        ConsumerBinding(_INSTANCE, "project", "42/7", None, None),
                        ConsumerBinding(_INSTANCE, "project", "9999999999999999999", None, None)):
            with self.assertRaises(DefectDojoLookupError):
                self.lookup.bound_product(binding, product_type_id=2)
        with self.assertRaises(DefectDojoLookupError):
            self.lookup.bound_product(_PRODUCT, product_type_id=True)
        with self.assertRaises(DefectDojoLookupError):
            self.lookup.bound_engagement(_CONTEXT, product=_CONTEXT)
        with self.assertRaises(DefectDojoLookupError):
            self.lookup.product_occupancy(" example")
        with self.assertRaises(DefectDojoLookupError):
            DefectDojoLookup(Mock(), consumer_instance_id=_INSTANCE,
                             observed_version="3.5.401")
        self.connect.assert_not_called()
