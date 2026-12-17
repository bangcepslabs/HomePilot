import pytest
from homepilot.core.config import Settings
from pydantic import ValidationError


def test_default_server_binding_stays_localhost() -> None:
    settings = Settings(_env_file=None)

    assert settings.bind_host == "127.0.0.1"
    assert settings.port == 8093


def test_non_loopback_binding_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, bind_host="0.0.0.0")


def test_collection_mode_rejects_unknown_values() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, collection_mode="SILENT_HOST")
