from typing import Any


class IosDummySession:
    def __init__(self, **params: Any) -> None:
        self._params = params
        self._conn: Any = None

    def open(self) -> None:
        print("IosDummySession is now open!")

    def close(self) -> None:
        print("IosDummySession is now closed")

    def get_config(self) -> Any:
        return "get_config: is some ios dummy config dude!"

    def get(self, subtree: str) -> Any:
        return "get_config: is some ios dummy config dude!"

    def edit_config(self, config: str) -> None:
        pass
