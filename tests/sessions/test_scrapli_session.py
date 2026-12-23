"""Tests for the NETCONF session, with the scrapli driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from netdevices.sessions.scrapli_session import ScrapliSession, ScrapliSessionError

REPLY = (
    '<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">'
    "<data><hostname>r1</hostname></data></rpc-reply>"
)


@pytest.fixture
def driver() -> Iterator[MagicMock]:
    """Replace the scrapli driver class with a mock."""
    with patch("netdevices.sessions.scrapli_session.Netconf") as mock:
        conn = mock.return_value
        for name in ("open", "close", "get_config", "get", "edit_config"):
            setattr(conn, f"{name}_async", AsyncMock())
        yield mock


def _session() -> ScrapliSession:
    """Build a session with dummy credentials."""
    return ScrapliSession("r1", "user", "secret")


def test_open_connects_once_and_close_disconnects(driver: MagicMock) -> None:
    """Repeated open calls reuse the connection."""
    session = _session()
    asyncio.run(session.open())
    asyncio.run(session.open())
    asyncio.run(session.close())
    asyncio.run(session.close())

    driver.assert_called_once()
    driver.return_value.open_async.assert_awaited_once()
    driver.return_value.close_async.assert_awaited_once()


def test_get_config_returns_data_element(driver: MagicMock) -> None:
    """The <data> element of the reply is returned."""
    driver.return_value.get_config_async.return_value = MagicMock(
        failed=False, result=REPLY
    )
    session = _session()
    asyncio.run(session.open())

    data = asyncio.run(session.get_config())

    assert data is not None
    assert len(data) == 1


def test_rpc_error_raises(driver: MagicMock) -> None:
    """A failed result is turned into an exception."""
    driver.return_value.edit_config_async.return_value = MagicMock(
        failed=True, rpc_errors="denied"
    )
    session = _session()
    asyncio.run(session.open())

    with pytest.raises(ScrapliSessionError, match="denied"):
        asyncio.run(session.edit_config("<config/>"))


def test_request_without_open_raises() -> None:
    """Requests need an open session."""
    with pytest.raises(ScrapliSessionError, match="not open"):
        asyncio.run(_session().get("<native/>"))
