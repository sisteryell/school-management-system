from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_frontend_origins(self) -> list[str]:
        origins = {self.frontend_url.rstrip("/")}
        if self.environment == "development":
            origins.update({"http://localhost:3000", "http://127.0.0.1:3000"})
        return sorted(origins)

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    environment: str = "development"
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/school_management"
    )
    frontend_url: str = "http://localhost:3000"
    jwt_secret_key: str = Field(min_length=32)
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    sentry_dsn: str = ""


settings = Settings()
