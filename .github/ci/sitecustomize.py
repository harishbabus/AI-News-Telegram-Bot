"""Block DNS and socket connections in the application test process."""

import socket
import sys
from typing import NoReturn


def _deny_network(*args: object, **kwargs: object) -> NoReturn:
    raise RuntimeError("Outbound networking is disabled during CI tests.")


def _deny_network_audit(event: str, args: tuple[object, ...]) -> None:
    if event in {"socket.connect", "socket.connect_ex", "socket.getaddrinfo"}:
        raise RuntimeError("Outbound networking is disabled during CI tests.")


sys.addaudithook(_deny_network_audit)
setattr(socket, "getaddrinfo", _deny_network)
setattr(socket, "create_connection", _deny_network)
setattr(socket.socket, "connect", _deny_network)
setattr(socket.socket, "connect_ex", _deny_network)
