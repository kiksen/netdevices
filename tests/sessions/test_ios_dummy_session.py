"""Tests for the async IOS dummy session."""

import asyncio

from netdevices.models.config import ConfigFormat, DeviceConfig
from netdevices.sessions.ios_dummy_session import IosDummySession


def test_dummy_session_can_be_awaited() -> None:
    """All operations are coroutines and return the dummy data."""

    async def run() -> tuple[DeviceConfig, str]:
        session = IosDummySession(host="r1")
        await session.open()
        config = await session.get_config()
        data = await session.get("<native/>")
        await session.edit_config("<config/>")
        await session.close()
        return config, data

    config, data = asyncio.run(run())

    assert config.format is ConfigFormat.CLI
    assert "dummy config" in config.content
    assert "dummy config" in data
