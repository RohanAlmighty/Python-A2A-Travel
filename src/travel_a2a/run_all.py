"""Run all three A2A servers in one process and stop them with Ctrl+C.

The agents still talk to each other over A2A on their own ports. Sharing one process loads the large
libraries once instead of three times, so the app fits on small servers.
"""

import signal
import socket
import threading
import time
from collections.abc import Callable

import uvicorn

from travel_a2a.bookings import server as bookings
from travel_a2a.config import host_bind
from travel_a2a.host import server as host
from travel_a2a.support import server as support

# Addresses that listen on every interface can be reached through 127.0.0.1 from this machine.
WILDCARD_HOSTS: frozenset[str] = frozenset({"", "0.0.0.0", "::"})
STOP_TIMEOUT_SECONDS: float = 5.0


def _check_port_free(address: str, port: int) -> None:
    """Stop early when another process already uses a server's port.

    :param address: Address to probe.
    :param port: Port to probe.
    :return: None.
    :raises SystemExit: If something is already listening there.
    """
    with socket.socket() as probe:
        if probe.connect_ex((address, port)) == 0:
            raise SystemExit(f"Port {port} is already in use. Stop that server first.")


def _start(name: str, server: uvicorn.Server) -> threading.Thread:
    """Run a server in its own thread and event loop, and wait until it accepts requests.

    :param name: Agent name, used in error messages.
    :param server: Server to run.
    :return: Thread running the server.
    :raises SystemExit: If the server stops during startup.
    """
    # Daemon, so a request that is still running cannot keep the process alive after Ctrl+C.
    thread = threading.Thread(target=server.run, name=name, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise SystemExit(f"{name} stopped during startup. See its output above.")
        time.sleep(0.1)
    return thread


def _stop_all(running: list[tuple[uvicorn.Server, threading.Thread]]) -> None:
    """Ask every server to shut down and wait briefly for them to finish.

    :param running: Servers and the threads running them.
    :return: None.
    """
    for server, _ in running:
        server.should_exit = True
    deadline = time.monotonic() + STOP_TIMEOUT_SECONDS
    for _, thread in running:
        thread.join(timeout=max(0.0, deadline - time.monotonic()))


def main() -> None:
    """Start Bookings, Support, and Host servers, then stop all on exit.

    The Host address comes from ``HOST`` and ``PORT`` (see ``travel_a2a.config.host_bind``).

    :return: None.
    :raises SystemExit: If a port is taken or a server stops unexpectedly.
    """
    bind_host, bind_port = host_bind()
    host_address = "127.0.0.1" if bind_host in WILDCARD_HOSTS else bind_host
    _check_port_free(bookings.BOOKINGS_HOST, bookings.BOOKINGS_PORT)
    _check_port_free(support.SUPPORT_HOST, support.SUPPORT_PORT)
    _check_port_free(host_address, bind_port)

    def _handle_signal(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    # The Host comes last because it reads the Agent Cards of the other two.
    agents: tuple[tuple[str, Callable[[], uvicorn.Server]], ...] = (
        ("Bookings", bookings.create_server),
        ("Support", support.create_server),
        ("Host", host.create_server),
    )
    running: list[tuple[uvicorn.Server, threading.Thread]] = []
    try:
        for name, create_server in agents:
            server = create_server()
            running.append((server, _start(name, server)))
        print(
            f"All servers running. Web UI: http://{host_address}:{bind_port}/ (Press Ctrl+C to stop)",
            flush=True,
        )
        while True:
            for _, thread in running:
                if not thread.is_alive():
                    raise SystemExit(f"{thread.name} stopped. Stopping the others.")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping all servers...")
    finally:
        _stop_all(running)


if __name__ == "__main__":
    main()
