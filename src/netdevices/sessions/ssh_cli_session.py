"""SSH session for the Cisco IOS command line."""

import logging
from collections.abc import Sequence

from scrapli import AuthOptions, Cli, SessionOptions
from scrapli.cli_result import Result
from scrapli.exceptions import ScrapliException

from ..exceptions import NetdeviceNotOpenError, NetdeviceRpcError
from ..models.config import DataFormat, DeviceConfig
from ..models.show import ShowResult
from ..ports.session import ConfigSession
from .common import (
    check_output,
    show_command,
    show_result,
    strip_commands,
    translate_errors,
)

logger = logging.getLogger(__name__)


class SshCliSession(ConfigSession):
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
        return DeviceConfig(DataFormat.CLI, self._check(result).result)

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply CLI commands, one per line, to the running configuration.

        Without continue_on_error the first rejected command stops the others and
        raises. With it all commands are sent and rejections are only logged.
        """
        conn = self._connection()
        # Leaving the configuration mode sends the final "end".
        lines = strip_commands(config.splitlines())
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

    async def edit_config_with_revert(self, config: str, minutes: int) -> None:
        """Apply CLI commands which the device undoes unless they are confirmed.

        The timer of minutes (1 to 120) starts before the first command and needs
        the "archive" feature on the device. Call confirm_config in time, best
        from a new session to prove that the device can still be reached. A
        rejected command stops the others and raises, the timer keeps running.
        The rollback affects the whole configuration, not only these commands.
        """
        if not 1 <= minutes <= 120:
            raise ValueError("the revert timer takes 1 to 120 minutes")
        conn = self._connection()
        lines = strip_commands(config.splitlines())
        if not lines:
            return
        with translate_errors(self._host, "edit-config"):
            try:
                entered = await conn.send_input_async(
                    f"configure terminal revert timer {minutes}",
                    requested_mode="privileged_exec",
                )
                # Without this message there is no timer, so nothing is changed.
                self._expect(entered, "Rollback Confirmed Change: Backing up")
                result = await conn.send_inputs_async(
                    lines,
                    requested_mode="configuration",
                    stop_on_indicated_failure=True,
                )
            finally:
                await conn.enter_mode_async("privileged_exec")
        self._check(result)

    async def confirm_config(self) -> None:
        """Keep the changes of edit_config_with_revert, or raise if none wait."""
        conn = self._connection()
        with translate_errors(self._host, "configure confirm"):
            result = await conn.send_input_async(
                "configure confirm", requested_mode="privileged_exec"
            )
        # The device answers nothing on success and reports no failure either.
        if self._check(result).result.strip().startswith("%"):
            raise NetdeviceRpcError(
                f"confirming on {self._host} failed: {result.result.strip()}"
            )

    async def revert_config(self) -> None:
        """Undo unconfirmed changes now instead of waiting for the timer."""
        conn = self._connection()
        with translate_errors(self._host, "configure revert"):
            result = await conn.send_input_async(
                "configure revert now", requested_mode="privileged_exec"
            )
        self._expect(result, "Rollback Done")

    async def write_mem(self) -> None:
        """Save the running configuration with "write memory"."""
        conn = self._connection()
        with translate_errors(self._host, "write memory"):
            result = await conn.send_input_async(
                "write memory", requested_mode="privileged_exec"
            )
        # Some failures are printed without a "%", so demand the success message.
        if "[OK]" not in self._check(result).result:
            raise NetdeviceRpcError(
                f"saving on {self._host} failed: {result.result.strip()}"
            )

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands one after the other, see ConfigSession.show."""
        conn = self._connection()
        check_output(output)
        results = {}
        for command in [show_command(command) for command in commands]:
            with translate_errors(self._host, "show"):
                reply = await conn.send_input_async(
                    command, requested_mode="privileged_exec"
                )
            results[command] = show_result(command, reply.result, output)
        return results

    def _connection(self) -> Cli:
        """Return the open connection or raise."""
        if self._conn is None:
            raise NetdeviceNotOpenError(f"session to {self._host} is not open")
        return self._conn

    def _expect(self, result: Result, message: str) -> None:
        """Raise unless the device printed the message of success."""
        if message not in self._check(result).result:
            raise NetdeviceRpcError(
                f"command on {self._host} failed: {result.result.strip()}"
            )

    def _check(self, result: Result) -> Result:
        """Raise if the device rejected a command."""
        if result.failed:
            raise NetdeviceRpcError(
                f"command on {self._host} failed: {result.result.strip()}"
            )
        return result
