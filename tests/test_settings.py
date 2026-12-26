"""Tests for the settings, without reading the real .env file."""

from pathlib import Path

import pytest

from netdevices.settings import Settings


def test_settings_come_from_env_file_and_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The environment wins over .env and the password is not printed."""
    monkeypatch.chdir(tmp_path)
    for key in ("HOST", "USERNAME", "PASSWORD"):
        monkeypatch.delenv(f"NETDEVICE_{key}", raising=False)
    (tmp_path / ".env").write_text(
        "NETDEVICE_HOST=a\nNETDEVICE_USERNAME=b\nNETDEVICE_PASSWORD='x#y'\n"
    )
    monkeypatch.setenv("NETDEVICE_HOST", "c")

    settings = Settings()

    assert (settings.host, settings.username) == ("c", "b")
    assert settings.password.get_secret_value() == "x#y"
    assert "x#y" not in repr(settings)
