"""Tests for the translation of scrapli errors, with the driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from scrapli.exceptions import OperationException, TimeoutException

from netdevices.exceptions import (
    NetdeviceAuthenticationError,
    NetdeviceConnectionError,
    NetdeviceError,
    NetdeviceReplyError,
    NetdeviceTimeoutError,
)
from netdevices.sessions.netconf_yang_session import NetconfYangSession


@pytest.fixture
def conn() -> Iterator[MagicMock]:
    """Replace the scrapli driver with a mock connection."""
    with patch("netdevices.sessions.netconf_session.Netconf") as mock:
        for name in ("open", "close", "get_config"):
            setattr(mock.return_value, f"{name}_async", AsyncMock())
        yield mock.return_value


def _session() -> NetconfYangSession:
    """Build a session with dummy credentials."""
    return NetconfYangSession("r1", "user", "secret")


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            OperationException(
                "TimeoutExceeded: session.Session authenticate: "
                "operation timeout exceeded"
            ),
            NetdeviceTimeoutError,
        ),
        (TimeoutException("too slow"), NetdeviceTimeoutError),
        (
            OperationException("Password authentication failed"),
            NetdeviceAuthenticationError,
        ),
        (OperationException("ConnectionRefused"), NetdeviceConnectionError),
    ],
)
def test_open_translates_errors(
    conn: MagicMock, error: Exception, expected: type[NetdeviceError]
) -> None:
    """Each scrapli error becomes the matching netdevices error."""
    conn.open_async.side_effect = error

    with pytest.raises(expected, match="connect on r1 failed") as info:
        asyncio.run(_session().open())

    assert type(info.value) is expected
    assert info.value.__cause__ is error


def test_rpc_timeout_is_translated(conn: MagicMock) -> None:
    """Errors during a request are translated as well."""
    conn.get_config_async.side_effect = TimeoutException("too slow")
    session = _session()
    asyncio.run(session.open())

    with pytest.raises(NetdeviceTimeoutError, match="get-config on r1"):
        asyncio.run(session.get_config())


def test_invalid_xml_raises_reply_error(conn: MagicMock) -> None:
    """A garbled reply is reported as unusable."""
    conn.get_config_async.return_value = MagicMock(failed=False, result="<oops")
    session = _session()
    asyncio.run(session.open())

    with pytest.raises(NetdeviceReplyError, match="not valid XML"):
        asyncio.run(session.get_config())


def test_close_only_logs_errors(
    conn: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """A failing close does not raise."""
    conn.close_async.side_effect = OperationException("EOF")
    session = _session()
    asyncio.run(session.open())

    asyncio.run(session.close())

    assert "closing the session to r1 failed" in caplog.text
