"""SSH session for the Cisco IOS command line."""

import logging
from collections.abc import Sequence

from scrapli import AuthOptions, Cli, SessionOptions
from scrapli.cli_result import Result
from scrapli.exceptions import ScrapliException

from ..exceptions import NetdeviceNotOpenError, NetdeviceRpcError
from ..models.config import ConfigFormat, DeviceConfig
from .common import reject_line_breaks, strip_commands, translate_errors

logger = logging.getLogger(__name__)


class SshCliSession:
    """Async SSH connection to the command line of a single device."""

    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        port: int = 22,
        *,
        timeout: int = 30,
    ) -> None:
        """Store the connection parameters without connecting.

        timeout is the limit in seconds for the login and for each operation.
        """
        self._host: str = host
        self._port: int = port
        self._auth: AuthOptions = AuthOptions(username=username, password=password)
        self._timeout: int = timeout
        self._conn: Cli | None = None

    async def open(self) -> None:
        """Connect to the device, unless a connection already exists."""
        if self._conn is None:
            conn = Cli(
                self._host,
                port=self._port,
                definition_file_or_name="cisco_iosxe",
                auth_options=self._auth,
                session_options=SessionOptions(operation_timeout_s=self._timeout),
            )
            with translate_errors(self._host, "connect"):
                await conn.open_async()
            self._conn = conn

    async def close(self) -> None:
        """Close the connection, if there is one."""
        if self._conn is not None:
            conn, self._conn = self._conn, None
            try:
                await conn.close_async()
            except ScrapliException as err:
                # Raising here would hide the error that led to closing.
                logger.warning("closing the session to %s failed: %s", self._host, err)

    async def get_config(self) -> DeviceConfig:
        """Return the running configuration as CLI text."""
        conn = self._connection()
        with translate_errors(self._host, "get-config"):
            result = await conn.send_input_async("show running-config")
        return DeviceConfig(ConfigFormat.CLI, self._check(result).result)

    async def edit_config(
        self, commands: Sequence[str], *, continue_on_error: bool = False
    ) -> None:
        """Apply CLI commands to the running configuration.

        Without continue_on_error the first rejected command stops the others and
        raises. With it all commands are sent and rejections are only logged.
        """
        conn = self._connection()
        reject_line_breaks(commands)
        # Leaving the configuration mode sends the final "end".
        lines = strip_commands(commands)
        if not lines:
            return
        with translate_errors(self._host, "edit-config"):
            try:
                result = await conn.send_inputs_async(
                    lines,
                    requested_mode="configuration",
                    stop_on_indicated_failure=not continue_on_error,
                )
            finally:
                await conn.enter_mode_async("privileged_exec")
        if continue_on_error and result.failed:
            logger.warning(
                "commands on %s rejected: %s", self._host, result.result.strip()
            )
        else:
            self._check(result)

    def _connection(self) -> Cli:
        """Return the open connection or raise."""
        if self._conn is None:
            raise NetdeviceNotOpenError(f"session to {self._host} is not open")
        return self._conn

    def _check(self, result: Result) -> Result:
        """Raise if the device rejected a command."""
        if result.failed:
            raise NetdeviceRpcError(
                f"command on {self._host} failed: {result.result.strip()}"
            )
        return result
