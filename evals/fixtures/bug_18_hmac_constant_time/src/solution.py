import hashlib
import hmac


def verify_webhook_signature(secret: str, payload: bytes, header_sig: str) -> bool:
    expected = hmac.new(secret.encode("ascii"), payload, hashlib.sha256).hexdigest()
    return header_sig == expected
