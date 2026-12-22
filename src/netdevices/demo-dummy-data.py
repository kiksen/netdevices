"""Netzwerkgeräte-Demo ohne Gerätekommunikation (nur Standardbibliothek, ab Python 3.11)."""

import os
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Self
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from ncclient import manager

NC_URI = "urn:ietf:params:xml:ns:netconf:base:1.0"
IF_URI = "urn:ietf:params:xml:ns:yang:ietf-interfaces"
CDP_URI = "http://cisco.com/ns/yang/Cisco-IOS-XE-cdp-oper"
NS = {"nc": NC_URI, "if": IF_URI, "cdp": CDP_URI}


# ---------------------------------------------------------------- Domäne
@dataclass(frozen=True)
class Interface:
    name: str
    description: str = ""


@dataclass(frozen=True)
class Neighbor:
    local_interface: str
    remote_device: str
    remote_interface: str
    protocol: Literal["cdp", "lldp"]


# ---------------------------------------------------------------- Port
class Device(ABC):
    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def get_interfaces(self) -> list[Interface]: ...

    @abstractmethod
    def get_neighbors(self) -> list[Neighbor]: ...

    # für alle Geräte gleich, deshalb nur einmal hier
    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


# ---------------------------------------------------------------- NETCONF-Session (beide Ciscos)
class NcclientSession:
    """Echt: connect=ncclient.manager.connect"""

    def __init__(self, connect: Callable[..., Any], **params: Any) -> None:
        self._connect = connect
        self._params = params
        self._conn: Any = None

    def open(self) -> None:
        if self._conn is None or not self._conn.connected:
            self._conn = self._connect(**self._params)

    def close(self) -> None:
        if self._conn is not None:
            try:
                if self._conn.connected:
                    self._conn.close_session()
            finally:
                self._conn = None

    def get_config(self) -> ET.Element:
        return self._conn.get_config(source="running").data_ele

    def get(self, subtree: str) -> ET.Element:
        return self._conn.get(filter=("subtree", subtree)).data_ele

    def edit_config(self, config: str) -> None:
        self._conn.edit_config(target="running", config=config)


# ---------------------------------------------------------------- REST-Session (FortiGate)
class HttpxSession:
    """Echt: client_factory=httpx.Client"""

    def __init__(self, client_factory: Callable[..., Any], **params: Any) -> None:
        self._client_factory = client_factory
        self._params = params
        self._client: Any = None

    def open(self) -> None:
        if self._client is None:
            self._client = self._client_factory(**self._params)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def get_json(self, path: str) -> dict[str, Any]:
        response = self._client.get(path)
        response.raise_for_status()
        return response.json()


# ---------------------------------------------------------------- Geräte
class CiscoXe(Device):
    def __init__(self, session: NcclientSession) -> None:
        self._session = session

    def open(self) -> None:
        self._session.open()

    def close(self) -> None:
        self._session.close()

    def get_interfaces(self) -> list[Interface]:
        data = self._session.get_config()
        return [
            Interface(
                item.findtext("if:name", "", NS),
                item.findtext("if:description", "", NS),
            )
            for item in data.iterfind("if:interfaces/if:interface", NS)
        ]

    def edit_interface(self, interface: Interface) -> None:
        self._session.edit_config(
            f'<config xmlns="{NC_URI}"><interfaces xmlns="{IF_URI}"><interface>'
            f"<name>{escape(interface.name)}</name>"
            f"<description>{escape(interface.description)}</description>"
            f"</interface></interfaces></config>"
        )

    def get_neighbors(self) -> list[Neighbor]:
        data = self._session.get(f'<cdp-neighbor-details xmlns="{CDP_URI}"/>')
        return [
            Neighbor(
                local_interface=item.findtext("cdp:local-intf-name", "", NS),
                remote_device=item.findtext("cdp:device-name", "", NS),
                remote_interface=item.findtext("cdp:port-id", "", NS),
                protocol="cdp",
            )
            for item in data.iterfind(".//cdp:cdp-neighbor-detail", NS)
        ]


class CiscoLegacy(Device):
    def __init__(self, session: NcclientSession) -> None:
        self._session = session

    def open(self) -> None:
        self._session.open()

    def close(self) -> None:
        self._session.close()

    def get_interfaces(self) -> list[Interface]:
        found: dict[str, str] = {}
        current = None
        for cmd in self._session.get_config().iterfind(".//nc:cmd", NS):
            line = cmd.text or ""
            if line.startswith("interface "):
                current = line.removeprefix("interface ")
                found[current] = ""
            elif current and line.startswith(" description "):
                found[current] = line.removeprefix(" description ")
            elif not line.startswith(" "):
                current = None
        return [Interface(name, text) for name, text in found.items()]

    def edit_interface(self, interface: Interface) -> None:
        # CLI-Text: Zeilenumbrüche würden zusätzliche Befehle einschleusen
        if any(c in interface.name + interface.description for c in "\r\n"):
            raise ValueError("Zeilenumbrüche sind nicht erlaubt")
        description = (
            f"description {interface.description}"
            if interface.description
            else "no description"
        )
        self._session.edit_config(
            f'<config xmlns="{NC_URI}"><cli-config-data>'
            f"<cmd>{escape(f'interface {interface.name}')}</cmd>"
            f"<cmd>{escape(description)}</cmd>"
            f"</cli-config-data></config>"
        )

    def get_neighbors(self) -> list[Neighbor]:
        data = self._session.get(
            "<config-format-text-block/>"
            "<oper-data-format-text-block><exec>show cdp neighbors detail</exec>"
            "</oper-data-format-text-block>"
        )
        neighbors: list[Neighbor] = []
        device = ""
        for line in data.findtext(".//nc:response", "", NS).splitlines():
            if line.startswith("Device ID:"):
                device = line.split(":", 1)[1].strip()
            elif line.startswith("Interface:"):
                local, remote = line.removeprefix("Interface:").split(",", 1)
                neighbors.append(
                    Neighbor(
                        local.strip(), device, remote.split(":", 1)[1].strip(), "cdp"
                    )
                )
        return neighbors


class Fortigate(Device):
    def __init__(self, session: HttpxSession) -> None:
        self._session = session

    def open(self) -> None:
        self._session.open()

    def close(self) -> None:
        self._session.close()

    def get_interfaces(self) -> list[Interface]:
        data = self._session.get_json("cmdb/system/interface")
        return [
            Interface(item["name"], item.get("description", ""))
            for item in data["results"]
        ]

    def get_neighbors(self) -> list[Neighbor]:
        return []  # in dieser Demo nicht abgefragt


# ---------------------------------------------------------------- Demo-Klassen (ersetzen ncclient, httpx und Geräte)
class FakeReply:
    """Wie eine Antwort von ncclient: hat .data_ele"""

    def __init__(self, xml: str) -> None:
        self.data_ele = ET.fromstring(xml)


class FakeNetconfDevice:
    """Verhält sich wie der ncclient-Manager."""

    def __init__(self) -> None:
        self.connected = False

    def connect(self, **params: Any) -> Self:
        print(f"  NETCONF connect {params['host']}:{params['port']}")
        self.connected = True
        return self

    def close_session(self) -> None:
        print(f"  NETCONF close_session ({type(self).__name__})")
        self.connected = False


class FakeIosXe(FakeNetconfDevice):
    """NETCONF-YANG: strukturiertes XML."""

    def __init__(self) -> None:
        super().__init__()
        self._interfaces = {"GigabitEthernet1": "uplink", "GigabitEthernet2": ""}

    def get_config(self, source: str) -> FakeReply:
        items = "".join(
            f"<interface><name>{escape(n)}</name>"
            f"<description>{escape(d)}</description></interface>"
            for n, d in self._interfaces.items()
        )
        return FakeReply(
            f'<data xmlns="{NC_URI}"><interfaces xmlns="{IF_URI}">{items}</interfaces></data>'
        )

    def get(self, filter: tuple[str, str]) -> FakeReply:
        return FakeReply(f"""
            <data xmlns="{NC_URI}">
              <cdp-neighbor-details xmlns="{CDP_URI}">
                <cdp-neighbor-detail>
                  <device-name>dist-sw1.example.net</device-name>
                  <local-intf-name>GigabitEthernet1</local-intf-name>
                  <port-id>TenGigabitEthernet1/0/1</port-id>
                </cdp-neighbor-detail>
              </cdp-neighbor-details>
            </data>""")

    def edit_config(self, target: str, config: str) -> None:
        for item in ET.fromstring(config).iterfind("if:interfaces/if:interface", NS):
            name = item.findtext("if:name", "", NS)
            self._interfaces[name] = item.findtext("if:description", "", NS)


class FakeIosLegacy(FakeNetconfDevice):
    """Altes IOS-NETCONF: XML-Hülle um CLI-Text."""

    def __init__(self) -> None:
        super().__init__()
        self._interfaces = {"FastEthernet0/0": "WAN", "FastEthernet0/1": "LAN"}

    def get_config(self, source: str) -> FakeReply:
        lines: list[str] = []
        for name, description in self._interfaces.items():
            lines.append(f"interface {name}")
            if description:
                lines.append(f" description {description}")
            lines.append("!")
        cmds = "".join(f"<cmd>{escape(line)}</cmd>" for line in lines)
        return FakeReply(
            f'<data xmlns="{NC_URI}"><cli-config-data>{cmds}</cli-config-data></data>'
        )

    def get(self, filter: tuple[str, str]) -> FakeReply:
        text = (
            "-------------------------\n"
            "Device ID: access-sw7\n"
            "Interface: FastEthernet0/1,  Port ID (outgoing port): GigabitEthernet0/24\n"
        )
        return FakeReply(
            f'<data xmlns="{NC_URI}"><cli-oper-data-block><item>'
            f"<exec>show cdp neighbors detail</exec><response>{escape(text)}</response>"
            f"</item></cli-oper-data-block></data>"
        )

    def edit_config(self, target: str, config: str) -> None:
        current = ""
        for cmd in ET.fromstring(config).iterfind(".//nc:cmd", NS):
            line = (cmd.text or "").strip()
            if line.startswith("interface "):
                current = line.removeprefix("interface ")
                self._interfaces.setdefault(current, "")
            elif line.startswith("description "):
                self._interfaces[current] = line.removeprefix("description ")
            elif line == "no description":
                self._interfaces[current] = ""


class FakeResponse:
    """Wie eine Antwort von httpx."""

    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict[str, Any]:
        return self._data


class FakeHttpClient:
    """Verhält sich wie httpx.Client."""

    def __init__(self, **params: Any) -> None:
        print(f"  HTTP client für {params['base_url']}")

    def get(self, path: str) -> FakeResponse:
        if path != "cmdb/system/interface":
            raise LookupError(f"Unbekannter Pfad: {path}")
        return FakeResponse(
            {
                "results": [
                    {"name": "port1", "description": "Internet"},
                    {"name": "port2", "description": "DMZ"},
                ]
            }
        )

    def close(self) -> None:
        print("  HTTP client geschlossen")


# ---------------------------------------------------------------- Anwendung
def report(name: str, device: Device) -> None:
    print(f"\n== {name} ==")
    for item in [*device.get_interfaces(), *device.get_neighbors()]:
        print(f"  {item}")


def main() -> None:
    xe_session = NcclientSession(
        manager.connect,
        host=os.environ["IOSXE_HOST"],
        port=830,
        username=os.environ["IOSXE_USER"],
        password=os.environ["IOSXE_PASSWORD"],
        device_params={"name": "iosxe"},
    )
    old_session = NcclientSession(FakeIosLegacy().connect, host="192.0.2.2", port=22)
    forti_session = HttpxSession(
        FakeHttpClient,
        base_url="https://192.0.2.10/api/v2/",
        headers={"Authorization": "Bearer DEMO-TOKEN"},
        timeout=30,
    )

    with (
        CiscoXe(xe_session) as xe,
        CiscoLegacy(old_session) as old,
        Fortigate(forti_session) as firewall,
    ):
        report("xe-router", xe)
        report("old-router", old)
        report("firewall", firewall)

        print("\n== Beschreibung ändern ==")
        xe.edit_interface(Interface("GigabitEthernet2", "Server & Storage"))
        old.edit_interface(Interface("FastEthernet0/1", "Buero"))
        report("xe-router", xe)
        report("old-router", old)


if __name__ == "__main__":
    main()
