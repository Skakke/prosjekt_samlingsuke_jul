from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"


class Settings(BaseSettings):
    """Leses fra miljøvariabler og prosjektets .env-fil."""

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    postgres_db: str = "railtrack"
    postgres_user: str = "railtrack"
    postgres_password: str = "railtrack"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Signerer sesjonscookien. MÅ settes til en lang tilfeldig verdi utenfor utvikling.
    secret_key: str = "dev-secret-change-me"
    # Sett til true når appen kjører over HTTPS, så sesjonscookien bare sendes kryptert.
    session_https_only: bool = False

    # Opplastede bilder (vedlegg). Ikke under static/: vises bare for innloggede brukere.
    upload_dir: Path = PROJECT_ROOT / "uploads"
    max_upload_mb: int = 10

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
