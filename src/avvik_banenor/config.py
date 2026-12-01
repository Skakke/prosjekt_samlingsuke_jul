from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"


class Settings(BaseSettings):
    """Reads from environment variables and the project's .env file."""

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    postgres_db: str = "railtrack"
    postgres_user: str = "railtrack"
    postgres_password: str = "railtrack"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Signs the session cookie. MUST be set to a long random value outside development.
    secret_key: str = "dev-secret-change-me"
    # Set to true when served over HTTPS, so the session cookie is only sent encrypted.
    session_https_only: bool = False

    # Uploaded images (vedlegg). Not under static/: served only to logged-in users.
    upload_dir: Path = PROJECT_ROOT / "uploads"
    max_upload_mb: int = 10

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
