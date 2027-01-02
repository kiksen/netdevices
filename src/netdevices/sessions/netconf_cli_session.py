"""NETCONF session for Cisco's legacy CLI-over-NETCONF agent (netconf ssh)."""

from collections.abc import Sequence
from xml.dom import minidom
from xml.parsers.expat import ExpatError
from xml.sax.saxutils import escape

from scrapli.netconf import DatastoreType, ErrorOption

from ..exceptions import NetdeviceReplyError, NetdeviceRpcError
from ..models.config import DataFormat, DeviceConfig
from ..models.show import ShowResult
from .common import (
    build_ping_command,
    build_show_command,
    check_for_cli_or_json_output,
    is_rejected,
    show_result,
    strip_commands,
    translate_errors,
)
from .netconf_session import NC_NS, BaseNetconfSession


def _cli_text(reply: str) -> str:
    """Return the CLI text of a <cli-config-data-block> reply."""
    try:
        document = minidom.parseString(reply)
    except ExpatError as err:
        raise NetdeviceReplyError(f"reply is not valid XML: {err}") from err
    blocks = document.getElementsByTagNameNS(NC_NS, "cli-config-data-block")
    if not blocks:
        raise NetdeviceReplyError("reply contains no <cli-config-data-block>")
    return "".join(
        node.data for node in blocks[0].childNodes if isinstance(node, minidom.Text)
    )


def _show_responses(reply: str) -> list[str]:
    """Return one output per <item> of a <cli-oper-data-block> reply, in order.

    An item without <response>, a command that printed nothing, gives "".
    """
    try:
        document = minidom.parseString(reply)
    except ExpatError as err:
        raise NetdeviceReplyError(f"reply is not valid XML: {err}") from err
    return [
        "".join(
            node.data
            for response in item.getElementsByTagNameNS("*", "response")
            for node in response.childNodes
            if isinstance(node, minidom.Text)
        ).strip("\n")
        for item in document.getElementsByTagNameNS("*", "item")
    ]


def _show_payload(commands: Sequence[str]) -> str:
    """Wrap show commands, which start with "show", into a get RPC."""
    shows = "".join(
        f"<show>{escape(command.removeprefix('show '))}</show>" for command in commands
    )
    return _oper_payload(shows)


def _ping_payload(command: str) -> str:
    """Wrap a ping command into a get RPC."""
    return _oper_payload(f"<exec>{escape(command)}</exec>")


def _oper_payload(elements: str) -> str:
    """Wrap <show> or <exec> elements into a get RPC for operational data."""
    # Without a text filter the device sends the whole configuration as well.
    return (
        "<get><filter><config-format-text-block><text-filter-spec>"
        "| include ^NOTHING_MATCHES$"
        "</text-filter-spec></config-format-text-block>"
        f"<oper-data-format-text-block>{elements}</oper-data-format-text-block>"
        "</filter></get>"
    )


def _cli_payload(commands: Sequence[str]) -> str:
    """Wrap CLI commands into an edit-config payload."""
    lines = "".join(f"<cmd>{escape(command)}</cmd>" for command in commands)
    return f"<config><cli-config-data>{lines}</cli-config-data></config>"


class NetconfCliSession(BaseNetconfSession):
    """NETCONF session exchanging CLI text."""

    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        port: int = 22,
        *,
        timeout: int = 30,
    ) -> None:
        """Store the connection parameters without connecting, see the base class."""
        super().__init__(host, username, password, port, timeout=timeout)

    async def get_config(self) -> DeviceConfig:
        """Return the running configuration as CLI text."""
        conn = self._connection()
        with translate_errors(self._host, "get-config"):
            result = await conn.get_config_async(source=DatastoreType.RUNNING)
        content = _cli_text(self._check(result).result)
        return DeviceConfig(DataFormat.CLI, content)

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply CLI commands, one per line, to the running configuration.

        Without continue_on_error the device stops at the first rejected command,
        the commands before it stay active. With it the device applies the other
        commands and reports success: rejected commands raise no error.
        """
        conn = self._connection()
        payload = _cli_payload([*strip_commands(config.splitlines()), "end"])
        error_option = (
            ErrorOption.CONTINUE_ON_ERROR if continue_on_error else ErrorOption.UNSET
        )
        with translate_errors(self._host, "edit-config"):
            result = await conn.edit_config_async(
                config=payload,
                target=DatastoreType.RUNNING,
                error_option=error_option,
            )
        self._check(result)

    async def ping(self, ip: str, source: str | None = None, count: int = 5) -> str:
        """Ping an address from the device and return the output.

        source is an interface name. Every lost packet takes about two seconds,
        which has to fit into the timeout of the session.
        """
        command = build_ping_command(ip, source, count)
        conn = self._connection()
        with translate_errors(self._host, "ping"):
            result = await conn.raw_rpc_async(payload=_ping_payload(command))
        responses = _show_responses(self._check(result).result)
        if len(responses) != 1 or not responses[0]:
            raise NetdeviceReplyError("reply does not answer the ping command")
        if is_rejected(responses[0]):
            raise NetdeviceRpcError(f"ping on {self._host} failed: {responses[0]}")
        return responses[0]

    async def write_mem(self) -> None:
        """Copy the running configuration to the startup configuration."""
        conn = self._connection()
        with translate_errors(self._host, "copy-config"):
            result = await conn.copy_config_async(
                source=DatastoreType.RUNNING, target=DatastoreType.STARTUP
            )
        self._check(result)

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands with a single request, see ConfigSession.show."""
        conn = self._connection()
        check_for_cli_or_json_output(output)
        full = [build_show_command(command) for command in commands]
        if not full:
            return {}
        with translate_errors(self._host, "show"):
            result = await conn.raw_rpc_async(payload=_show_payload(full))
        responses = _show_responses(self._check(result).result)
        if len(responses) != len(full):
            raise NetdeviceReplyError("reply does not answer every show command")
        return {
            command: show_result(command, text, output)
            for command, text in zip(full, responses, strict=True)
        }
