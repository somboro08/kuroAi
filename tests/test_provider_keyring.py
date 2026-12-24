from types import SimpleNamespace

from pydantic import SecretStr

from app.providers import keyring


def test_provider_keyring_round_robins_configured_keys(monkeypatch):
    monkeypatch.setattr(keyring, "get_settings", lambda: SimpleNamespace(
        openai_api_keys="sk-one, sk-two",
        openai_api_key=None,
    ))
    keyring._counters["openai"] = iter([0, 1, 2])
    assert keyring.get_provider_api_key("openai") == "sk-one"
    assert keyring.get_provider_api_key("openai") == "sk-two"
    assert keyring.get_provider_api_key("openai") == "sk-one"


def test_provider_keyring_keeps_single_key_compatibility(monkeypatch):
    monkeypatch.setattr(keyring, "get_settings", lambda: SimpleNamespace(
        anthropic_api_keys="",
        anthropic_api_key=SecretStr("legacy-key"),
    ))
    assert keyring.get_provider_api_key("anthropic") == "legacy-key"
