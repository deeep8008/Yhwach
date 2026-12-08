import hashlib
import hmac
from src.solution import verify_webhook_signature


def test_verify_webhook_signature():
    secret = "whsec_utf8_é"
    payload = b'{"event":"paid"}'
    sig = "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(secret, payload, sig) is True
    assert verify_webhook_signature(secret, payload, sig.upper()) is True
    assert verify_webhook_signature(secret, payload, "sha256=" + "0" * 64) is False
    assert verify_webhook_signature(secret, payload, "invalid") is False
