"""Add OpenAI-compatible embedding model to the catalog."""
from collections.abc import Sequence
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "0005_sdk_embeddings"
down_revision: Union[str, None] = "0004_wallet_billing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.execute(sa.text("INSERT INTO ai_models (slug, display_name, provider, context_window, input_price, output_price, active) VALUES ('text-embedding-3-small', 'Text Embedding 3 Small', 'openai', 8191, 0, 0, true) ON CONFLICT (slug) DO NOTHING"))
    op.get_bind().execute(
        sa.text("INSERT INTO pricing_rules (id, model_slug, provider, input_fcfa_per_million, output_fcfa_per_million, active) VALUES (:id, 'text-embedding-3-small', 'openai', 0, 0, true) ON CONFLICT (model_slug, provider) DO NOTHING"),
        {"id": "fe716a5b-0e92-4d77-90f9-e2ac960b5af5"},
    )

def downgrade() -> None:
    op.execute(sa.text("DELETE FROM pricing_rules WHERE model_slug = 'text-embedding-3-small' AND provider = 'openai'"))
    op.execute(sa.text("DELETE FROM ai_models WHERE slug = 'text-embedding-3-small'"))
