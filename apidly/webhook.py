from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import time
from typing import Mapping, Optional, Union

# Longest timestamp accepted, in digits: any real Unix time fits, and a longer (attacker-supplied) value is refused before
# int() sees it (int() raises ValueError past 4300 digits, which would surface as a 500 in the receiver).
_MAX_TIMESTAMP_DIGITS = 16


def _parse_timestamp(text: str) -> Optional[int]:
    """The Unix time in ``text``, or None unless it is 1 to 16 ASCII digits."""
    if not (
        0 < len(text) <= _MAX_TIMESTAMP_DIGITS and text.isascii() and text.isdigit()
    ):
        return None
    return int(text)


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
    ts = None if t is None else _parse_timestamp(t)
    if t is None or ts is None:
        return False
    current = time.time() if now is None else now
    # Fail closed: `not (diff <= tol)` rejects a NaN tolerance, where `diff > tol` is False and would accept any age.
    if not (abs(current - ts) <= tolerance_sec):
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
    # Accept an int timestamp too (parity with the JS SDK's String(timestamp)): a caller that parsed the header into an
    # int would otherwise have every genuine delivery rejected. `bool` is an int subclass, so refuse it explicitly.
    if isinstance(timestamp, bool):
        return False
    if isinstance(timestamp, int):
        timestamp = str(timestamp)
    if (
        not (
            isinstance(webhook_id, str)
            and isinstance(timestamp, str)
            and isinstance(signature, str)
        )
        or not secret
    ):
        return False
    ts = _parse_timestamp(timestamp)
    if not webhook_id or ts is None:
        return False
    current = time.time() if now is None else now
    # Fail closed on a NaN tolerance (see verify_webhook).
    if not (abs(current - ts) <= tolerance_sec):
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
    return verify_webhook(
        raw_body, lower.get("apidly-signature", ""), secret, tolerance_sec, now
    )
