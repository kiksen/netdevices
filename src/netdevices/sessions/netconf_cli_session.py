"""NETCONF session for Cisco's legacy CLI-over-NETCONF agent (netconf ssh)."""

from collections.abc import Sequence
from xml.dom import minidom
from xml.parsers.expat import ExpatError
from xml.sax.saxutils import escape

from scrapli.netconf import DatastoreType
from scrapli.netconf_result import Result

from ..exceptions import NetdeviceReplyError
from ..models.config import ConfigFormat, DeviceConfig
from .common import reject_line_breaks, strip_commands, translate_errors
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


def _cli_payload(commands: Sequence[str]) -> str:
    """Wrap CLI commands into an edit-config payload."""
    reject_line_breaks(commands)
    lines = "".join(f"<cmd>{escape(command)}</cmd>" for command in commands)
    return f"<config><cli-config-data>{lines}</cli-config-data></config>"


class NetconfCliSession(BaseNetconfSession):
    """NETCONF session exchanging CLI text."""

    def __init__(self, host: str, username: str, password: str, port: int = 22) -> None:
        """Store the connection parameters without connecting."""
        super().__init__(host, username, password, port)

    async def get_config(self) -> DeviceConfig:
        """Return the running configuration as CLI text."""
        conn = self._connection()
        with translate_errors(self._host, "get-config"):
            result = await conn.get_config_async(source=DatastoreType.RUNNING)
        content = _cli_text(self._check(result).result)
        return DeviceConfig(ConfigFormat.CLI, content)

    async def edit_config(self, commands: Sequence[str]) -> Result:
        """Apply CLI commands to the running configuration."""
        conn = self._connection()
        payload = _cli_payload([*strip_commands(commands), "end"])
        with translate_errors(self._host, "edit-config"):
            result = await conn.edit_config_async(
                config=payload, target=DatastoreType.RUNNING
            )
        self._check(result)
        return result
