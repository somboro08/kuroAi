import hashlib

from app.services.api_keys import hash_api_key


def test_api_key_hash_is_sha256_and_not_reversible_storage() -> None:
    raw_key = "kuro_sk_live_example-secret"

    hashed_key = hash_api_key(raw_key)

    assert hashed_key == hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    assert hashed_key != raw_key
    assert len(hashed_key) == 64
