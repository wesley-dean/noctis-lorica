"""Exercise the external provider boundary with independent synthetic selections."""

import json
import pickle
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from threading import Event, Thread
from uuid import uuid4

from noctis_lorica.credentials import (
    CredentialAuthorizationError, CredentialGrant, CredentialUnavailableError,
    OperationContext, build_child_environment,
)
from noctis_lorica.external_credentials import (
    ArtifactSelection, AttemptBinding, CredentialRoute, DeliveryResponse, DeliverySession,
    ExternalCredentialFactory, ForgeDeliveryRequest, InvocationBinding, NativeDeliveryRequest,
    ScanSource,
)


def canonical(value):
    """Encode synthetic request metadata in the established canonical form."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


class FakeClient:
    """Return a synthetic value only for separately selected binding digests."""

    def __init__(self):
        """Retain a separate test-only admission set and delivery counters."""
        self.allowed = {}
        self.calls = []
        self.transform = lambda response: response
        self.action = lambda cancelled: None

    def exchange(self, binding, *, deadline, cancelled):
        """Exercise correlation without opening a network connection."""
        self.calls.append(binding.digest())
        self.action(cancelled)
        if cancelled() or binding.digest() not in self.allowed:
            return None
        return self.transform(DeliveryResponse(
            1, binding.session.session_id, binding.grant.context.request_id,
            binding.correlation_id, binding.digest(), "delivered", self.allowed[binding.digest()],
        ))


class ExternalCredentialTests(unittest.TestCase):
    """Verify exact bindings, fail-closed resolution and single-use session scope."""

    def setUp(self):
        """Establish synthetic original discovery selections and controllable clocks."""
        self.inv = InvocationBinding("deployment", str(uuid4()), str(uuid4()), str(uuid4()),
                                     "discovery", "new", None, "a" * 64, None, None)
        self.session = DeliverySession(str(uuid4()), "runner", "broker",
                                       "2026-12-07T00:00:00Z", "2026-12-07T00:10:00Z")
        self.route = CredentialRoute("b" * 64, "forge-plugin", "c" * 64, "d" * 64,
                                     b"{}", "NOCTIS_SECRET_FORGE_A")
        self.now = datetime(2026, 12, 7, 0, 1, tzinfo=timezone.utc)
        self.elapsed = 100.0
        self.live = True
        self.authorized = set()
        self.client = FakeClient()
        self.factory = self.make_factory()

    def make_factory(self):
        """Compose the test-only client and independently maintained current guards."""
        return ExternalCredentialFactory(
            invocation=self.inv, session=self.session, client=self.client,
            session_current=lambda: self.live, timeout_seconds=5,
            clock=lambda: self.now, monotonic_clock=lambda: self.elapsed,
        )

    def forge(self, account="account-a", credential="forge-a"):
        """Construct one synthetic namespace request, separate from admission."""
        context = OperationContext("deployment", "forge", "forge", "discover_repositories",
                                   str(uuid4()), "installation", account, "team")
        grant = CredentialGrant(context, credential)
        envelope = canonical({
            "contract_version": 1, "instance_id": "forge", "operation": context.operation,
            "request_id": context.request_id, "configuration": {},
            "parameters": {"scope": {"forge_instance_id": "installation",
                                      "account_id": account, "namespace": "team"}},
        })
        request = ForgeDeliveryRequest(envelope, "e" * 64, "f" * 64, str(uuid4()), None)
        route = self.route if credential == "forge-a" else replace(self.route, environment_name="NOCTIS_SECRET_FORGE_B")
        return AttemptBinding(1, self.inv, self.session, grant, route, request, str(uuid4()))

    def admit(self, binding, value="synthetic-token"):
        """Record independent test admission, distinct from provider creation."""
        self.authorized.add(binding.digest())
        self.client.allowed[binding.digest()] = value
        return self.factory.create(grant=binding.grant, binding=binding,
                                   current=lambda actual: actual.digest() in self.authorized)

    def resolve(self, provider, binding):
        """Invoke the exact existing provider port."""
        return provider.resolve(binding.grant.credential_id, context=binding.grant.context)

    def test_multiple_accounts_and_exact_child_environment(self):
        """Resolve only the chosen account and observe rotation on a fresh attempt."""
        first, second = self.forge(), self.forge("account-b", "forge-b")
        provider, other = self.admit(first), self.admit(second, "second-token")
        self.assertIsNone(provider.resolve("forge-b", context=first.grant.context))
        self.assertIsNone(provider.resolve("forge-a", context=second.grant.context))
        self.assertEqual(self.client.calls, [])
        env = build_child_environment(first.grant.context, nonsecret={"PATH": "/usr/bin"},
                                      credential_id=first.grant.credential_id, grant=first.grant,
                                      provider=provider)
        self.assertEqual(dict(env), {"PATH": "/usr/bin", "NOCTIS_CREDENTIAL": "synthetic-token"})
        self.assertIsNone(self.resolve(provider, first))
        self.assertEqual(self.resolve(other, second), "second-token")
        rotated = self.forge()
        self.assertEqual(self.resolve(self.admit(rotated, "rotated-token"), rotated), "rotated-token")
        scanner = OperationContext("deployment", "scanner", "scanner", "scan", str(uuid4()),
                                   project_id=str(uuid4()), generation_id=str(uuid4()))
        self.assertEqual(dict(build_child_environment(scanner, nonsecret={}, provider=other)), {})
        self.assertEqual(len(self.client.calls), 3)

    def test_duplicate_identity_and_mismatched_factory(self):
        """Deny repeated request or correlation across separately created providers."""
        binding = self.forge()
        self.admit(binding)
        for bad in (binding, replace(binding, correlation_id=str(uuid4())),
                    replace(self.forge(), correlation_id=binding.correlation_id)):
            with self.assertRaises(CredentialAuthorizationError):
                self.factory.create(grant=bad.grant, binding=bad, current=lambda _: True)
        other = self.forge()
        with self.assertRaises(CredentialAuthorizationError):
            self.factory.create(grant=binding.grant, binding=other, current=lambda _: True)
        with self.assertRaises(CredentialAuthorizationError):
            self.factory.create(grant=other.grant, binding=replace(other, session=replace(
                self.session, session_id=str(uuid4()))), current=lambda _: True)
        self.assertEqual(self.client.calls, [])

    def test_invalid_binding_shapes_and_exact_request(self):
        """Reject mismatched envelope, scope, configuration, phase and version."""
        binding = self.forge()
        for kwargs in ({"schema_version": True}, {"correlation_id": "bad"},
                       {"route": replace(self.route, effective_settings=b'{"different":true}')},
                       {"grant": self.forge().grant},
                       {"invocation": replace(self.inv, deployment_id="another")}):
            with self.subTest(kwargs=tuple(kwargs)), self.assertRaises(CredentialAuthorizationError):
                replace(binding, **kwargs)
        for raw in (b'{"a":1,"a":2}', b'{ "a":1 }', b'{"password":"synthetic"}'):
            with self.assertRaises(CredentialAuthorizationError):
                replace(self.route, effective_settings=raw)
        with self.assertRaises(CredentialAuthorizationError):
            replace(binding.request, intent_sha256=None)

    def test_revocation_expiry_and_no_retry(self):
        """Check independent authority before and after lookup; latch failures."""
        for mode in ("before", "after", "session", "deadline", "expired", "cancelled"):
            with self.subTest(mode=mode):
                self.live = True
                self.elapsed = 100.0
                self.now = datetime(2026, 12, 7, 0, 1, tzinfo=timezone.utc)
                self.client.action = lambda _: None
                binding = self.forge()
                provider = self.admit(binding)
                count = len(self.client.calls)
                if mode == "before":
                    self.authorized.remove(binding.digest())
                elif mode == "after":
                    self.client.action = lambda _: self.authorized.remove(binding.digest())
                elif mode == "session":
                    self.live = False
                elif mode == "deadline":
                    self.client.action = lambda _: setattr(self, "elapsed", 106.0)
                elif mode == "expired":
                    self.now = datetime(2026, 12, 7, 0, 10, tzinfo=timezone.utc)
                else:
                    provider.cancel()
                self.assertIsNone(self.resolve(provider, binding))
                self.assertEqual(len(self.client.calls) - count, int(mode in ("after", "deadline")))
                self.authorized.add(binding.digest())
                self.assertIsNone(self.resolve(provider, binding))

    def test_malformed_response_and_safe_failure(self):
        """Reject wrong response correlation, invalid values and raw exceptions."""
        changes = ({"schema_version": True}, {"session_id": str(uuid4())},
                   {"request_id": str(uuid4())}, {"correlation_id": str(uuid4())},
                   {"binding_sha256": "0" * 64}, {"status": "unavailable"},
                   {"value": ""}, {"value": "bad\nvalue"}, {"value": "x" * 16385},
                   {"value": "\ud800"})
        for change in changes:
            with self.subTest(change=tuple(change)):
                binding = self.forge()
                provider = self.admit(binding)
                self.client.transform = lambda response: replace(response, **change)
                self.assertIsNone(self.resolve(provider, binding))
        binding = self.forge()
        provider = self.admit(binding)
        def fail(_):
            """Simulate an ordinary client failure with sensitive details."""
            raise RuntimeError("synthetic-token")
        self.client.action = fail
        with self.assertRaisesRegex(CredentialUnavailableError, "^required credential unavailable$"):
            build_child_environment(binding.grant.context, nonsecret={},
                                    credential_id=binding.grant.credential_id,
                                    grant=binding.grant, provider=provider)

    def test_concurrent_resolution_and_session_close(self):
        """Allow one exchange, cancel it and refuse late results or new admission."""
        binding = self.forge()
        provider = self.admit(binding)
        entered, release = Event(), Event()
        results = []
        def block(cancelled):
            """Hold the test exchange until the main test invalidates it."""
            entered.set()
            release.wait(3)
            self.assertTrue(cancelled())
        self.client.action = block
        worker = Thread(target=lambda: results.append(self.resolve(provider, binding)))
        worker.start()
        try:
            self.assertTrue(entered.wait(3))
            self.assertIsNone(self.resolve(provider, binding))
            self.factory.close()
        finally:
            release.set()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(results, [None])
        self.assertEqual(len(self.client.calls), 1)
        other = self.forge()
        with self.assertRaises(CredentialAuthorizationError):
            self.admit(other)

    def test_native_provision_and_stream_context(self):
        """Preserve project-only provision and exact artifact/mutation identity."""
        inv = replace(self.inv, phase="consume", mode="original", header_sha256="e" * 64,
                      consumer_instance_id="dd", plan_sha256="1" * 64)
        project, generation = str(uuid4()), str(uuid4())
        context = OperationContext("deployment", "dd", "consumer", "provision", str(uuid4()),
                                   project_id=project)
        request = NativeDeliveryRequest("GET", "products/", b'{"name_exact":"project"}',
                                        inv.header_sha256, None, None, "installation", "native",
                                        None, None)
        binding = AttemptBinding(1, inv, self.session, CredentialGrant(context, "dd"),
                                 self.route, request, str(uuid4()))
        self.inv, self.factory = inv, None
        self.factory = self.make_factory()
        self.assertEqual(self.resolve(self.admit(binding), binding), "synthetic-token")
        artifact = ArtifactSelection(inv.run_id, inv.header_sha256, "2" * 64, generation,
                                     "3" * 64, "reports/report.sarif", "4" * 64)
        stream = OperationContext("deployment", "dd", "consumer", "consume_sarif", str(uuid4()),
                                  project_id=project, generation_id=generation,
                                  scanner_instance_id="scanner", analyzer_id="semgrep")
        post = NativeDeliveryRequest("POST", "import-scan/", b'{"engagement":1}', inv.header_sha256,
                                     "5" * 64, stream.request_id, "installation", "native", artifact, ())
        delivery = AttemptBinding(1, inv, self.session, CredentialGrant(stream, "dd"),
                                  self.route, post, str(uuid4()))
        self.assertEqual(self.resolve(self.admit(delivery), delivery), "synthetic-token")
        with self.assertRaises(CredentialAuthorizationError):
            replace(delivery, request=replace(post, durable_attempt_id=str(uuid4())))
        with self.assertRaises(CredentialAuthorizationError):
            replace(binding, request=replace(request, artifact=artifact))
        with self.assertRaises(CredentialAuthorizationError):
            replace(delivery, request=replace(post, artifact=replace(artifact, generation_id=str(uuid4()))))

    def test_scan_exact_revision_source(self):
        """Bind selected original inventory, native ID and actual scan intent."""
        inv = replace(self.inv, phase="scan", mode="original", header_sha256="e" * 64)
        context = OperationContext("deployment", "forge", "forge", "checkout", str(uuid4()),
                                   "installation", "account-a", "team", "native")
        source = ScanSource(inv.run_id, inv.header_sha256, str(uuid4()), "1" * 64, "2" * 64,
                            str(uuid4()), str(uuid4()), str(uuid4()))
        envelope = canonical({
            "contract_version": 1, "instance_id": "forge", "request_id": context.request_id,
            "operation": "checkout", "configuration": {},
            "parameters": {"scope": {"forge_instance_id": "installation", "account_id": "account-a",
                                      "namespace": "team"}, "native_id": "native",
                           "clone_url": "https://forge.invalid/team/project.git",
                           "revision": {"algorithm": "sha1", "oid": "a" * 40},
                           "workspace": "/tmp/noctis/source"},
        })
        request = ForgeDeliveryRequest(envelope, inv.header_sha256, "3" * 64, str(uuid4()), source)
        binding = AttemptBinding(1, inv, self.session, CredentialGrant(context, "forge-a"),
                                 self.route, request, str(uuid4()))
        with self.assertRaises(CredentialAuthorizationError):
            replace(binding, request=replace(request, source=replace(source, run_id=str(uuid4()))))
        self.inv = inv
        self.factory = self.make_factory()
        self.assertEqual(self.resolve(self.admit(binding), binding), "synthetic-token")

    def test_sensitive_representation(self):
        """Prevent ordinary repr or pickle from exposing private response data."""
        binding = self.forge()
        provider = self.admit(binding)
        response = DeliveryResponse(1, self.session.session_id, binding.grant.context.request_id,
                                    binding.correlation_id, binding.digest(), "delivered", "synthetic-token")
        for value in (provider, self.factory, response):
            self.assertNotIn("synthetic-token", repr(value))
            self.assertNotIn(self.session.session_id, repr(value))
            with self.assertRaises(TypeError):
                pickle.dumps(value)
