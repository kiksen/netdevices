"""Helpers shared by the sessions."""

import json
import re
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from ipaddress import ip_address
from typing import Final

from ntc_templates.parse import (  # type: ignore[import-untyped]  # no types
    ParsingException,
    parse_output,
)
from scrapli.exceptions import FFIException, ScrapliException, TimeoutException
from textfsm import TextFSMError  # type: ignore[import-untyped]  # no types

from ..exceptions import (
    NetdeviceAuthenticationError,
    NetdeviceConnectionError,
    NetdeviceError,
    NetdeviceTimeoutError,
)
from ..models.config import DataFormat
from ..models.show import ShowResult

_RE_REJECTED_COMMAND: Final = re.compile(
    r"^(% (Ambiguous|Incomplete|Unknown) command|% Invalid input"
    r"|Command authorization failed)",
    re.MULTILINE,
)
# Letters, then a number like 1/0/5.10: no room for further ping options.
_RE_VALID_INTERFACE_NAME: Final = re.compile(
    r"[A-Za-z][A-Za-z-]*\d+(?:/\d+)*(?:\.\d+)?"
)


def _error_type(err: ScrapliException) -> type[NetdeviceError]:
    """Return the netdevices error matching a scrapli error."""
    # scrapli reports most failures as OperationException, only the text tells them apart.
    timeout_markers = ("timeoutexceeded", "timeout exceeded")
    auth_markers = (
        "authentication failed",
        "auth failed",
        "authentication methods have failed",
        "seen multiple times",
        "permissiondenied",
    )
    # scrapli wraps the actual exception in an FFIException.
    cause = err.args[0] if isinstance(err, FFIException) else err
    message = str(cause).lower()
    if isinstance(cause, TimeoutException) or any(
        marker in message for marker in timeout_markers
    ):
        return NetdeviceTimeoutError
    if any(marker in message for marker in auth_markers):
        return NetdeviceAuthenticationError
    return NetdeviceConnectionError


@contextmanager
def translate_errors(host: str, action: str) -> Generator[None]:
    """Turn scrapli exceptions of the enclosed action into netdevices errors.

    Covers connection, timeout and login failures. Errors printed by the device,
    such as "% Invalid input", raise no exception and are not checked here.

    Wraps a scrapli ssh operation in try except block
    """
    try:
        yield
    except ScrapliException as err:
        raise _error_type(err)(f"{action} on {host} failed: {err}") from err


def strip_commands(commands: Sequence[str]) -> list[str]:
    """Drop leading blank lines and trailing blank lines and "end"."""
    lines = list(commands)
    while lines and not lines[0].strip():
        del lines[0]
    while lines and lines[-1].strip() in ("", "end"):
        lines.pop()
    return lines


def build_show_command(command: str) -> str:
    """Return the command starting with "show", whether it was given or not."""
    # A line break would smuggle in a command that is not a show command.
    if "\n" in command or "\r" in command:
        raise ValueError("a show command must not contain line breaks")
    words = command.split()
    if words and words[0].lower() in ("sh", "sho", "show"):
        words = words[1:]
    if not words:
        raise ValueError("empty show command")
    return " ".join(["show", *words])


def build_ping_command(ip: str, source: str | None, count: int) -> str:
    """Return the ping command, built from checked parts only."""
    # An IPv6 zone may hold any text, so it is not accepted.
    if "%" in ip:
        raise ValueError("IPv6 zone identifiers are not supported")
    address = ip_address(ip)
    if count < 1:
        raise ValueError("count must be at least 1")
    protocol = "ipv6 " if address.version == 6 else ""
    command = f"ping {protocol}{address} repeat {count}"
    if source is not None:
        if not _RE_VALID_INTERFACE_NAME.fullmatch(source):
            raise ValueError(f"not an interface name: {source!r}")
        command += f" source {source}"
    return command


def is_rejected(text: str) -> bool:
    """Return whether the command output reports that the command was rejected.

    True if a line starts with "% Ambiguous command", "% Incomplete command",
    "% Unknown command", "% Invalid input" or "Command authorization failed".
    Other lines starting with "%" do not count.
    """
    return _RE_REJECTED_COMMAND.search(text) is not None


def check_for_cli_or_json_output(output: DataFormat) -> None:
    """Raise if show output cannot be delivered in this format."""
    if output is DataFormat.XML:
        raise ValueError("show output is available as CLI or JSON")


def show_result(command: str, text: str, output: DataFormat) -> ShowResult:
    """Build the result of a show command in the wanted format, if possible."""
    failed = is_rejected(text)
    # A template that does not fit the output raises TextFSMError, not ParsingException.
    unparsable_exceptions = (ParsingException, TextFSMError)
    if output is DataFormat.JSON and not failed:
        try:
            rows = parse_output(platform="cisco_ios", command=command, data=text)
        except unparsable_exceptions:
            pass
        else:
            return ShowResult(json.dumps(rows), DataFormat.JSON, failed=False)
    return ShowResult(text, DataFormat.CLI, failed)
