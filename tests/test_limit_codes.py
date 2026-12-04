"""The 409 limit codes and the 403 hold code keep their code, message and class; the secret never shows in a repr."""

import unittest

from apidly import ConflictError, PermissionDeniedError
from apidly.client import Client
from apidly.errors import error_from_response


class LimitCodes(unittest.TestCase):
    def test_codes_and_classes(self) -> None:
        for status, code, cls in (
            (409, "server_limit_reached", ConflictError),
            (409, "gpu_limit_reached", ConflictError),
            (403, "instance_suspended", PermissionDeniedError),
        ):
            body = {"error": {"code": code, "message": "m", "requestId": "req_1"}}
            err = error_from_response(status, body, {})
            self.assertIsInstance(err, cls)
            self.assertEqual(err.code, code)
            self.assertEqual(err.request_id, "req_1")

    def test_client_repr_hides_the_key(self) -> None:
        c = Client(api_key="sk_" + "live_secret_value")
        self.assertNotIn("secret_value", repr(c))


if __name__ == "__main__":
    unittest.main()
