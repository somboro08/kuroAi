from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    app_name: str = "KuroAI"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False
    api_prefix: str = "/api"
    secret_key: SecretStr = Field(default=SecretStr("change-me-in-production"))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    database_url: str = "postgresql+psycopg://kuroai:kuroai@localhost:5432/kuroai"
    redis_url: str = "redis://localhost:6379/0"
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    openai_api_keys: str = ""
    anthropic_api_keys: str = ""
    gemini_api_keys: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    customer_price_multiplier: float = 1.2
    frontend_url: str = "http://localhost:3000"
    mobile_money_webhook_secret: SecretStr | None = None
    admin_emails: str = ""
    rate_limit_enabled: bool = False
    rate_limit_window_seconds: int = 60
    rate_limit_global_per_window: int = 10000
    rate_limit_user_per_window: int = 120
    rate_limit_organization_per_window: int = 600
    rate_limit_project_per_window: int = 60
    rate_limit_api_key_per_window: int = 60
    provider_max_retries: int = 2
    provider_retry_base_seconds: float = 0.25
    provider_timeout_seconds: float = 60.0
    circuit_breaker_enabled: bool = True
    circuit_breaker_failure_threshold: int = 5
    circuit_breaker_failure_window_seconds: int = 30
    circuit_breaker_open_seconds: int = 20
    provider_concurrency_enabled: bool = False
    provider_max_concurrent_requests: int = 20
    provider_queue_wait_seconds: float = 10.0
    provider_concurrency_lease_seconds: int = 600
    model_routing_enabled: bool = False
    model_routing_json: str = ""
    model_fallbacks_json: str = ""
    response_cache_enabled: bool = False
    response_cache_ttl_seconds: int = 300
    sandbox_runtime_url: str = ""
    sandbox_runtime_token: SecretStr | None = None
    sandbox_default_cpu: str = "1"
    sandbox_default_memory_mb: int = 1024
    sandbox_default_disk_mb: int = 2048
    sandbox_max_workspaces_per_user: int = 3
    sandbox_max_workspaces_per_project: int = 10
    sandbox_max_provisioning_per_user: int = 1
    sandbox_max_provisioning_per_project: int = 3

@lru_cache
def get_settings() -> Settings:
    return Settings()
