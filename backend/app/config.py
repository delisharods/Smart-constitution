from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import Field, AliasChoices
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env is expected in the project root (the folder that contains the "app" folder).
# If your .env lives somewhere else, change this path.
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

# Load into os.environ too, so os.getenv("GROQ_API_KEY") works anywhere.
load_dotenv(ENV_PATH)


class Settings(BaseSettings):
    # MongoDB: accepts either MONGODB_URL or MONGO_URI in .env
    mongodb_url: str = Field(
        validation_alias=AliasChoices("MONGODB_URL", "MONGO_URI")
    )
    mongodb_db: str = "game_of_law"

    # AI
    groq_api_key: Optional[str] = None
    ai_api_key: Optional[str] = None

    # Auth (no default on purpose: the app refuses to start without it)
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Backwards compatibility: if crud.py/admin.py use settings.database_name,
    # it now always points to the same DB as mongodb_db.
    @property
    def database_name(self) -> str:
        return self.mongodb_db

    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH),
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()