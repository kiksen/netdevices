"""Tests for saving the configuration, with the scrapli drivers mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from scrapli.netconf import DatastoreType

from netdevices.exceptions import NetdeviceRpcError
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.netconf_yang_session import NetconfYangSession
from netdevices.sessions.ssh_cli_session import SshCliSession


@pytest.fixture
def netconf() -> Iterator[MagicMock]:
    """Replace the scrapli NETCONF connection with a mock."""
    with patch("netdevices.sessions.netconf_session.Netconf") as mock:
        conn = mock.return_value
        conn.open_async = AsyncMock()
        conn.raw_rpc_async = AsyncMock()
        conn.copy_config_async = AsyncMock()
        yield conn


@pytest.fixture
def sleep() -> Iterator[AsyncMock]:
    """Skip the waiting between two attempts."""
    with patch("asyncio.sleep") as mock:
        yield mock


def _reply(errors: str = "") -> MagicMock:
    """Build a NETCONF result, failed if there are errors."""
    return MagicMock(failed=bool(errors), rpc_errors=errors)


def _save(session: NetconfCliSession | NetconfYangSession | SshCliSession) -> None:
    """Open the session and save."""

    async def run() -> None:
        await session.open()
        await session.write_mem()

    asyncio.run(run())


def test_netconf_cli_copies_running_to_startup(netconf: MagicMock) -> None:
    """The legacy agent is asked for a copy-config."""
    netconf.copy_config_async.return_value = _reply()

    _save(NetconfCliSession("r1", "user", "secret"))

    netconf.copy_config_async.assert_awaited_once_with(
        source=DatastoreType.RUNNING, target=DatastoreType.STARTUP
    )


def test_yang_sends_save_config(netconf: MagicMock) -> None:
    """The RPC of cisco-ia is sent once."""
    netconf.raw_rpc_async.return_value = _reply()

    _save(NetconfYangSession("r1", "user", "secret"))

    payload = netconf.raw_rpc_async.await_args.kwargs["payload"]
    assert payload.startswith("<save-config ")


def test_yang_waits_for_a_locked_datastore(
    netconf: MagicMock, sleep: AsyncMock
) -> None:
    """A lock is tried again."""
    netconf.raw_rpc_async.side_effect = [_reply("locked"), _reply()]

    _save(NetconfYangSession("r1", "user", "secret"))

    assert netconf.raw_rpc_async.await_count == 2
    sleep.assert_awaited_once()


@pytest.mark.parametrize(("error", "attempts"), [("locked", 5), ("denied", 1)])
def test_yang_gives_up(
    netconf: MagicMock, sleep: AsyncMock, error: str, attempts: int
) -> None:
    """A lasting lock and any other error raise."""
    netconf.raw_rpc_async.return_value = _reply(error)

    with pytest.raises(NetdeviceRpcError, match=error):
        _save(NetconfYangSession("r1", "user", "secret"))

    assert netconf.raw_rpc_async.await_count == attempts


@pytest.mark.parametrize(
    ("output", "saved"),
    [("Building configuration...\n[OK]", True), ("startup-config open failed", False)],
)
def test_ssh_demands_the_success_message(output: str, saved: bool) -> None:
    """Without [OK] the configuration counts as not saved."""
    with patch("netdevices.sessions.ssh_cli_session.Cli") as cli:
        conn = cli.return_value
        conn.open_async = AsyncMock()
        conn.send_input_async = AsyncMock(
            return_value=MagicMock(failed=False, result=output)
        )
        session = SshCliSession("r1", "user", "secret")
        if saved:
            _save(session)
        else:
            with pytest.raises(NetdeviceRpcError, match="saving"):
                _save(session)

    conn.send_input_async.assert_awaited_once_with(
        "write memory", requested_mode="privileged_exec"
    )
