"""Tests for the Cisco IOS adapter, with the sessions mocked out."""

import asyncio
from unittest.mock import MagicMock

import pytest

from netdevices.models.config import (
    ConfigFormat,
    DeviceConfig,
    EditMode,
    InterfaceConfig,
)
from netdevices.platforms.ios import CiscoIOS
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


RUNNING = """interface Gi1/0/1
 description a
 shutdown
!
interface Gi1/0/10
 description b
!
"""
RESET = ["default interface Gi1/0/1", "interface Gi1/0/1"]


@pytest.mark.parametrize(
    ("name", "content", "mode", "expected"),
    [
        ("Gi1/0/1", "shutdown", EditMode.MERGE, []),
        ("Gi1/0/1", " description a\n\nshutdown\nend", EditMode.MERGE, []),
        (
            "Gi1/0/1",
            "shutdown\ndescription b",
            EditMode.MERGE,
            ["interface Gi1/0/1", "shutdown", "description b"],
        ),
        ("Gi1/0/2", "shutdown", EditMode.MERGE, ["interface Gi1/0/2", "shutdown"]),
        ("Gi1/0/1", "shutdown\ndescription a", EditMode.REPLACE, []),
        ("Gi1/0/1", "shutdown", EditMode.REPLACE, [*RESET, "shutdown"]),
    ],
)
def test_edit_interface_sends_only_if_needed(
    name: str, content: str, mode: EditMode, expected: list[str]
) -> None:
    """Nothing is sent if the interface already is as wanted."""
    session = MagicMock(spec=NetconfCliSession)
    session.get_config.return_value = DeviceConfig(ConfigFormat.CLI, RUNNING)
    interface = InterfaceConfig(name, content, mode=mode)

    sent = asyncio.run(CiscoIOS(session).edit_interface(interface))

    assert sent == expected
    if expected:
        session.edit_config.assert_awaited_once_with("\n".join(expected))
    else:
        session.edit_config.assert_not_awaited()


def test_edit_interface_rejects_xml() -> None:
    """XML is refused before the device is contacted."""
    session = MagicMock(spec=NetconfCliSession)
    interface = InterfaceConfig("Gi1/0/1", "<config/>", ConfigFormat.XML)

    with pytest.raises(ValueError, match="CLI"):
        asyncio.run(CiscoIOS(session).edit_interface(interface))

    session.get_config.assert_not_awaited()
