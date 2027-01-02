"""Tests for the Cisco IOS adapter, with the sessions mocked out."""

import asyncio
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from netdevices.exceptions import NetdeviceRpcError
from netdevices.models.config import (
    DataFormat,
    EditMode,
    InterfaceConfig,
)
from netdevices.models.show import ShowResult
from netdevices.platforms.ios import CiscoIOS
from netdevices.ports.session import ConfigSession
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.ssh_cli_session import SshCliSession


@pytest.mark.parametrize("session_type", [NetconfCliSession, SshCliSession])
@pytest.mark.parametrize("continue_on_error", [False, True])
def test_edit_config_passes_continue_on_error(
    session_type: type[NetconfCliSession | SshCliSession], continue_on_error: bool
) -> None:
    """Both sessions receive the option."""
    session = MagicMock(spec=session_type)

    asyncio.run(CiscoIOS(session).edit_config("a", continue_on_error=continue_on_error))

    session.edit_config.assert_awaited_once_with(
        "a", continue_on_error=continue_on_error
    )


SHOWN = """Building configuration...

Current configuration : 60 bytes
!
interface GigabitEthernet1/0/1
 description a
 shutdown
end"""
MISSING = "      ^\n% Invalid input detected at '^' marker."
RESET = ["default interface Gi1/0/1", "interface Gi1/0/1"]


def _session_showing(data: str, failed: bool = False) -> MagicMock:
    """Build a session whose show command answers with data."""
    session = MagicMock(spec=NetconfCliSession)
    session.show.return_value = {"show x": ShowResult(data, DataFormat.CLI, failed)}
    return session


@pytest.mark.parametrize(
    ("content", "mode", "expected"),
    [
        ("shutdown", EditMode.MERGE, []),
        (" description a\n\nshutdown\nend", EditMode.MERGE, []),
        (
            "shutdown\ndescription b",
            EditMode.MERGE,
            ["interface Gi1/0/1", "shutdown", "description b"],
        ),
        (
            "\n    shutdown  \n    description b\n    ",
            EditMode.MERGE,
            ["interface Gi1/0/1", "shutdown", "description b"],
        ),
        ("shutdown\ndescription a", EditMode.REPLACE, []),
        ("shutdown", EditMode.REPLACE, [*RESET, "shutdown"]),
    ],
)
def test_edit_interface_sends_only_if_needed(
    content: str, mode: EditMode, expected: list[str]
) -> None:
    """Nothing is sent if the interface already is as wanted."""
    session = _session_showing(SHOWN)
    interface = InterfaceConfig("Gi1/0/1", content, mode=mode)

    sent = asyncio.run(CiscoIOS(session).edit_interface(interface))

    assert sent == expected
    session.show.assert_awaited_once_with(["running-config interface Gi1/0/1"])
    if expected:
        session.edit_config.assert_awaited_once_with("\n".join(expected))
    else:
        session.edit_config.assert_not_awaited()


@pytest.mark.parametrize("mode", list(EditMode))
def test_edit_interface_creates_a_missing_one(mode: EditMode) -> None:
    """A new interface is not reset first."""
    session = _session_showing(MISSING, failed=True)
    interface = InterfaceConfig("Loopback9", "shutdown", mode=mode)

    sent = asyncio.run(CiscoIOS(session).edit_interface(interface))

    assert sent == ["interface Loopback9", "shutdown"]


def test_edit_interface_stops_if_reading_is_refused() -> None:
    """Another error must not turn a replace into a merge."""
    session = _session_showing("Command authorization failed", failed=True)
    interface = InterfaceConfig("Gi1/0/1", "shutdown", mode=EditMode.REPLACE)

    with pytest.raises(NetdeviceRpcError):
        asyncio.run(CiscoIOS(session).edit_interface(interface))

    session.edit_config.assert_not_awaited()


def test_edit_interface_rejects_xml() -> None:
    """XML is refused before the device is contacted."""
    session = MagicMock(spec=NetconfCliSession)
    interface = InterfaceConfig("Gi1/0/1", "<config/>", DataFormat.XML)

    with pytest.raises(ValueError, match="CLI"):
        asyncio.run(CiscoIOS(session).edit_interface(interface))

    session.show.assert_not_awaited()


@pytest.mark.parametrize(
    ("block", "content"),
    [
        (" description a\n shutdown", "description a\nshutdown"),
        (
            " vrrp 1\n  address-family ipv4\n shutdown",
            "vrrp 1\n address-family ipv4\nshutdown",
        ),
        ("", ""),
    ],
)
def test_get_interface_returns_the_block(block: str, content: str) -> None:
    """Full name, device order and nested indentation are kept."""
    lines = ["!", "interface GigabitEthernet1/0/1", *block.splitlines(), "end"]
    session = _session_showing("\n".join(lines))

    found = asyncio.run(CiscoIOS(session).get_interface("Gi1/0/1"))

    assert found == InterfaceConfig("GigabitEthernet1/0/1", content)


def test_get_interface_of_a_missing_one() -> None:
    """An unknown interface is not an error."""
    session = _session_showing(MISSING, failed=True)

    assert asyncio.run(CiscoIOS(session).get_interface("Loopback9")) is None


@pytest.mark.parametrize("mode", list(EditMode))
def test_edit_interface_accepts_what_get_interface_returns(mode: EditMode) -> None:
    """Writing back an unchanged interface sends nothing."""
    device = CiscoIOS(_session_showing(SHOWN))
    found = asyncio.run(device.get_interface("Gi1/0/1"))
    assert found is not None

    sent = asyncio.run(device.edit_interface(replace(found, mode=mode)))

    assert sent == []


def test_write_mem_is_left_to_the_session() -> None:
    """The adapter only hands the request through."""
    session = MagicMock(spec=ConfigSession)

    asyncio.run(CiscoIOS(session).write_mem())

    session.write_mem.assert_awaited_once_with()


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("get_revert_timer_status", ()),
        ("edit_config_with_revert", ("hostname a", 5)),
        ("confirm_config", ()),
        ("revert_config", ()),
    ],
)
def test_revert_steps_are_left_to_the_session(
    method: str, args: tuple[object, ...]
) -> None:
    """The adapter only hands the request through."""
    session = MagicMock(spec=ConfigSession)

    asyncio.run(getattr(CiscoIOS(session), method)(*args))

    getattr(session, method).assert_awaited_once_with(*args)


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("get_revert_timer_status", ()),
        ("edit_config_with_revert", ("hostname a", 5)),
        ("confirm_config", ()),
        ("revert_config", ()),
    ],
)
def test_netconf_has_no_revert_steps(method: str, args: tuple[object, ...]) -> None:
    """The single steps need the command line."""
    device = CiscoIOS(NetconfCliSession("r1", "user", "secret"))

    with pytest.raises(NotImplementedError):
        asyncio.run(getattr(device, method)(*args))
