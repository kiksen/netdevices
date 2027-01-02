"""Exceptions raised by netdevices."""


class NetdeviceError(Exception):
    """Base class of all netdevices errors."""


class NetdeviceConnectionError(NetdeviceError, ConnectionError):
    """The connection to the device could not be established or broke down."""


class NetdeviceAuthenticationError(NetdeviceError):
    """The device rejected the login."""


class NetdeviceTimeoutError(NetdeviceError, TimeoutError):
    """The device did not answer in time."""


class NetdeviceNotOpenError(NetdeviceError):
    """A request was made without an open session."""


class NetdeviceRpcError(NetdeviceError):
    """The device answered with an RPC error."""


class NetdeviceReplyError(NetdeviceError):
    """The reply of the device is unusable."""


class NetdeviceTimerPendingError(NetdeviceError):
    """A revert timer is running, or the device could not say that none is."""
