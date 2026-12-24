from pydantic import AliasChoices, Field
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# One settings file for the whole project, at the repository root. Found from
# this file's location, so it works whichever folder the app is started from.
# Real environment variables (Render, tests) always take priority over it.
PROJECT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    APP_NAME: str = "Vehicle Insurance Claim Management System"
    DEBUG: bool = False

    DATABASE_URL: str = "sqlite:///./vehicle_insurance.db"

    JWT_SECRET_KEY: str = Field(
        validation_alias=AliasChoices("JWT_SECRET_KEY", "JWT_SECRET"),
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    # Comma-separated browser origins allowed to call the API.
    CORS_ORIGINS: str = ",".join(
        (
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "https://vehicle-insurance-system-kzaf.vercel.app",
            "https://vehicle-insurance-system-kzaf-k7axq1x6k-rupa2804.vercel.app",
            "https://vehicle-insurance-system-kzaf-e2uizuakr-rupa2804.vercel.app",
        )
    )

    # Supabase Storage (backend only; never expose these to the frontend).
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_EVIDENCE_BUCKET: str = "claim-evidence"
    EVIDENCE_UPLOAD_WINDOW_SECONDS: int = 600
    EVIDENCE_DOWNLOAD_URL_SECONDS: int = 300
    EVIDENCE_MAX_PHOTO_BYTES: int = 10 * 1024 * 1024
    EVIDENCE_MAX_VIDEO_BYTES: int = 100 * 1024 * 1024
    EVIDENCE_MAX_DOCUMENT_BYTES: int = 15 * 1024 * 1024
    EVIDENCE_MAX_FILES_PER_CLAIM: int = 60

    # LiveKit (backend only). LIVEKIT_URL is the wss:// server address.
    LIVEKIT_URL: str = ""
    LIVEKIT_API_KEY: str = ""
    LIVEKIT_API_SECRET: str = ""
    VIDEO_TOKEN_TTL_SECONDS: int = 900
    VIDEO_JOIN_EARLY_MINUTES: int = 15
    VIDEO_JOIN_LATE_MINUTES: int = 120

    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DATABASE: str = "vehicle_insurance_db"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    model_config = SettingsConfigDict(
        env_file=PROJECT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
