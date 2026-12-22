from typing import Any

from scrapli_netconf.driver import NetconfDriver

NC_DATA = "{urn:ietf:params:xml:ns:netconf:base:1.0}data"


class ScrapliSession:
    def __init__(self, **params: Any) -> None:
        self._params = params
        self._conn: Any = None

    def open(self) -> None:
        if self._conn is None or not self._conn.isalive():
            conn = NetconfDriver(**self._params)
            conn.open()
            self._conn = conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _data(self, response: Any) -> Any:
        response.raise_for_status()
        return response.xml_result.find(NC_DATA)

    def get_config(self) -> Any:
        return self._data(self._conn.get_config(source="running"))

    def get(self, subtree: str) -> Any:
        return self._data(self._conn.get(filter_=subtree, filter_type="subtree"))

    def edit_config(self, config: str) -> None:
        self._conn.edit_config(config=config, target="running").raise_for_status()
