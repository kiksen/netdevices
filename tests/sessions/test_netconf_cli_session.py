"""Tests for the CLI NETCONF session, with the scrapli driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from scrapli.netconf import ErrorOption

from netdevices.exceptions import NetdeviceReplyError
from netdevices.models.config import ConfigFormat, DeviceConfig
from netdevices.sessions.netconf_cli_session import NetconfCliSession

NS = "urn:ietf:params:xml:ns:netconf:base:1.0"


@pytest.fixture
def conn() -> Iterator[MagicMock]:
    """Replace the scrapli driver with a mock connection."""
    with patch("netdevices.sessions.netconf_session.Netconf") as mock:
        for name in ("open", "get_config", "edit_config"):
            setattr(mock.return_value, f"{name}_async", AsyncMock())
        yield mock.return_value


def _open_session() -> NetconfCliSession:
    """Build an opened session with dummy credentials."""
    session = NetconfCliSession("r1", "user", "secret")
    asyncio.run(session.open())
    return session


def _reply(body: str) -> MagicMock:
    """Build a successful result carrying the given <data> content."""
    xml = f'<rpc-reply xmlns="{NS}"><data>{body}</data></rpc-reply>'
    return MagicMock(failed=False, result=xml)


def test_get_config_returns_cli_text(conn: MagicMock) -> None:
    """The text block is unescaped and returned as CLI config."""
    conn.get_config_async.return_value = _reply(
        "<cli-config-data-block>!\nhostname a&amp;b\n</cli-config-data-block>"
    )

    config = asyncio.run(_open_session().get_config())

    assert config == DeviceConfig(ConfigFormat.CLI, "!\nhostname a&b\n")


def test_get_config_without_block_raises(conn: MagicMock) -> None:
    """A reply lacking the text block is an error."""
    conn.get_config_async.return_value = _reply("")

    with pytest.raises(NetdeviceReplyError, match="cli-config-data-block"):
        asyncio.run(_open_session().get_config())


def test_edit_config_wraps_and_escapes_commands(conn: MagicMock) -> None:
    """Each command becomes an escaped <cmd> element."""
    conn.edit_config_async.return_value = MagicMock(failed=False)

    asyncio.run(_open_session().edit_config(["interface Vlan1", " description <&>"]))

    assert conn.edit_config_async.await_args.kwargs["config"] == (
        "<config><cli-config-data><cmd>interface Vlan1</cmd>"
        "<cmd> description &lt;&amp;&gt;</cmd>"
        "<cmd>end</cmd></cli-config-data></config>"
    )


def test_edit_config_rejects_line_breaks(conn: MagicMock) -> None:
    """Nothing is sent if a command hides a second one."""
    with pytest.raises(ValueError, match="line breaks"):
        asyncio.run(_open_session().edit_config(["hostname a\nreload"]))

    conn.edit_config_async.assert_not_awaited()


@pytest.mark.parametrize(
    ("commands", "expected"),
    [
        (["", "  ", "a", "", "b"], ["a", "", "b", "end"]),
        (["a", "end"], ["a", "end"]),
        (["a", " end ", ""], ["a", "end"]),
        ([" a", "", ""], [" a", "end"]),
        ([], ["end"]),
    ],
)
def test_edit_config_trims_blank_lines_and_appends_end(
    conn: MagicMock, commands: list[str], expected: list[str]
) -> None:
    """Outer blank lines are dropped and the payload ends with one "end"."""
    conn.edit_config_async.return_value = MagicMock(failed=False)

    asyncio.run(_open_session().edit_config(commands))

    lines = "".join(f"<cmd>{line}</cmd>" for line in expected)
    assert conn.edit_config_async.await_args.kwargs["config"] == (
        f"<config><cli-config-data>{lines}</cli-config-data></config>"
    )


@pytest.mark.parametrize(
    ("continue_on_error", "expected"),
    [(False, ErrorOption.UNSET), (True, ErrorOption.CONTINUE_ON_ERROR)],
)
def test_edit_config_sets_error_option(
    conn: MagicMock, continue_on_error: bool, expected: ErrorOption
) -> None:
    """The error option is only sent when asked for."""
    conn.edit_config_async.return_value = MagicMock(failed=False)

    asyncio.run(_open_session().edit_config(["a"], continue_on_error=continue_on_error))

    assert conn.edit_config_async.await_args.kwargs["error_option"] == expected
