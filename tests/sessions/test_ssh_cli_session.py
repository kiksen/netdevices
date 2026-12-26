"""Tests for the SSH CLI session, with the scrapli driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from netdevices.exceptions import (
    NetdeviceNotOpenError,
    NetdeviceRpcError,
)
from netdevices.models.config import ConfigFormat, DeviceConfig
from netdevices.sessions.ssh_cli_session import SshCliSession


@pytest.fixture
def conn() -> Iterator[MagicMock]:
    """Replace the scrapli driver with a mock connection."""
    with patch("netdevices.sessions.ssh_cli_session.Cli") as mock:
        for name in ("open", "close", "send_input", "send_inputs", "enter_mode"):
            setattr(mock.return_value, f"{name}_async", AsyncMock())
        mock.return_value.send_inputs_async.return_value = MagicMock(failed=False)
        yield mock.return_value


def _open_session() -> SshCliSession:
    """Build an opened session with dummy credentials."""
    session = SshCliSession("r1", "user", "secret")
    asyncio.run(session.open())
    return session


def test_get_config_returns_cli_text(conn: MagicMock) -> None:
    """The output of show running-config is returned as CLI config."""
    conn.send_input_async.return_value = MagicMock(failed=False, result="hostname a")

    config = asyncio.run(_open_session().get_config())

    assert config == DeviceConfig(ConfigFormat.CLI, "hostname a")
    conn.send_input_async.assert_awaited_once_with("show running-config")


@pytest.mark.parametrize(
    ("commands", "expected"),
    [
        (["", "  ", "a", "", "b"], ["a", "", "b"]),
        (["a", "end"], ["a"]),
        (["a", " end ", ""], ["a"]),
        ([" a", "", ""], [" a"]),
    ],
)
def test_edit_config_sends_commands_and_leaves_config_mode(
    conn: MagicMock, commands: list[str], expected: list[str]
) -> None:
    """Outer blank lines and the final "end" are not sent as commands."""
    asyncio.run(_open_session().edit_config(commands))

    assert conn.send_inputs_async.await_args == call(
        expected, requested_mode="configuration", stop_on_indicated_failure=True
    )
    conn.enter_mode_async.assert_awaited_once_with("privileged_exec")


def test_edit_config_without_commands_sends_nothing(conn: MagicMock) -> None:
    """An empty command list does not touch the device."""
    asyncio.run(_open_session().edit_config(["", "end"]))

    conn.send_inputs_async.assert_not_awaited()


def test_edit_config_rejects_line_breaks(conn: MagicMock) -> None:
    """Nothing is sent if a command hides a second one."""
    with pytest.raises(ValueError, match="line breaks"):
        asyncio.run(_open_session().edit_config(["hostname a\nreload"]))

    conn.send_inputs_async.assert_not_awaited()


def test_rejected_command_raises(conn: MagicMock) -> None:
    """A failure indicator becomes an RPC error after leaving config mode."""
    conn.send_inputs_async.return_value = MagicMock(
        failed=True, result="% Invalid input detected"
    )

    with pytest.raises(NetdeviceRpcError, match="Invalid input"):
        asyncio.run(_open_session().edit_config(["foo"]))

    conn.enter_mode_async.assert_awaited_once_with("privileged_exec")


def test_continue_on_error_sends_all_and_logs(
    conn: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """Rejected commands neither stop the others nor raise."""
    conn.send_inputs_async.return_value = MagicMock(
        failed=True, result="% Invalid input detected"
    )

    asyncio.run(_open_session().edit_config(["foo", "a"], continue_on_error=True))

    assert (
        conn.send_inputs_async.await_args.kwargs["stop_on_indicated_failure"] is False
    )
    assert "Invalid input" in caplog.text


@pytest.mark.parametrize(("kwargs", "seconds"), [({}, 30), ({"timeout": 90}, 90)])
def test_open_sets_timeout(kwargs: dict[str, int], seconds: int) -> None:
    """The timeout reaches the scrapli session options."""
    with patch("netdevices.sessions.ssh_cli_session.Cli") as cli:
        cli.return_value.open_async = AsyncMock()

        asyncio.run(SshCliSession("r1", "user", "secret", **kwargs).open())

    options = cli.call_args.kwargs["session_options"]
    assert options.operation_timeout_s == seconds


def test_request_without_open_session_raises(conn: MagicMock) -> None:
    """A closed session cannot be used."""
    with pytest.raises(NetdeviceNotOpenError):
        asyncio.run(SshCliSession("r1", "user", "secret").get_config())
