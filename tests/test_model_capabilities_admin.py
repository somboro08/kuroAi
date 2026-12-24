import pytest
from fastapi import HTTPException

from app.api.v1.routes.admin import _validate_model_capabilities


def test_admin_capabilities_only_allow_implemented_provider_features():
    _validate_model_capabilities("gpt-5", "openai", {"supports_tools": True})
    _validate_model_capabilities("claude-sonnet-4", "anthropic", {"supports_tools": True})
    _validate_model_capabilities("text-embedding-3-small", "openai", {"supports_embeddings": True})

    with pytest.raises(HTTPException) as vision_error:
        _validate_model_capabilities("gpt-5", "openai", {"supports_vision": True})
    assert vision_error.value.status_code == 422

    with pytest.raises(HTTPException) as gemini_tools_error:
        _validate_model_capabilities("gemini-2.5-flash", "gemini", {"supports_tools": True})
    assert gemini_tools_error.value.status_code == 422

    with pytest.raises(HTTPException) as chat_embeddings_error:
        _validate_model_capabilities("gpt-5", "openai", {"supports_embeddings": True})
    assert chat_embeddings_error.value.status_code == 422
