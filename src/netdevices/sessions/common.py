"""Helpers shared by the sessions."""

import json
import re
from collections.abc import Generator, Sequence
from contextlib import contextmanager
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

# scrapli reports most failures as OperationException, only the text tells them apart.
_TIMEOUT_MARKERS: Final = ("timeoutexceeded", "timeout exceeded")
_AUTH_MARKERS: Final = (
    "authentication failed",
    "auth failed",
    "authentication methods have failed",
    "seen multiple times",
    "permissiondenied",
)
_REJECTED: Final = re.compile(
    r"^(% (Ambiguous|Incomplete|Unknown) command|% Invalid input"
    r"|Command authorization failed)",
    re.MULTILINE,
)
# A template that does not fit the output raises TextFSMError, not ParsingException.
_UNPARSABLE: Final = (ParsingException, TextFSMError)


def _error_type(err: ScrapliException) -> type[NetdeviceError]:
    """Return the netdevices error matching a scrapli error."""
    # scrapli wraps the actual exception in an FFIException.
    cause = err.args[0] if isinstance(err, FFIException) else err
    message = str(cause).lower()
    if isinstance(cause, TimeoutException) or any(
        marker in message for marker in _TIMEOUT_MARKERS
    ):
        return NetdeviceTimeoutError
    if any(marker in message for marker in _AUTH_MARKERS):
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


def show_command(command: str) -> str:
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


def check_output(output: DataFormat) -> None:
    """Raise if show output cannot be delivered in this format."""
    if output is DataFormat.XML:
        raise ValueError("show output is available as CLI or JSON")


def show_result(command: str, text: str, output: DataFormat) -> ShowResult:
    """Build the result of a show command in the wanted format, if possible."""
    failed = _REJECTED.search(text) is not None
    if output is DataFormat.JSON and not failed:
        try:
            rows = parse_output(platform="cisco_ios", command=command, data=text)
        except _UNPARSABLE:
            pass
        else:
            return ShowResult(json.dumps(rows), DataFormat.JSON, failed=False)
    return ShowResult(text, DataFormat.CLI, failed)
