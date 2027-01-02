"""Tests for show commands, with the scrapli drivers mocked out."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from netdevices.models.config import DataFormat
from netdevices.models.show import ShowResult
from netdevices.sessions.common import build_show_command, show_result
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.ssh_cli_session import SshCliSession

BRIEF = """Interface              IP-Address      OK? Method Status                Protocol
Vlan1                  unassigned      YES NVRAM  up                    down"""


@pytest.mark.parametrize("given", ["version", "show version", "sh  version"])
def test_show_is_added_only_if_missing(given: str) -> None:
    """Every spelling ends up as the full command."""
    assert build_show_command(given) == "show version"


@pytest.mark.parametrize("given", ["", "show", "version\nreload"])
def test_unusable_commands_are_refused(given: str) -> None:
    """Empty commands and hidden second lines are errors."""
    with pytest.raises(ValueError):
        build_show_command(given)


def test_json_output_is_parsed() -> None:
    """A known command is turned into a list of rows."""
    result = show_result("show ip interface brief", BRIEF, DataFormat.JSON)

    assert result.format is DataFormat.JSON
    assert json.loads(result.data)[0]["interface"] == "Vlan1"


def test_json_without_template_stays_cli() -> None:
    """The text is kept if nothing can parse it."""
    result = show_result("show blubb", "text", DataFormat.JSON)

    assert result == ShowResult("text", DataFormat.CLI, failed=False)


def test_netconf_asks_for_all_commands_at_once() -> None:
    """One RPC carries every command and each gets its own result."""
    reply = (
        '<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><data>'
        "<cli-oper-data-block><item><show>clock</show><response>\n12:00</response>"
        "</item><item><show>blubb</show><response>\n      ^\n"
        "% Invalid input detected</response></item></cli-oper-data-block>"
        "</data></rpc-reply>"
    )
    with patch("netdevices.sessions.netconf_session.Netconf") as netconf:
        conn = netconf.return_value
        conn.open_async = AsyncMock()
        conn.raw_rpc_async = AsyncMock(
            return_value=MagicMock(failed=False, result=reply)
        )
        session = NetconfCliSession("r1", "user", "secret")
        asyncio.run(session.open())
        results = asyncio.run(session.show(["clock", "show blubb"]))

    payload = conn.raw_rpc_async.await_args.kwargs["payload"]
    assert "<show>clock</show><show>blubb</show>" in payload
    assert results["show clock"] == ShowResult("12:00", DataFormat.CLI, failed=False)
    assert results["show blubb"].failed


def test_netconf_item_without_response_is_empty() -> None:
    """A command that printed nothing keeps its place with an empty output."""
    reply = (
        '<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><data>'
        "<cli-oper-data-block><item><show>rep topology</show></item>"
        "<item><show>cdp neighbors detail</show>"
        "<response>\nTotal cdp entries displayed : 0</response></item>"
        "</cli-oper-data-block></data></rpc-reply>"
    )
    with patch("netdevices.sessions.netconf_session.Netconf") as netconf:
        conn = netconf.return_value
        conn.open_async = AsyncMock()
        conn.raw_rpc_async = AsyncMock(
            return_value=MagicMock(failed=False, result=reply)
        )
        session = NetconfCliSession("r1", "user", "secret")
        asyncio.run(session.open())
        results = asyncio.run(session.show(["rep topology", "cdp neighbors detail"]))

    assert results["show rep topology"] == ShowResult("", DataFormat.CLI, failed=False)
    assert results["show cdp neighbors detail"].data == (
        "Total cdp entries displayed : 0"
    )


def test_ssh_sends_one_command_after_the_other() -> None:
    """Every command is sent with its "show" in the privileged mode."""
    with patch("netdevices.sessions.ssh_cli_session.Cli") as cli:
        conn = cli.return_value
        conn.open_async = AsyncMock()
        conn.send_input_async = AsyncMock(return_value=MagicMock(result="12:00"))
        session = SshCliSession("r1", "user", "secret")
        asyncio.run(session.open())
        results = asyncio.run(session.show(["clock"]))

    conn.send_input_async.assert_awaited_once_with(
        "show clock", requested_mode="privileged_exec"
    )
    assert results == {"show clock": ShowResult("12:00", DataFormat.CLI, failed=False)}


def test_json_stays_cli_if_the_template_fails() -> None:
    """The running-config template rejects the output of a single interface."""
    text = "Building configuration...\n!\ninterface GigabitEthernet1/0/5\nend"
    command = "show running-config interface Gi1/0/5"

    result = show_result(command, text, DataFormat.JSON)

    assert result == ShowResult(text, DataFormat.CLI, failed=False)
