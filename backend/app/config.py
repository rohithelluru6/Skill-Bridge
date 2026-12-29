import os
from typing import List
from dotenv import load_dotenv

load_dotenv()


def _parse_origins(raw: str) -> List[str]:
    items = [o.strip().rstrip("/") for o in (raw or "").split(",") if o.strip()]
    return items


class Settings:
    PORT: int = int(os.getenv("PORT", "8000"))
    HOST: str = os.getenv("HOST", "0.0.0.0")

    # Environment detection (Render sets RENDER=true, Railway sets RAILWAY_ENVIRONMENT / RAILWAY_PROJECT_ID)
    IS_RENDER: bool = os.getenv("RENDER", "").lower() in ("true", "1", "yes")
    IS_RAILWAY: bool = bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID"))
    ENVIRONMENT: str = os.getenv(
        "ENVIRONMENT",
        "production" if (IS_RENDER or IS_RAILWAY) else "development",
    ).lower()
    IS_PRODUCTION: bool = ENVIRONMENT == "production"

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./skillbridge.db").strip()
    SQLITE_PATH: str = os.getenv(
        "SQLITE_PATH",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skillbridge.db"),
    )
    REQUIRE_POSTGRES: bool = os.getenv(
        "REQUIRE_POSTGRES",
        "true" if IS_PRODUCTION else "false",
    ).lower() in ("true", "1", "yes")

    # CORS — comma-separated list of allowed frontend origins (plus *.vercel.app regex in main.py)
    ALLOWED_ORIGINS: List[str] = _parse_origins(
        os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000",
        )
    )
    ALLOW_VERCEL_PREVIEWS: bool = os.getenv("ALLOW_VERCEL_PREVIEWS", "true").lower() in ("true", "1", "yes")

    # Security
    JWT_SECRET: str = os.getenv("JWT_SECRET", "super_secret_skill_bridge_jwt_key_change_in_production_2026")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "43200"))  # 30 days

    # Accounts. Demo logins use public passwords, so production must opt in.
    SEED_DEMO_ACCOUNTS: bool = os.getenv(
        "SEED_DEMO_ACCOUNTS",
        "false" if IS_PRODUCTION else "true",
    ).lower() in ("true", "1", "yes")
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "").strip().lower()
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "")

    # AI Services
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "gemini").strip().lower()


settings = Settings()
