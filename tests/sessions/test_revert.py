"""Tests for the revert timer, with the scrapli driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from netdevices.exceptions import NetdeviceRpcError, NetdeviceTimerPendingError
from netdevices.sessions.ssh_cli_session import SshCliSession

STARTED = "Rollback Confirmed Change: Backing up current running config to flash:/b"
NOTHING = "%No Rollback Confirmed Change pending"


@pytest.fixture
def conn() -> Iterator[MagicMock]:
    """Replace the scrapli connection with a mock."""
    with patch("netdevices.sessions.ssh_cli_session.Cli") as cli:
        mock = cli.return_value
        for name in ("open", "send_input", "send_inputs", "enter_mode"):
            setattr(mock, f"{name}_async", AsyncMock())
        mock.send_inputs_async.return_value = MagicMock(failed=False)
        yield mock


def _reply(text: str) -> MagicMock:
    """Build the result of a command the device accepted."""
    return MagicMock(failed=False, result=text)


def _session() -> SshCliSession:
    """Build an open session."""
    session = SshCliSession("r1", "user", "secret")
    asyncio.run(session.open())
    return session


def test_timer_starts_before_the_commands(conn: MagicMock) -> None:
    """The mode is entered with the timer, then the commands follow."""
    conn.send_input_async.side_effect = [_reply(NOTHING), _reply(STARTED)]

    asyncio.run(_session().edit_config_with_revert("hostname a\nend", 5))

    assert [call.args[0] for call in conn.send_input_async.await_args_list] == [
        "show archive config rollback timer",
        "configure terminal revert timer 5",
    ]
    assert conn.send_inputs_async.await_args.args[0] == ["hostname a"]
    conn.enter_mode_async.assert_awaited_once_with("privileged_exec")


def test_without_timer_nothing_is_changed(conn: MagicMock) -> None:
    """A missing confirmation of the timer stops before the commands."""
    conn.send_input_async.side_effect = [
        _reply(NOTHING),
        _reply("%Archive not configured"),
    ]

    with pytest.raises(NetdeviceRpcError, match="Archive"):
        asyncio.run(_session().edit_config_with_revert("hostname a", 5))

    conn.send_inputs_async.assert_not_awaited()
    conn.enter_mode_async.assert_awaited_once_with("privileged_exec")


def test_pending_timer_blocks_the_change(conn: MagicMock) -> None:
    """A waiting change is not extended."""
    conn.send_input_async.return_value = _reply("Timer value: 2 min")

    with pytest.raises(NetdeviceTimerPendingError, match="running"):
        asyncio.run(_session().edit_config_with_revert("hostname a", 5))

    conn.send_input_async.assert_awaited_once()
    conn.send_inputs_async.assert_not_awaited()


@pytest.mark.parametrize("minutes", [0, 121])
def test_timer_out_of_range(conn: MagicMock, minutes: int) -> None:
    """The device accepts 1 to 120 minutes."""
    with pytest.raises(ValueError):
        asyncio.run(_session().edit_config_with_revert("hostname a", minutes))

    conn.send_input_async.assert_not_awaited()


def test_confirm(conn: MagicMock) -> None:
    """An empty answer is a success."""
    conn.send_input_async.return_value = _reply("")

    asyncio.run(_session().confirm_config())

    conn.send_input_async.assert_awaited_once_with(
        "configure confirm", requested_mode="privileged_exec"
    )


def test_confirm_without_timer_raises(conn: MagicMock) -> None:
    """The change is gone already, the caller has to know."""
    conn.send_input_async.return_value = _reply(NOTHING)

    with pytest.raises(NetdeviceRpcError, match="pending"):
        asyncio.run(_session().confirm_config())


def test_revert(conn: MagicMock) -> None:
    """Only a finished rollback counts."""
    conn.send_input_async.return_value = _reply(
        "Total number of passes: 1\nRollback Done"
    )
    asyncio.run(_session().revert_config())

    conn.send_input_async.return_value = _reply(NOTHING)
    with pytest.raises(NetdeviceRpcError, match="pending"):
        asyncio.run(_session().revert_config())
