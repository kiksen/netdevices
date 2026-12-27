"""Tests for the NETCONF session, with the scrapli driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from netdevices.exceptions import (
    NetdeviceNotOpenError,
    NetdeviceReplyError,
    NetdeviceRpcError,
)
from netdevices.models.config import DataFormat
from netdevices.sessions.netconf_yang_session import NetconfYangSession

REPLY = (
    '<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">'
    "<data><hostname>r1</hostname></data></rpc-reply>"
)


@pytest.fixture
def driver() -> Iterator[MagicMock]:
    """Replace the scrapli driver class with a mock."""
    with patch("netdevices.sessions.netconf_session.Netconf") as mock:
        conn = mock.return_value
        for name in ("open", "close", "get_config", "get", "edit_config"):
            setattr(conn, f"{name}_async", AsyncMock())
        yield mock


def _session() -> NetconfYangSession:
    """Build a session with dummy credentials."""
    return NetconfYangSession("r1", "user", "secret")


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


def _get_config(driver: MagicMock, reply: str) -> str:
    """Run get_config against a device that answers with the given reply."""
    driver.return_value.get_config_async.return_value = MagicMock(
        failed=False, result=reply
    )
    session = _session()
    asyncio.run(session.open())
    config = asyncio.run(session.get_config())
    assert config.format is DataFormat.XML
    return config.content


def test_get_config_returns_pretty_data(driver: MagicMock) -> None:
    """The <rpc-reply> wrapper is removed and the XML is indented."""
    assert _get_config(driver, REPLY) == (
        '<data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">\n'
        "  <hostname>r1</hostname>\n"
        "</data>\n"
    )


def test_get_config_ignores_device_indentation(driver: MagicMock) -> None:
    """A preformatted reply yields no blank lines and keeps leaf values."""
    reply = REPLY.replace("<data>", "\n  <data>\n    ").replace(
        "<hostname>r1</hostname>", "<hostname>r1</hostname>\n    <banner> </banner>\n"
    )

    assert _get_config(driver, reply).splitlines()[1:-1] == [
        "  <hostname>r1</hostname>",
        "  <banner> </banner>",
    ]


def test_get_config_keeps_prefixes_used_in_values(driver: MagicMock) -> None:
    """Prefix declarations that only values refer to survive."""
    value = '<type xmlns:ianaift="urn:iana">ianaift:ethernetCsmacd</type>'
    reply = REPLY.replace("<hostname>r1</hostname>", value)

    assert value in _get_config(driver, reply)


def test_get_config_without_data_raises(driver: MagicMock) -> None:
    """A reply lacking <data> is an error."""
    reply = '<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"/>'

    with pytest.raises(NetdeviceReplyError, match="no <data>"):
        _get_config(driver, reply)


def test_get_config_passes_the_filter_on(driver: MagicMock) -> None:
    """The subtree filter reaches get-config."""
    driver.return_value.get_config_async.return_value = MagicMock(
        failed=False, result=REPLY
    )
    session = _session()
    asyncio.run(session.open())

    asyncio.run(session.get_config("<native/>"))

    kwargs = driver.return_value.get_config_async.await_args.kwargs
    assert kwargs["filter_"] == "<native/>"


def test_get_returns_pretty_data(driver: MagicMock) -> None:
    """The subtree filter is passed on and the reply is indented."""
    driver.return_value.get_async.return_value = MagicMock(failed=False, result=REPLY)
    session = _session()
    asyncio.run(session.open())

    data = asyncio.run(session.get("<native/>"))

    assert data.splitlines()[1] == "  <hostname>r1</hostname>"
    assert driver.return_value.get_async.await_args.kwargs["filter_"] == "<native/>"


def test_rpc_error_raises(driver: MagicMock) -> None:
    """A failed result is turned into an exception."""
    driver.return_value.edit_config_async.return_value = MagicMock(
        failed=True, rpc_errors="denied"
    )
    session = _session()
    asyncio.run(session.open())

    with pytest.raises(NetdeviceRpcError, match="denied"):
        asyncio.run(session.edit_config("<config/>"))


def test_request_without_open_raises() -> None:
    """Requests need an open session."""
    with pytest.raises(NetdeviceNotOpenError, match="not open"):
        asyncio.run(_session().get("<native/>"))
