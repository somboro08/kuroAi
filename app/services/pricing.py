from app.models.wallet import PricingRule


def pricing_mode_for_model(model_slug: str) -> str:
    """Embeddings are billed on input tokens only; chat uses input and output."""
    return "embedding" if model_slug.startswith("text-embedding-") else "chat"


def is_pricing_configured(model_slug: str, rule: PricingRule | None) -> bool:
    if rule is None or not rule.active or rule.input_fcfa_per_million <= 0:
        return False
    if pricing_mode_for_model(model_slug) == "embedding":
        return True
    return rule.output_fcfa_per_million > 0
