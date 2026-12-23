"""Run all three A2A servers together and stop them with Ctrl+C."""

import signal
import socket
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlsplit

from travel_a2a.config import host_bind

# The specialists always stay on this machine. The Host comes last because it reads their Agent Cards.
SPECIALISTS: tuple[tuple[str, str], ...] = (
    ("travel_a2a.bookings.server", "http://127.0.0.1:9001"),
    ("travel_a2a.support.server", "http://127.0.0.1:9002"),
)
HOST_MODULE: str = "travel_a2a.host.server"
CARD_PATH: str = "/.well-known/agent-card.json"
# Addresses that listen on every interface can be reached through 127.0.0.1 from this machine.
WILDCARD_HOSTS: frozenset[str] = frozenset({"", "0.0.0.0", "::"})
# Imports alone can take over a minute on a small shared CPU, and the first start also embeds the
# support cases. A server that crashes is still reported at once.
READY_TIMEOUT_SECONDS: float = 300.0


def _start(module: str) -> subprocess.Popen[bytes]:
    """Start a server module as a child Python process.

    :param module: Dotted Python module path to run with ``-m``.
    :return: Running child process handle.
    """
    return subprocess.Popen([sys.executable, "-B", "-m", module])


def _wait_until_ready(module: str, url: str, proc: subprocess.Popen[bytes]) -> None:
    """Wait until a server returns its Agent Card.

    :param module: Module name, used in error messages.
    :param url: Base URL of the server.
    :param proc: Child process expected to serve the URL.
    :return: None.
    :raises SystemExit: If the server stops or is not ready in time.
    """
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"{module} stopped during startup. See its output above.")
        try:
            with urllib.request.urlopen(url + CARD_PATH, timeout=1.0):
                return
        except OSError:
            time.sleep(0.25)
    raise SystemExit(f"{module} was not ready after {READY_TIMEOUT_SECONDS:.0f}s.")


def _check_port_free(url: str) -> None:
    """Stop early when another process already uses a server's port.

    :param url: Base URL of the server.
    :return: None.
    :raises SystemExit: If something is already listening there.
    """
    address = urlsplit(url)
    with socket.socket() as probe:
        if probe.connect_ex((address.hostname, address.port)) == 0:
            raise SystemExit(
                f"Port {address.port} is already in use. Stop that server first."
            )


def _stop_all(processes: list[subprocess.Popen[bytes]]) -> None:
    """Terminate all running child processes cleanly.

    :param processes: Child process handles to stop.
    :return: None.
    """
    for proc in processes:
        if proc.poll() is None:
            proc.terminate()
    deadline = time.monotonic() + 5.0
    for proc in processes:
        if proc.poll() is None:
            remaining = max(0.0, deadline - time.monotonic())
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                proc.kill()


def main() -> None:
    """Start Bookings, Support, and Host servers, then stop all on exit.

    The Host address comes from ``HOST`` and ``PORT`` (see ``travel_a2a.config.host_bind``).

    :return: None.
    :raises SystemExit: If a port is taken or a server stops unexpectedly.
    """
    bind_host, bind_port = host_bind()
    probe_host = "127.0.0.1" if bind_host in WILDCARD_HOSTS else bind_host
    host = (HOST_MODULE, f"http://{probe_host}:{bind_port}")
    for _, url in (*SPECIALISTS, host):
        _check_port_free(url)
    processes: list[subprocess.Popen[bytes]] = []

    def _handle_signal(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        for module, _ in SPECIALISTS:
            processes.append(_start(module))

        for (module, url), proc in zip(SPECIALISTS, processes, strict=True):
            _wait_until_ready(module, url, proc)

        host_module, host_url = host
        processes.append(_start(host_module))
        _wait_until_ready(host_module, host_url, processes[-1])
        print(f"All servers running. Web UI: {host_url}/ (Press Ctrl+C to stop)")

        while True:
            for (module, _), proc in zip((*SPECIALISTS, host), processes, strict=True):
                if proc.poll() is not None:
                    raise SystemExit(f"{module} stopped. Stopping the others.")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping all servers...")
    finally:
        _stop_all(processes)


if __name__ == "__main__":
    main()
