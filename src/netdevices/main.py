import asyncio

from netdevices.platforms.ios import CiscoIOS
from netdevices.sessions.netconf_cli_session import NetconfCliSession


async def main() -> None:

    host = "devnetsandboxiosxec9k.cisco.com"
    username = "christia"
    password = "wSt072&5tGG^MN"

    # session = IosDummySession(host="123.123.123.123", port=22)
    session = NetconfCliSession(host, username, password, port=22)

    async with CiscoIOS(session) as device_connect:
        config = await device_connect.get_config()
        print(config.content)


asyncio.run(main())
