import asyncio
import json
import logging
import sys

from pydantic import ValidationError

from netdevices.exceptions import NetdeviceError, NetdeviceTimeoutError
from netdevices.factory import create_device
from netdevices.models.config import DataFormat
from netdevices.models.platform import Platform
from netdevices.platforms.ios import CiscoIOS
from netdevices.settings import Settings

logger = logging.getLogger(__name__)


async def show_example(device: CiscoIOS) -> None:
    """Print show outputs as CLI text and filter one of them as JSON."""
    # "show" is optional, the results are keyed by the full command.
    results = await device.show(["clock", "show ip interface brief"])
    for command, result in results.items():
        print(f"### {command}\n{result.data}")

    results = await device.show(["ip interface brief"], DataFormat.JSON)
    brief = results["show ip interface brief"]
    # Without a matching template the data stays CLI text.
    if brief.format is DataFormat.JSON:
        up = [row for row in json.loads(brief.data) if row["proto"] == "up"]
        for row in up:
            print(f"up: {row['interface']} {row['ip_address']}")


async def main() -> None:
    """Print the configuration of the device."""
    settings = Settings()

    platform = Platform.IOS_NETCONF

    async with create_device(
        platform,
        settings.host,
        settings.username,
        settings.password.get_secret_value(),
    ) as device:
        config = await device.get_config()
        # print(config.content)

        # if isinstance(device, CiscoIOS):
        #            await show_example(device)

        # if isinstance(device, DeviceConnectEdit):
        #     clicommands = """
        #         ip access-list standard exe
        #         10 permit 10.1.1.0 0.0.0.255
        #         20 permit 10.3.1.0 0.0.0.255
        #         """

        # await device.edit_config(clicommands, continue_on_error=True)

        # int = InterfaceConfig(
        #     "GigabitEthernet1/0/5",
        #     "description Elisabeth!!!\n \
        #     switchport mode access\nend",
        #     DataFormat.CLI,
        #     EditMode.MERGE,
        # )
        # result = await device.edit_interface(int)

        # print(result)
        # [],
        int_result = await device.show(
            ["show repx topology", "show cdp neighbors detail"],
            output=DataFormat.CLI,
        )

        for key, value in int_result.items():
            print("KEY ", key)

            if value.failed:
                print("Fehler man!")

            if value.format == DataFormat.CLI:
                print(value.data)

        print(len(int_result))


try:
    asyncio.run(main())
except ValidationError as err:
    logger.error("Settings are incomplete, see .env.example: %s", err)
    sys.exit(1)
except NetdeviceTimeoutError as err:
    logger.error("Timeout: %s", err)
    sys.exit(1)
except NetdeviceError as err:
    logger.error("%s", err)
    sys.exit(1)
