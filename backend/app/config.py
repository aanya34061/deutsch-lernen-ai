import os
from pathlib import Path
from tempfile import gettempdir
from typing import Optional
from urllib.parse import urlsplit
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
VERCEL_RUNTIME = os.environ.get("VERCEL", "").lower() in {"1", "true"}

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="allow")

    FAMILY_REGISTRATION_ENABLED: bool = False
    APP_ENV: str = "development"
    VERCEL_ENV: Optional[str] = None
    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000
    DEBUG: bool = False
    
    # MongoDB
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "german_learning"
    
    # File storage
    UPLOAD_DIR: str = str(Path(gettempdir()) / "deutsch-uploads" if VERCEL_RUNTIME else BASE_DIR / "uploads")
    MAX_UPLOAD_SIZE_MB: int = 50
    STORAGE_PROVIDER: str = "local"
    S3_ENDPOINT_URL: Optional[str] = None
    S3_BUCKET: Optional[str] = None
    S3_ACCESS_KEY_ID: Optional[str] = None
    S3_SECRET_ACCESS_KEY: Optional[str] = None
    S3_REGION: str = "auto"
    S3_PRESIGNED_URL_SECONDS: int = 300
    BLOB_READ_WRITE_TOKEN: Optional[str] = None
    BLOB_STORE_ID: Optional[str] = None

    # Optional external production error monitoring.
    SENTRY_DSN: Optional[str] = None
    SENTRY_ENVIRONMENT: Optional[str] = None
    
    # AI & Speech
    AI_PROVIDER: str = "disabled"
    CLOUDFLARE_ACCOUNT_ID: Optional[str] = None
    CLOUDFLARE_WORKERS_FREE_CONFIRMED: bool = False
    AI_API_BASE_URL: Optional[str] = None
    AI_API_KEY: Optional[str] = None
    AI_MODEL: Optional[str] = None
    AI_EMBED_MODEL: Optional[str] = None
    AI_WHISPER_MODEL: str = "@cf/openai/whisper-large-v3-turbo"
    AI_REQUEST_TIMEOUT_SECONDS: float = 45.0
    AI_MAX_INPUT_CHARS: int = 20000
    AI_MAX_OUTPUT_TOKENS: int = 512
    AI_MAX_AUDIO_BYTES: int = 2_000_000
    AI_MAX_GLOBAL_DAILY_REQUESTS: int = 120
    AI_MAX_USER_DAILY_REQUESTS: int = 20
    OLLAMA_BASE_URL: Optional[str] = None
    OLLAMA_MODEL: str = "qwen2.5:3b"
    OLLAMA_EMBED_MODEL: str = "nomic-embed-text"
    OLLAMA_TIMEOUT_SECONDS: float = 180.0
    STT_PROVIDER: str = "browser"
    TTS_PROVIDER: str = "browser"
    
    # RAG & Retrieval
    RAG_CHUNK_SIZE: int = 500
    RAG_CHUNK_OVERLAP: int = 100
    RAG_MAX_CHUNKS: int = 4
    RAG_SIMILARITY_THRESHOLD: float = 0.12
    CHAT_MAX_HISTORY_MESSAGES: int = 10
    CHAT_MAX_MESSAGE_LENGTH: int = 2000
    
    # Security & CORS
    CORS_ORIGINS: str = ""
    SESSION_COOKIE_NAME: str = "deutsch_session"
    SESSION_TTL_DAYS: int = 14
    ADMIN_USERNAMES: str = ""

    # One-time Premium payments. Leave unset to keep checkout disabled.
    RAZORPAY_KEY_ID: Optional[str] = None
    RAZORPAY_KEY_SECRET: Optional[str] = None
    RAZORPAY_WEBHOOK_SECRET: Optional[str] = None
    RAZORPAY_MODE: str = "test"
    PAYPAL_CLIENT_ID: Optional[str] = None
    PAYPAL_CLIENT_SECRET: Optional[str] = None
    PAYPAL_WEBHOOK_ID: Optional[str] = None
    PAYPAL_MODE: str = "sandbox"
    FRONTEND_BASE_URL: Optional[str] = None

    # Google OAuth 2.0 / OpenID Connect
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_REDIRECT_URI: Optional[str] = None
    GOOGLE_ALLOWED_REDIRECT_URIS: str = ""

    @property
    def effective_max_upload_size_mb(self) -> int:
        """Respect Vercel's function request-body limit in production."""
        configured = max(1, self.MAX_UPLOAD_SIZE_MB)
        return min(configured, 4) if VERCEL_RUNTIME or self.APP_ENV.lower() == "production" else configured

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        if not origins and self.APP_ENV.lower() != "production":
            return ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"]
        return origins

    @property
    def google_allowed_redirect_uri_list(self) -> list[str]:
        uris = [uri.strip() for uri in self.GOOGLE_ALLOWED_REDIRECT_URIS.split(",") if uri.strip()]
        if self.GOOGLE_REDIRECT_URI and self.GOOGLE_REDIRECT_URI.strip():
            uris.append(self.GOOGLE_REDIRECT_URI.strip())
        return uris

    @property
    def admin_username_list(self) -> list[str]:
        return [username.strip().lower() for username in self.ADMIN_USERNAMES.split(",") if username.strip()]

settings = Settings()
if settings.APP_ENV.lower() == "production":
    if not settings.MONGODB_URI or "localhost" in settings.MONGODB_URI or "127.0.0.1" in settings.MONGODB_URI:
        raise RuntimeError("Production requires a remote MongoDB connection through MONGODB_URI.")
    if settings.AI_PROVIDER.lower() == "ollama":
        raise RuntimeError("Production cannot use a local Ollama provider. Configure a hosted provider or disable AI.")
    if settings.AI_PROVIDER.lower() not in {"disabled", "cloudflare-workers-ai"}:
        raise RuntimeError("Production AI must be disabled or use the Cloudflare Workers AI provider.")
    if settings.AI_PROVIDER.lower() == "cloudflare-workers-ai":
        if not settings.CLOUDFLARE_WORKERS_FREE_CONFIRMED:
            raise RuntimeError("Confirm the Cloudflare account is on Workers Free before enabling production AI.")
        parsed_ai_url = urlsplit(settings.AI_API_BASE_URL or "")
        expected_path = f"/client/v4/accounts/{settings.CLOUDFLARE_ACCOUNT_ID}/ai/v1"
        if (
            parsed_ai_url.scheme != "https"
            or parsed_ai_url.hostname != "api.cloudflare.com"
            or parsed_ai_url.path.rstrip("/") != expected_path
            or not settings.CLOUDFLARE_ACCOUNT_ID
            or not settings.AI_API_KEY
        ):
            raise RuntimeError("Cloudflare Workers AI requires its account-specific HTTPS API base URL and backend token.")
        if settings.AI_MODEL != "@cf/zai-org/glm-4.7-flash":
            raise RuntimeError("Production chat model must be the approved Cloudflare Free model @cf/zai-org/glm-4.7-flash.")
        if settings.AI_EMBED_MODEL != "@cf/google/embeddinggemma-2":
            raise RuntimeError("Production embedding model must be @cf/google/embeddinggemma-2.")
        if settings.AI_WHISPER_MODEL != "@cf/openai/whisper-large-v3-turbo":
            raise RuntimeError("Production speech recognition model must be @cf/openai/whisper-large-v3-turbo.")
    if settings.STORAGE_PROVIDER.lower() not in {"s3", "r2", "s3-compatible", "vercel-blob"}:
        raise RuntimeError("Production requires configured persistent file storage.")
    if "*" in settings.cors_origin_list:
        raise RuntimeError("Production CORS must use explicit frontend origins.")
    if any("localhost" in origin or "127.0.0.1" in origin for origin in settings.cors_origin_list):
        raise RuntimeError("Production CORS_ORIGINS cannot contain local development origins.")
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
