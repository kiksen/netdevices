"""Tests for ping, with the scrapli driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from netdevices.exceptions import NetdeviceReplyError, NetdeviceRpcError
from netdevices.platforms.ios import CiscoIOS
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.netconf_yang_session import NetconfYangSession
from netdevices.sessions.ssh_cli_session import SshCliSession


@pytest.fixture
def conn() -> Iterator[MagicMock]:
    """Replace the scrapli driver with a mock connection."""
    with patch("netdevices.sessions.ssh_cli_session.Cli") as mock:
        mock.return_value.open_async = AsyncMock()
        mock.return_value.send_input_async = AsyncMock(
            return_value=MagicMock(failed=False, result="!!!!!")
        )
        yield mock.return_value


def _ping(ip: str, source: str | None = None, count: int = 5) -> str:
    """Ping through the device object."""

    async def run() -> str:
        """Open and ping."""
        device = CiscoIOS(SshCliSession("r1", "user", "secret"))
        await device.open()
        return await device.ping(ip, source, count)

    return asyncio.run(run())


@pytest.mark.parametrize(
    ("ip", "source", "command"),
    [
        ("192.0.2.1", None, "ping 192.0.2.1 repeat 5"),
        ("192.0.2.1", "Gi1/0/5.10", "ping 192.0.2.1 repeat 5 source Gi1/0/5.10"),
        (
            "2001:db8::1",
            "Port-channel1",
            "ping ipv6 2001:db8::1 repeat 5 source Port-channel1",
        ),
    ],
)
def test_command(conn: MagicMock, ip: str, source: str | None, command: str) -> None:
    """The command is built from checked parts."""
    assert _ping(ip, source) == "!!!!!"
    conn.send_input_async.assert_awaited_once_with(
        command, requested_mode="privileged_exec"
    )


@pytest.mark.parametrize(
    ("ip", "source", "count"),
    [
        ("router", None, 5),
        ("fe80::1%a b", None, 5),
        ("192.0.2.1", "Vlan1 timeout 100", 5),
        ("192.0.2.1", "Vlan1\nreload", 5),
        ("192.0.2.1", None, 0),
    ],
)
def test_rejects_bad_input(
    conn: MagicMock, ip: str, source: str | None, count: int
) -> None:
    """Nothing is sent to the device."""
    with pytest.raises(ValueError):
        _ping(ip, source, count)

    conn.send_input_async.assert_not_awaited()


def _reply(*responses: str) -> MagicMock:
    """Build the reply of the legacy agent to a ping."""
    items = "".join(f"<item><response>{text}</response></item>" for text in responses)
    return MagicMock(
        failed=False,
        result=f"<data><cli-oper-data-block>{items}</cli-oper-data-block></data>",
    )


@pytest.fixture
def netconf() -> Iterator[MagicMock]:
    """Replace the scrapli NETCONF driver with a mock connection."""
    with patch("netdevices.sessions.netconf_session.Netconf") as mock:
        mock.return_value.open_async = AsyncMock()
        mock.return_value.raw_rpc_async = AsyncMock(return_value=_reply("\n!!!!!"))
        yield mock.return_value


def _netconf_ping(ip: str, source: str | None = None) -> str:
    """Ping through a NETCONF-CLI device."""

    async def run() -> str:
        """Open and ping."""
        device = CiscoIOS(NetconfCliSession("r1", "user", "secret"))
        await device.open()
        return await device.ping(ip, source)

    return asyncio.run(run())


def test_netconf_ping_uses_exec(netconf: MagicMock) -> None:
    """The command is sent as <exec> and its output returned."""
    assert _netconf_ping("192.0.2.1", "Vlan1") == "!!!!!"
    payload = netconf.raw_rpc_async.await_args.kwargs["payload"]
    assert "<exec>ping 192.0.2.1 repeat 5 source Vlan1</exec>" in payload


def test_netconf_ping_rejects_bad_input(netconf: MagicMock) -> None:
    """Nothing is sent to the device."""
    with pytest.raises(ValueError):
        _netconf_ping("192.0.2.1", "Vlan1\nreload")

    netconf.raw_rpc_async.assert_not_awaited()


@pytest.mark.parametrize(
    ("responses", "error"),
    [
        (("% Invalid input detected",), NetdeviceRpcError),
        ((), NetdeviceReplyError),
        (("",), NetdeviceReplyError),
    ],
)
def test_netconf_ping_errors(
    netconf: MagicMock, responses: tuple[str, ...], error: type[Exception]
) -> None:
    """A rejected command and a missing or empty answer raise."""
    netconf.raw_rpc_async.return_value = _reply(*responses)

    with pytest.raises(error):
        _netconf_ping("192.0.2.1")


def test_netconf_yang_platform_cannot_ping() -> None:
    """NETCONF-YANG has no ping."""
    device = CiscoIOS(NetconfYangSession("r1", "user", "secret"))

    with pytest.raises(NotImplementedError):
        asyncio.run(device.ping("192.0.2.1"))


def test_netconf_platform_has_no_revert_timer() -> None:
    """A guarded change needs the command line."""
    device = CiscoIOS(NetconfCliSession("r1", "user", "secret"))

    with pytest.raises(NotImplementedError):
        asyncio.run(device.apply_confirmed("hostname r1"))
