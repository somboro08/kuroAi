from fastapi import APIRouter

from app.api.v1.routes.health import router as health_router
from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.organizations import router as organizations_router
from app.api.v1.routes.projects import router as projects_router
from app.api.v1.routes.api_keys import router as api_keys_router
from app.api.v1.routes.models import router as models_router
from app.api.v1.routes.chat import router as chat_router
from app.api.v1.routes.usage import router as usage_router
from app.api.v1.routes.wallet import router as wallet_router
from app.api.v1.routes.embeddings import router as embeddings_router
from app.api.v1.routes.admin import router as admin_router
from app.api.v1.routes.agent_tasks import router as agent_tasks_router

router = APIRouter()
router.include_router(health_router, tags=["health"])
router.include_router(auth_router)
router.include_router(organizations_router)
router.include_router(projects_router)
router.include_router(api_keys_router)
router.include_router(models_router)
router.include_router(chat_router)
router.include_router(usage_router)
router.include_router(wallet_router)
router.include_router(embeddings_router)
router.include_router(admin_router)
router.include_router(agent_tasks_router)
