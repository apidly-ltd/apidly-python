from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import time
from typing import Mapping, Optional, Union


def verify_webhook(
    raw_body: Union[bytes, str],
    header: str,
    secret: str,
    tolerance_sec: int = 300,
    now: Optional[float] = None,
) -> bool:
    """Check the ``Apidly-Signature`` header of a webhook delivery.

    The signature is HMAC-SHA256 (hex) of ``<t>.<raw body>`` keyed by the signing secret. Pass the RAW body exactly as
    received, before any JSON parsing. While a rotated secret is still valid the header carries two ``v1`` values;
    either one may match. Deliveries older (or newer) than ``tolerance_sec`` seconds are rejected.
    """
    if not isinstance(header, str) or not secret:
        return False
    parts = [p.strip() for p in header.split(",")]
    t = next((p[2:] for p in parts if p.startswith("t=")), None)
    if t is None or not (t.isascii() and t.isdigit()):
        return False
    current = time.time() if now is None else now
    if abs(current - int(t)) > tolerance_sec:
        return False
    body = raw_body.encode() if isinstance(raw_body, str) else bytes(raw_body)
    expected = hmac.new(
        secret.encode(), t.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    return any(
        hmac.compare_digest(p[3:].lower().encode(), expected.encode())
        for p in parts
        if p.startswith("v1=")
    )


def _standard_key(secret: str) -> bytes:
    """HMAC key of the Standard Webhooks signature: the base64-decoded part after ``whsec_`` (the text itself when
    there is no such part)."""
    rest = secret[6:] if secret.startswith("whsec_") else ""
    try:
        # Lenient like the signer: secrets made before the format was fixed may use the URL-safe alphabet.
        key = base64.urlsafe_b64decode(rest + "=" * (-len(rest) % 4)) if rest else b""
    except (binascii.Error, ValueError):
        key = b""
    return key or secret.encode()


def verify_standard_webhook(
    raw_body: Union[bytes, str],
    webhook_id: str,
    timestamp: str,
    signature: str,
    secret: str,
    tolerance_sec: int = 300,
    now: Optional[float] = None,
) -> bool:
    """Check the Standard Webhooks headers of a delivery: ``webhook-id``, ``webhook-timestamp`` and
    ``webhook-signature`` (https://www.standardwebhooks.com).

    The signature is base64 HMAC-SHA256 of ``<webhook-id>.<webhook-timestamp>.<raw body>``, keyed with the bytes you get
    by base64-decoding the part of the secret after ``whsec_``. The header holds ``v1,<signature>`` values separated by
    a space (two while a rotation overlaps); either may match. Pass the RAW body, before any JSON parsing.
    """
    if not (isinstance(webhook_id, str) and isinstance(timestamp, str) and isinstance(signature, str)) or not secret:
        return False
    if not webhook_id or not (timestamp.isascii() and timestamp.isdigit()):
        return False
    current = time.time() if now is None else now
    if abs(current - int(timestamp)) > tolerance_sec:
        return False
    body = raw_body.encode() if isinstance(raw_body, str) else bytes(raw_body)
    signed = webhook_id.encode() + b"." + timestamp.encode() + b"." + body
    expected = hmac.new(_standard_key(secret), signed, hashlib.sha256).digest()
    for part in signature.split():
        if not part.startswith("v1,"):
            continue
        try:
            got = base64.b64decode(part[3:], validate=True)
        except (binascii.Error, ValueError):
            continue
        if hmac.compare_digest(got, expected):
            return True
    return False


def verify_webhook_request(
    raw_body: Union[bytes, str],
    headers: Mapping[str, str],
    secret: str,
    tolerance_sec: int = 300,
    now: Optional[float] = None,
) -> bool:
    """Verify a delivery from its headers: the Standard Webhooks set when ``webhook-signature`` is present, otherwise
    the ``Apidly-Signature`` header. Header names are matched case-insensitively."""
    lower = {str(k).lower(): v for k, v in headers.items()}
    if "webhook-signature" in lower:
        return verify_standard_webhook(
            raw_body,
            lower.get("webhook-id", ""),
            lower.get("webhook-timestamp", ""),
            lower["webhook-signature"],
            secret,
            tolerance_sec,
            now,
        )
    return verify_webhook(raw_body, lower.get("apidly-signature", ""), secret, tolerance_sec, now)
