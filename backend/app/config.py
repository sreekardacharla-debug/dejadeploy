"""Application configuration loaded from environment variables and .env."""

import os
import warnings
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ENV_FILE = _REPO_ROOT / ".env"
_ENV_EXAMPLE_FILE = _REPO_ROOT / ".env.example"
_ACTIVE_ENV_FILE = _ENV_FILE if _ENV_FILE.exists() else _ENV_EXAMPLE_FILE

_PLACEHOLDER_TOKENS = {"", "replace_me", "changeme", "change_me", "your-admin-token", "your-webhook-token"}


class Settings(BaseSettings):
    """Typed settings for the DéjàDeploy backend."""

    model_config = SettingsConfigDict(
        env_file=str(_ACTIVE_ENV_FILE) if _ACTIVE_ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Hindsight Cloud (verify the exact URL shown on your Connect page)
    hindsight_api_url: str = "https://api.hindsight.ai"
    hindsight_api_key: str = ""

    # Groq (primary per AGENTS.md)
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_model: str = "qwen/qwen3-32b"

    # OpenRouter (supported per .env.example)
    openrouter_api_key: str = ""
    openrouter_api_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openrouter/free"
    openrouter_fallback_model: str = "google/gemma-4-26b-a4b-it:free"

    # App
    dejadeploy_org: str = "paykaro"
    database_url: str = "sqlite:///./dejadeploy.db"
    backend_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    next_public_api_url: str = "http://localhost:8000"

    # Authentication — GitHub Action webhook token and console/admin token
    dejadeploy_webhook_token: str = "replace_me"
    dejadeploy_admin_token: str = ""
    dejadeploy_public_url: str = "https://example.ngrok-free.app"

    # Multi-tenant org tokens: comma-separated "org:token" pairs (e.g. "acme:tok1,globex:tok2").
    # Each token authenticates API calls scoped to its organization profile, dataset, and memory banks.
    dejadeploy_org_tokens: str = ""

    # OIDC / SSO bearer-token authentication (optional; e.g. Auth0, Keycloak, Entra ID)
    dejadeploy_oidc_issuer: str = ""
    dejadeploy_oidc_audience: str = ""
    dejadeploy_oidc_jwks_url: str = ""
    dejadeploy_oidc_roles_claim: str = "roles"
    dejadeploy_oidc_admin_role: str = "dejadeploy-admin"

    # HTTP hardening
    dejadeploy_cors_origins: str = ""  # comma-separated extra origins
    rate_limit_per_minute: int = 120
    max_request_bytes: int = 2_000_000
    # Optional Redis URL for shared sliding-window rate limiting across replicas
    # (requires the optional "redis" extra). Falls back to in-process limiting on errors.
    redis_url: str = ""

    # Audit log of state-changing requests (and auth failures)
    dejadeploy_audit_enabled: bool = True

    # Demo endpoints (replay/reset) — disable in production deployments
    dejadeploy_demo_enabled: bool = True

    # Band AI room bridge (optional; see app/band_bridge.py)
    band_enabled: bool = False
    band_agent_id: str = ""
    band_api_key: str = ""
    band_human_handle: str = ""
    band_intake_room_id: str = ""
    band_api_url: str = "https://api.band.ai/api/v1"

    def model_post_init(self, __context: object) -> None:
        """Load *_FILE secrets from mounted files (Docker/Kubernetes secrets support)."""
        secret_fields = (
            "hindsight_api_key",
            "groq_api_key",
            "openrouter_api_key",
            "dejadeploy_webhook_token",
            "dejadeploy_admin_token",
        )
        for field in secret_fields:
            file_path = os.environ.get(f"{field.upper()}_FILE")
            if not file_path:
                continue
            try:
                value = Path(file_path).read_text(encoding="utf-8").strip()
            except OSError as exc:
                warnings.warn(f"Could not read secret file for {field}: {exc}", RuntimeWarning)
                continue
            if value:
                object.__setattr__(self, field, value)

    @property
    def repo_root(self) -> Path:
        return _REPO_ROOT

    @property
    def data_dir(self) -> Path:
        return _REPO_ROOT / "data" / self.dejadeploy_org

    @property
    def has_hindsight_key(self) -> bool:
        key = self.hindsight_api_key.strip()
        return bool(key) and key != "your-hindsight-api-key"

    @property
    def has_groq_key(self) -> bool:
        key = self.groq_api_key.strip()
        return bool(key) and not key.startswith("gsk_xxx")

    @property
    def has_openrouter_key(self) -> bool:
        key = self.openrouter_api_key.strip()
        return bool(key) and key != "your-openrouter-api-key"

    @property
    def has_webhook_token(self) -> bool:
        return self.dejadeploy_webhook_token.strip().lower() not in _PLACEHOLDER_TOKENS

    @property
    def has_admin_token(self) -> bool:
        return self.dejadeploy_admin_token.strip().lower() not in _PLACEHOLDER_TOKENS

    @property
    def org_tokens(self) -> dict[str, str]:
        """Return token -> org mapping parsed from DEJADEPLOY_ORG_TOKENS."""
        mapping: dict[str, str] = {}
        for entry in self.dejadeploy_org_tokens.split(","):
            entry = entry.strip()
            if not entry or ":" not in entry:
                continue
            org, token = entry.split(":", 1)
            org, token = org.strip(), token.strip()
            if org and token.lower() not in _PLACEHOLDER_TOKENS:
                mapping[token] = org
        return mapping

    @property
    def has_oidc(self) -> bool:
        return bool(self.dejadeploy_oidc_jwks_url.strip())

    @property
    def cors_origins(self) -> list[str]:
        origins = [self.frontend_url.strip()]
        extra = [o.strip() for o in self.dejadeploy_cors_origins.split(",") if o.strip()]
        for origin in ("http://localhost:3000", "http://127.0.0.1:3000", *extra):
            if origin not in origins:
                origins.append(origin)
        return origins


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


settings = get_settings()
