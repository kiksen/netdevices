"""Tests for the Cisco IOS adapter, with the sessions mocked out."""

import asyncio
from unittest.mock import MagicMock

import pytest

from netdevices.models.config import EditMode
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


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (EditMode.MERGE, "interface Gi1/0/1\n description a\n shutdown"),
        (
            EditMode.REPLACE,
            "default interface Gi1/0/1\ninterface Gi1/0/1\n description a\n shutdown",
        ),
    ],
)
def test_edit_interface_builds_commands(mode: EditMode, expected: str) -> None:
    """Replace resets the interface before it is configured."""
    session = MagicMock(spec=NetconfCliSession)

    asyncio.run(
        CiscoIOS(session).edit_interface("Gi1/0/1", " description a\n shutdown", mode)
    )

    session.edit_config.assert_awaited_once_with(expected)
