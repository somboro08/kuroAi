from fastapi import APIRouter
from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.ai_model import ModelListResponse
from app.services.models import list_active_models_with_pricing_status

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=ModelListResponse, summary="List active AI models")
def list_models(_: CurrentPrincipal, db: DbSession) -> ModelListResponse:
    models = list_active_models_with_pricing_status(db)
    return {
        "object": "list",
        "data": [
            {
                "id": model.slug,
                "object": "model",
                "created": 0,
                "owned_by": model.provider,
                "display_name": model.display_name,
                "context_window": model.context_window,
                "input_price": model.input_price,
                "output_price": model.output_price,
                "pricing_configured": pricing_configured,
                "supports_chat": model.supports_chat,
                "supports_streaming": model.supports_streaming,
                "supports_vision": model.supports_vision,
                "supports_tools": model.supports_tools,
                "supports_embeddings": model.supports_embeddings,
            }
            for model, pricing_configured in models
        ],
    }
