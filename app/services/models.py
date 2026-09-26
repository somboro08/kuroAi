from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.ai_model import AIModel

def list_active_models(db: Session) -> list[AIModel]:
    return list(db.scalars(select(AIModel).where(AIModel.active.is_(True)).order_by(AIModel.provider, AIModel.slug)).all())
