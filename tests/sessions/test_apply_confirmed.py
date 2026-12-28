"""Tests for the guarded change, with the scrapli driver mocked out."""

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from scrapli.exceptions import ScrapliException

from netdevices.exceptions import NetdeviceNotOpenError
from netdevices.models.change import ChangeResult, ChangeStatus
from netdevices.sessions.ssh_cli_session import SshCliSession

TIMER = "show archive config rollback timer"
CONFIGURE = "configure terminal revert timer 2"


class Device:
    """Answer the commands of both sessions like a device."""

    def __init__(self) -> None:
        """Start without a timer."""
        self.commands: list[str] = []
        self.timer: bool = False
        self.foreign_timer: bool = False
        self.broken: set[str] = set()
        self.answers: dict[str, str] = {}
        self.reject_config: bool = False

    async def send_input(self, command: str, **kwargs: object) -> MagicMock:
        """Answer one exec command."""
        self.commands.append(command)
        if command in self.broken:
            raise ScrapliException("connection lost")
        text = self.answers.get(command)
        if command == TIMER:
            pending = self.timer or self.foreign_timer
            text = "Timer value: 2 min" if pending else None
            text = text or "%No Rollback Confirmed Change pending"
        elif command == CONFIGURE:
            self.timer = True
            text = text or "Rollback Confirmed Change: Backing up current config"
        elif command in ("configure confirm", "configure revert now"):
            self.timer = False
            if text is None:
                text = "" if command == "configure confirm" else "Rollback Done"
        return MagicMock(failed=False, result=text or "")

    async def send_inputs(self, commands: list[str], **kwargs: object) -> MagicMock:
        """Answer the configuration lines."""
        self.commands.extend(commands)
        if "lines" in self.broken:
            raise ScrapliException("connection lost")
        return MagicMock(failed=self.reject_config, result="% Invalid input")


@pytest.fixture
def device() -> Iterator[tuple[Device, MagicMock]]:
    """Put a fake device behind the scrapli driver."""
    fake = Device()
    with patch("netdevices.sessions.ssh_cli_session.Cli") as cli:
        conn = cli.return_value
        for name in ("open", "close", "enter_mode"):
            setattr(conn, f"{name}_async", AsyncMock())
        conn.send_input_async = fake.send_input
        conn.send_inputs_async = fake.send_inputs
        yield fake, conn


def _apply(config: str = "hostname x") -> ChangeResult:
    """Run the change on an opened session."""

    async def run() -> ChangeResult:
        """Open and apply."""
        session = SshCliSession("r1", "user", "secret")
        await session.open()
        return await session.apply_confirmed(config)

    return asyncio.run(run())


def test_confirms_over_a_second_connection(
    device: tuple[Device, MagicMock],
) -> None:
    """A successful change logs in twice and confirms."""
    fake, conn = device

    assert _apply() == ChangeResult(ChangeStatus.CONFIRMED)
    assert conn.open_async.await_count == 2
    assert fake.commands[-1] == "configure confirm"


def test_nothing_to_change(device: tuple[Device, MagicMock]) -> None:
    """An empty change does not start a timer."""
    fake, _ = device

    assert _apply("\nend\n").status is ChangeStatus.CONFIRMED
    assert fake.commands == []


def test_foreign_timer_is_left_alone(device: tuple[Device, MagicMock]) -> None:
    """A waiting change of someone else is neither extended nor reverted."""
    fake, _ = device
    fake.foreign_timer = True

    assert _apply().status is ChangeStatus.ABORTED
    assert fake.commands == [TIMER]


def test_missing_archive_changes_nothing(device: tuple[Device, MagicMock]) -> None:
    """Without a timer no line is sent."""
    fake, _ = device

    async def refuse(command: str, **kwargs: object) -> MagicMock:
        """Answer the configure command without starting a timer."""
        if command == CONFIGURE:
            return MagicMock(failed=False, result="%Archive is not enabled")
        return await Device.send_input(fake, command)

    device[1].send_input_async = refuse

    assert _apply().status is ChangeStatus.ABORTED
    assert "hostname x" not in fake.commands


def test_rejected_line_is_rolled_back(device: tuple[Device, MagicMock]) -> None:
    """A device error reverts at once."""
    fake, _ = device
    fake.reject_config = True

    assert _apply().status is ChangeStatus.ROLLED_BACK
    assert fake.commands[-1] == "configure revert now"


@pytest.mark.parametrize("broken", ["lines", "configure confirm"])
def test_lost_connection_is_unknown(
    device: tuple[Device, MagicMock], broken: str
) -> None:
    """Nothing further is tried after the connection broke."""
    fake, _ = device
    fake.broken = {broken}

    assert _apply().status is ChangeStatus.UNKNOWN
    assert "configure revert now" not in fake.commands


def test_refused_confirmation_is_rolled_back(
    device: tuple[Device, MagicMock],
) -> None:
    """An answer starting with % is not a confirmation."""
    fake, _ = device
    fake.answers["configure confirm"] = "% no change pending"

    assert _apply().status is ChangeStatus.ROLLED_BACK


@pytest.mark.parametrize(
    ("broken", "status"),
    [
        (set(), ChangeStatus.ROLLED_BACK),
        ({"configure revert now"}, ChangeStatus.ROLLBACK_PENDING),
    ],
)
def test_failed_new_login(
    device: tuple[Device, MagicMock], broken: set[str], status: ChangeStatus
) -> None:
    """Without a second login the change is not confirmed."""
    fake, conn = device
    fake.broken = broken
    conn.open_async.side_effect = [None, ScrapliException("no route")]

    assert _apply().status is status
    assert "configure confirm" not in fake.commands


@pytest.mark.parametrize("minutes", [0, 121])
def test_invalid_timer(minutes: int) -> None:
    """The limits of IOS are checked first."""
    session = SshCliSession("r1", "user", "secret")

    with pytest.raises(ValueError):
        asyncio.run(session.apply_confirmed("hostname x", minutes))


def test_needs_open_session() -> None:
    """Like every request."""
    with pytest.raises(NetdeviceNotOpenError):
        asyncio.run(SshCliSession("r1", "user", "secret").apply_confirmed("a"))
