import pytest
from homepilot.core.config import Settings
from pydantic import ValidationError


def test_default_server_binding_stays_localhost() -> None:
    settings = Settings(_env_file=None)

    assert settings.bind_host == "127.0.0.1"
    assert settings.port == 8094
    assert settings.history_retention_days == 7
    assert settings.aggregate_5m_retention_days == 30
    assert settings.aggregate_1h_retention_days == 365
    assert settings.aggregate_1d_retention_days == 1095
    assert settings.database_size_warning_bytes == 1_073_741_824
    assert settings.database_size_critical_bytes == 2_147_483_648


def test_database_critical_threshold_must_exceed_warning_threshold() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_size_warning_bytes=2_147_483_648,
            database_size_critical_bytes=1_073_741_824,
        )


def test_non_loopback_binding_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, bind_host="0.0.0.0")


def test_collection_mode_rejects_unknown_values() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, collection_mode="SILENT_HOST")


def test_docker_collector_url_is_fixed_to_private_compose_service() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, docker_collector_url="http://docker-collector:8765/")
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="development",
            docker_collector_url="http://127.0.0.1:2375",
            docker_collector_token="t" * 40,
        )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, docker_collector_url="http://docker-collector:8765")
    enabled = Settings(
        _env_file=None,
        docker_collector_url="http://docker-collector:8765",
        docker_collector_token="t" * 40,
    )
    assert enabled.docker_collector_url == "http://docker-collector:8765"


def test_collector_loopback_url_is_only_allowed_for_test_environment() -> None:
    test_settings = Settings(
        _env_file=None,
        environment="test",
        docker_collector_url="http://127.0.0.1:19042",
        docker_collector_token="t" * 40,
    )
    assert test_settings.docker_collector_url == "http://127.0.0.1:19042"
    for invalid_url in (
        "http://127.0.0.1:19042/path",
        "http://127.0.0.1:70000",
        "http://localhost:19042",
    ):
        with pytest.raises(ValidationError):
            Settings(
                _env_file=None,
                environment="test",
                docker_collector_url=invalid_url,
                docker_collector_token="t" * 40,
            )
