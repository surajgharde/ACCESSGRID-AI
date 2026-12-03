"""Test database selection must fail before migrations or fixtures can write."""
import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_test_mode_selects_test_database() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url="postgresql+asyncpg://user:password@localhost/application",
        test_database_url="postgresql+asyncpg://user:password@localhost/isolated_test",
    )
    assert settings.database_url.endswith("/isolated_test")


@pytest.mark.parametrize("dsn", [
    "postgresql+asyncpg://user:password@localhost/application",
    "postgresql+asyncpg://user:password@localhost/postgres",
    "sqlite:///application_test",
])
def test_test_mode_rejects_non_test_database(dsn: str) -> None:
    with pytest.raises(ValidationError, match="dedicated PostgreSQL"):
        Settings(_env_file=None, environment="test", test_database_url=dsn)
