# netdevices

Async Python library to read and configure Cisco IOS and IOS-XE devices over SSH or
NETCONF, built on [scrapli](https://github.com/carlmontanari/scrapli).

## Platforms

| `Platform` | Transport | Port | Configuration | Needed on the device |
| --- | --- | --- | --- | --- |
| `IOS_SSH` | SSH command line | 22 | CLI | SSH |
| `IOS_NETCONF` | legacy NETCONF agent | 22 | CLI | `netconf ssh` |
| `IOSXE` | NETCONF-YANG | 830 | XML | `netconf-yang` |

## Setup

```bash
uv sync
cp .env.example .env   # NETDEVICE_HOST, NETDEVICE_USERNAME, NETDEVICE_PASSWORD
```

`Settings()` reads `.env` from the current directory. Real environment variables take
precedence.

## Quick start

```python
import asyncio

from netdevices.factory import create_device
from netdevices.models.platform import Platform
from netdevices.settings import Settings


async def main() -> None:
    """Print the running configuration."""
    settings = Settings()
    async with create_device(
        Platform.IOS_SSH,
        settings.host,
        settings.username,
        settings.password.get_secret_value(),
    ) as device:
        config = await device.get_config()
        print(config.content)


asyncio.run(main())
```

The examples below run inside such an `async with` block.

## Show commands (IOS)

```python
from netdevices.models.config import DataFormat

# "show" is optional, the results are keyed by the full command.
results = await device.show(["clock", "ip interface brief"])
print(results["show clock"].data)

# Parsed with ntc-templates. Without a matching template the data stays CLI text.
results = await device.show(["cdp neighbors detail"], DataFormat.JSON)
neighbours = results["show cdp neighbors detail"]
print(neighbours.format, neighbours.data)
```

A rejected command does not raise, check `result.failed`. `IOSXE` has no show commands.

## Interfaces on IOS

```python
from netdevices.models.config import EditMode, InterfaceConfig

# None if the interface does not exist.
current = await device.get_interface("Gi1/0/5")

# MERGE (default): send the lines unless all of them are configured already.
changes = await device.edit_interface(
    InterfaceConfig("GigabitEthernet1/0/5", "description printer")
)

# REPLACE: "default interface", then exactly these lines.
changes = await device.edit_interface(
    InterfaceConfig(
        "GigabitEthernet1/0/5",
        """
        description printer
        switchport mode access
        switchport access vlan 10
        """,
        mode=EditMode.REPLACE,
    )
)
print(changes)  # commands sent, [] if nothing had to change
```

Lines are compared as text, so write them as `show running-config` prints them.

## Interfaces on IOS-XE

`content` is a complete `<config>` document, rendered by you. The XML alone decides
between merge and replace, `mode` must stay `MERGE`. `name` has to match the interface
in the XML, it is used to read the interface before and after.

```python
from netdevices.models.config import DataFormat, InterfaceConfig

# operation="replace" removes everything of the interface that is not in the XML.
xml = """
<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"
        xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
  <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
    <interface>
      <GigabitEthernet nc:operation="replace">
        <name>1/0/5</name>
        <description>printer</description>
      </GigabitEthernet>
    </interface>
  </native>
</config>
"""

changes = await device.edit_interface(
    InterfaceConfig("Gi1/0/5", xml, DataFormat.XML)
)
print(changes)  # removed ("-") and added ("+") XML lines, [] if unchanged

# The result of get_interface can be sent back with edit_interface (a merge).
current = await device.get_interface("Gi1/0/5")
```

## Other configuration

```python
# CLI commands on IOS, an XML <config> document on IOSXE.
await device.edit_config(
    """
    ip access-list standard example
    10 permit 10.1.1.0 0.0.0.255
    """
)
```

The first rejected command raises `NetdeviceRpcError`, the commands before it stay
active. With `continue_on_error=True` the others are applied as well: `IOS_SSH` logs
the rejected ones, `IOS_NETCONF` reports nothing at all.

## Save the configuration

```python
await device.write_mem()
```

This saves the whole running configuration, including changes made by others.

## Ping (`IOS_SSH` and `IOS_NETCONF`)

```python
print(await device.ping("10.0.0.1", source="Vlan1", count=5))
```

## Revert timer (SSH only)

The device undoes the changes unless they are confirmed in time. It needs the archive
feature:

```
archive
 path flash:/backup
```

`apply_confirmed` changes the configuration and keeps it only if the device can
still be reached:

```python
result = await device.apply_confirmed(
    "interface Gi1/0/5\ndescription printer", minutes=2
)
print(result.status, result.detail)
```

It refuses to start while another timer is waiting, confirms from a new session and
rolls back otherwise. Failures are reported in the `ChangeStatus`, they do not raise:
`CONFIRMED`, `ABORTED` (nothing changed), `ROLLED_BACK`, `ROLLBACK_PENDING` (the
timer will undo it) and `UNKNOWN` (connection lost, check before writing again).

The single steps are available too (SSH only):

```python
login = (settings.host, settings.username, settings.password.get_secret_value())

async with create_device(Platform.IOS_SSH, *login) as device:
    await device.edit_config_with_revert(
        "interface Gi1/0/5\ndescription printer", minutes=5
    )
    print(await device.get_revert_timer_status())  # CLI output of the device

    # Confirm from a new session to prove that the device can still be reached.
    async with create_device(Platform.IOS_SSH, *login) as check:
        await check.confirm_config()  # or: await check.revert_config()
```

- The rollback affects the whole configuration, not only your commands.
- If a timer is already waiting, nothing is sent and `NetdeviceTimerPendingError`
  is raised.
- A rejected command raises and the timer keeps running.
- Call `write_mem` only after confirming, nothing prevents it earlier.

## Errors

All errors derive from `netdevices.exceptions.NetdeviceError`:
`NetdeviceConnectionError`, `NetdeviceAuthenticationError`, `NetdeviceTimeoutError`,
`NetdeviceNotOpenError`, `NetdeviceRpcError`, `NetdeviceReplyError` and
`NetdeviceTimerPendingError`.
Invalid arguments raise `ValueError`.

## Development

```bash
uv run pytest
uv run ruff check
uv run ruff format
uv run mypy src tests
```
