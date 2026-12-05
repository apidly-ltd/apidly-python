"""Edge cases for webhook signature verification (issue #5).

All offline: signatures are built locally with hmac/hashlib and an
explicit ``now`` is passed so nothing depends on the clock.
"""

import base64
import hashlib
import hmac
import unittest

from apidly.webhook import (
    verify_standard_webhook,
    verify_webhook,
    verify_webhook_request,
)

SECRET = "whsec_" + base64.b64encode(b"test-signing-key").decode()
BODY = b'{"event":"ping"}'
NOW = 1_700_000_000


def apidly_header(body=BODY, secret=SECRET, ts=NOW):
    sig = hmac.new(
        secret.encode(), str(ts).encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    return f"t={ts},v1={sig}"


def standard_signature(body=BODY, secret=SECRET, webhook_id="msg_1", ts=NOW):
    key = base64.b64decode(secret[len("whsec_"):])
    signed = webhook_id.encode() + b"." + str(ts).encode() + b"." + body
    digest = hmac.new(key, signed, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


class VerifyWebhookEdgeCases(unittest.TestCase):
    def test_valid_signature(self):
        self.assertTrue(verify_webhook(BODY, apidly_header(), SECRET, now=NOW))

    def test_timestamp_too_old(self):
        header = apidly_header(ts=NOW - 301)
        self.assertFalse(verify_webhook(BODY, header, SECRET, now=NOW))

    def test_timestamp_too_far_in_future(self):
        header = apidly_header(ts=NOW + 301)
        self.assertFalse(verify_webhook(BODY, header, SECRET, now=NOW))

    def test_timestamp_at_tolerance_edge(self):
        header = apidly_header(ts=NOW - 300)
        self.assertTrue(verify_webhook(BODY, header, SECRET, now=NOW))

    def test_tampered_body(self):
        self.assertFalse(
            verify_webhook(b'{"event":"pong"}', apidly_header(), SECRET, now=NOW)
        )

    def test_wrong_secret(self):
        self.assertFalse(
            verify_webhook(BODY, apidly_header(), "whsec_other", now=NOW)
        )

    def test_multiple_signatures_one_valid(self):
        header = apidly_header() + ",v1=" + "0" * 64
        self.assertTrue(verify_webhook(BODY, header, SECRET, now=NOW))

    def test_multiple_signatures_none_valid(self):
        header = f"t={NOW},v1={'0' * 64},v1={'f' * 64}"
        self.assertFalse(verify_webhook(BODY, header, SECRET, now=NOW))

    def test_missing_header(self):
        self.assertFalse(verify_webhook(BODY, "", SECRET, now=NOW))

    def test_body_as_str_and_bytes(self):
        header = apidly_header()
        self.assertTrue(verify_webhook(BODY.decode(), header, SECRET, now=NOW))
        self.assertTrue(verify_webhook(BODY, header, SECRET, now=NOW))


class VerifyStandardWebhookEdgeCases(unittest.TestCase):
    def test_valid_signature(self):
        self.assertTrue(
            verify_standard_webhook(
                BODY, "msg_1", str(NOW), standard_signature(), SECRET, now=NOW
            )
        )

    def test_stale_timestamp(self):
        sig = standard_signature(ts=NOW - 301)
        self.assertFalse(
            verify_standard_webhook(
                BODY, "msg_1", str(NOW - 301), sig, SECRET, now=NOW
            )
        )

    def test_tampered_body(self):
        self.assertFalse(
            verify_standard_webhook(
                b"{}", "msg_1", str(NOW), standard_signature(), SECRET, now=NOW
            )
        )

    def test_wrong_secret(self):
        other = "whsec_" + base64.b64encode(b"other-key").decode()
        self.assertFalse(
            verify_standard_webhook(
                BODY, "msg_1", str(NOW), standard_signature(), other, now=NOW
            )
        )

    def test_multiple_signatures_one_valid(self):
        bogus = "v1," + base64.b64encode(b"\x00" * 32).decode()
        sig = bogus + " " + standard_signature()
        self.assertTrue(
            verify_standard_webhook(BODY, "msg_1", str(NOW), sig, SECRET, now=NOW)
        )

    def test_missing_signature(self):
        self.assertFalse(
            verify_standard_webhook(BODY, "msg_1", str(NOW), "", SECRET, now=NOW)
        )


class VerifyWebhookRequestEdgeCases(unittest.TestCase):
    def test_header_names_any_case_apidly(self):
        headers = {"APIDLY-SIGNATURE": apidly_header()}
        self.assertTrue(verify_webhook_request(BODY, headers, SECRET, now=NOW))

    def test_header_names_any_case_standard(self):
        headers = {
            "Webhook-Id": "msg_1",
            "WEBHOOK-TIMESTAMP": str(NOW),
            "Webhook-Signature": standard_signature(),
        }
        self.assertTrue(verify_webhook_request(BODY, headers, SECRET, now=NOW))

    def test_missing_headers(self):
        self.assertFalse(verify_webhook_request(BODY, {}, SECRET, now=NOW))


if __name__ == "__main__":
    unittest.main()
