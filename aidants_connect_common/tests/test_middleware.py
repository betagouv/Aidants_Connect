from unittest.mock import MagicMock, patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase

from django_blocklist.models import BlockedIP

from aidants_connect_common.middleware import (
    BlocklistMiddleware2,
    ThrottleIPMiddleware,
    client_ip,
)

CLIENT_IP = "203.0.113.7"
FORGED_IP = "198.51.100.1"


def ok_response(request):
    return HttpResponse("ok")


class ClientIpTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_client_ip_uses_last_x_forwarded_for_value(self):
        request = self.factory.get(
            "/", HTTP_X_FORWARDED_FOR=f"{FORGED_IP}, {CLIENT_IP}"
        )
        self.assertEqual(client_ip(request), CLIENT_IP)

    def test_client_ip_ignores_forged_hostname_in_x_forwarded_for(self):
        request = self.factory.get(
            "/", HTTP_X_FORWARDED_FOR=f"abc.xff.example.org, {CLIENT_IP}"
        )
        self.assertEqual(client_ip(request), CLIENT_IP)

    def test_client_ip_ignores_client_ip_header(self):
        request = self.factory.get(
            "/", HTTP_CLIENT_IP=FORGED_IP, HTTP_X_FORWARDED_FOR=CLIENT_IP
        )
        self.assertEqual(client_ip(request), CLIENT_IP)

    def test_client_ip_falls_back_to_remote_addr_without_x_forwarded_for(self):
        request = self.factory.get("/", REMOTE_ADDR=CLIENT_IP)
        self.assertEqual(client_ip(request), CLIENT_IP)

    def test_client_ip_returns_none_when_last_value_is_not_an_ip(self):
        request = self.factory.get("/", HTTP_X_FORWARDED_FOR="abc.xff.example.org")
        self.assertIsNone(client_ip(request))

    def test_client_ip_accepts_ipv6(self):
        request = self.factory.get("/", HTTP_X_FORWARDED_FOR="2001:db8::1")
        self.assertEqual(client_ip(request), "2001:db8::1")


class BlocklistMiddleware2Tests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.middleware = BlocklistMiddleware2(ok_response)

    def test_blocks_request_from_blocklisted_client_ip(self):
        BlockedIP.objects.create(ip=CLIENT_IP)
        request = self.factory.get("/", HTTP_X_FORWARDED_FOR=CLIENT_IP)
        self.assertEqual(self.middleware(request).status_code, 400)

    def test_blocked_request_increments_tally(self):
        BlockedIP.objects.create(ip=CLIENT_IP)
        self.middleware(self.factory.get("/", HTTP_X_FORWARDED_FOR=CLIENT_IP))
        self.assertEqual(BlockedIP.objects.get(ip=CLIENT_IP).tally, 1)

    def test_forged_x_forwarded_for_does_not_bypass_block(self):
        BlockedIP.objects.create(ip=CLIENT_IP)
        request = self.factory.get(
            "/", HTTP_X_FORWARDED_FOR=f"{FORGED_IP}, {CLIENT_IP}"
        )
        self.assertEqual(self.middleware(request).status_code, 400)

    def test_hostname_in_x_forwarded_for_does_not_raise(self):
        request = self.factory.get("/", HTTP_X_FORWARDED_FOR="abc.xff.example.org")
        self.assertEqual(self.middleware(request).status_code, 200)

    def test_lets_through_client_ip_absent_from_blocklist(self):
        request = self.factory.get("/", HTTP_X_FORWARDED_FOR=CLIENT_IP)
        self.assertEqual(self.middleware(request).status_code, 200)

    def test_lets_through_explicitly_allowed_method(self):
        BlockedIP.objects.create(
            ip=CLIENT_IP, allowed_methods=BlockedIP.method_names_to_intflag("GET")
        )
        request = self.factory.get("/", HTTP_X_FORWARDED_FOR=CLIENT_IP)
        self.assertEqual(self.middleware(request).status_code, 200)


@patch("aidants_connect_common.middleware.update_blocklist")
@patch("aidants_connect_common.middleware.Redis")
class ThrottleIPMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def not_found_response(self, request):
        return HttpResponse(status=404)

    def call(self, redis_cls, **headers):
        redis_cls.from_url.return_value = MagicMock(incr=MagicMock(return_value=999))
        middleware = ThrottleIPMiddleware(self.not_found_response)
        middleware(self.factory.get("/", **headers))

    def test_blocklists_real_client_ip_not_forged_one(self, redis_cls, update):
        self.call(redis_cls, HTTP_X_FORWARDED_FOR=f"{FORGED_IP}, {CLIENT_IP}")
        update.assert_called_once_with({CLIENT_IP})

    def test_does_not_blocklist_invalid_ip(self, redis_cls, update):
        self.call(redis_cls, HTTP_X_FORWARDED_FOR="abc.xff.example.org")
        update.assert_not_called()
