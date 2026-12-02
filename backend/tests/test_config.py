from alembic.config import Config

from app.core.config import Settings


def test_normalizes_generic_postgresql_urls_to_psycopg() -> None:
    settings = Settings(
        database_url="postgresql://user:password@localhost/school",
        jwt_secret_key="x" * 32,
    )

    assert settings.database_url == "postgresql+psycopg://user:password@localhost/school"


def test_alembic_config_preserves_percent_encoded_url_characters() -> None:
    database_url = "postgresql+psycopg://user:pass%40word@localhost/school"
    config = Config()
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

    assert config.get_main_option("sqlalchemy.url") == database_url


def test_normalizes_postgres_alias_to_psycopg() -> None:
    settings = Settings(
        database_url="postgres://user:password@localhost/school",
        jwt_secret_key="x" * 32,
    )

    assert settings.database_url == "postgresql+psycopg://user:password@localhost/school"
