"""SSH session for the Cisco IOS command line."""

import copy
import logging
import re
from collections.abc import Sequence
from ipaddress import ip_address
from typing import Final

from scrapli import AuthOptions, Cli, SessionOptions
from scrapli.cli_result import Result
from scrapli.exceptions import ScrapliException

from ..exceptions import NetdeviceError, NetdeviceNotOpenError, NetdeviceRpcError
from ..models.change import ChangeResult, ChangeStatus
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

_TIMER_STATUS: Final = "show archive config rollback timer"
_NO_TIMER: Final = "No Rollback Confirmed Change pending"
# Letters, then a number like 1/0/5.10: no room for further ping options.
_INTERFACE: Final = re.compile(r"[A-Za-z][A-Za-z-]*\d+(?:/\d+)*(?:\.\d+)?")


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

    async def ping(self, ip: str, source: str | None = None, count: int = 5) -> str:
        """Ping an address from the device and return the output.

        source is an interface name. Every lost packet takes about two seconds,
        which has to fit into the timeout of the session.
        """
        # An IPv6 zone may hold any text, so it is not accepted.
        if "%" in ip:
            raise ValueError("IPv6 zone identifiers are not supported")
        address = ip_address(ip)
        if count < 1:
            raise ValueError("count must be at least 1")
        protocol = "ipv6 " if address.version == 6 else ""
        command = f"ping {protocol}{address} repeat {count}"
        if source is not None:
            if not _INTERFACE.fullmatch(source):
                raise ValueError(f"not an interface name: {source!r}")
            command += f" source {source}"
        conn = self._connection()
        with translate_errors(self._host, "ping"):
            result = await conn.send_input_async(
                command, requested_mode="privileged_exec"
            )
        return self._check(result).result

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

    # ------------------------------------------------------------------
    # Guarded change (apply_confirmed)
    #
    # 1. _timer_status              abort if a revert timer is waiting
    # 2. edit_config_with_revert    apply, the device starts the timer
    # 3. _confirm_from_new_session  prove that a new login works
    # 4. confirm_config             keep the change
    #
    # If 2 to 4 fail: _after_rejection -> _roll_back -> revert_config.
    # If that fails too, the device undoes the change when the timer ends.
    # ------------------------------------------------------------------

    # Entry point: runs the steps below.
    async def apply_confirmed(self, config: str, minutes: int = 2) -> ChangeResult:
        """Change the configuration and keep it only if the device stays reachable.

        The commands are applied under a revert timer of minutes (1 to 120) and
        confirmed from a new session. Otherwise they are rolled back, at once if
        possible, else by the timer. Needs the "archive" feature on the device
        and an open session. Device failures are reported in the result, they do
        not raise. Cancelling leaves an unconfirmed change to the timer.
        """
        if not 1 <= minutes <= 120:
            raise ValueError("the revert timer takes 1 to 120 minutes")
        self._connection()
        if not strip_commands(config.splitlines()):
            return ChangeResult(ChangeStatus.CONFIRMED, "nothing to change")
        try:
            timer = await self._timer_status()
        except NetdeviceError as err:
            return ChangeResult(ChangeStatus.ABORTED, str(err))
        # A second change would be mixed up with the one already waiting.
        if _NO_TIMER not in timer:
            return ChangeResult(
                ChangeStatus.ABORTED,
                f"a revert timer is running or unclear: {timer.strip()}",
            )
        try:
            await self.edit_config_with_revert(config, minutes)
        except NetdeviceRpcError as err:
            return await self._after_rejection(str(err))
        except NetdeviceError as err:
            return ChangeResult(ChangeStatus.UNKNOWN, str(err))
        return await self._confirm_from_new_session()

    # Step 1: is a change already waiting?
    async def _timer_status(self) -> str:
        """Return what the device says about a waiting revert timer."""
        conn = self._connection()
        with translate_errors(self._host, "show"):
            result = await conn.send_input_async(
                _TIMER_STATUS, requested_mode="privileged_exec"
            )
        return result.result

    # Step 2: apply the commands with the timer running.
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

    # Step 3: log in again to prove the device is reachable.
    async def _confirm_from_new_session(self) -> ChangeResult:
        """
        Prove that a new login works and confirm the change with it.
        Create a new SSH connection to confirm the configuration! If it fails try to rollback
        """

        fresh = copy.copy(self)
        fresh._conn = None
        try:
            await fresh.open()
            await fresh._timer_status()
        except NetdeviceError as err:
            await fresh.close()
            return await self._roll_back(f"new connection failed: {err}")
        try:
            await fresh.confirm_config()
        except NetdeviceRpcError as err:
            return await self._roll_back(str(err))
        except NetdeviceError as err:
            return ChangeResult(ChangeStatus.UNKNOWN, str(err))
        finally:
            await fresh.close()
        return ChangeResult(ChangeStatus.CONFIRMED)

    # Step 4: stop the timer, the change stays.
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

    # Failure in step 2: was a timer started at all?
    async def _after_rejection(self, reason: str) -> ChangeResult:
        """Roll back if the rejected change left a timer running."""
        try:
            timer = await self._timer_status()
        except NetdeviceError as err:
            return ChangeResult(ChangeStatus.UNKNOWN, str(err))
        if _NO_TIMER in timer:
            return ChangeResult(ChangeStatus.ABORTED, reason)
        return await self._roll_back(reason)

    # Failure in step 2 to 4: undo and report the status.
    async def _roll_back(self, reason: str) -> ChangeResult:
        """Undo the change now, the timer is the fallback."""
        try:
            await self.revert_config()
        except NetdeviceError as err:
            return ChangeResult(
                ChangeStatus.ROLLBACK_PENDING, f"{reason}; revert failed: {err}"
            )
        return ChangeResult(ChangeStatus.ROLLED_BACK, reason)

    # Undo now: restore the configuration from before step 2.
    async def revert_config(self) -> None:
        """Undo unconfirmed changes now instead of waiting for the timer."""
        conn = self._connection()
        with translate_errors(self._host, "configure revert"):
            result = await conn.send_input_async(
                "configure revert now", requested_mode="privileged_exec"
            )
        self._expect(result, "Rollback Done")

    # ---------------------- end of guarded change ---------------------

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
