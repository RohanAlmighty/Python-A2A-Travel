"""Run all three A2A servers together and stop them with Ctrl+C."""

import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

SPECIALISTS = (
    ("travel_a2a.bookings.server", "http://127.0.0.1:9001/.well-known/agent-card.json"),
    ("travel_a2a.support.server", "http://127.0.0.1:9002/.well-known/agent-card.json"),
)
HOST_MODULE = "travel_a2a.host.server"
READY_TIMEOUT_SECONDS = 20.0


def _start(module: str) -> subprocess.Popen[bytes]:
    """Start a server module as a child Python process.

    :param module: Dotted Python module path to run with ``-m``.
    :returns: Running child process handle.
    """
    return subprocess.Popen([sys.executable, "-B", "-m", module])


def _wait_for_card(url: str, proc: subprocess.Popen[bytes], timeout: float) -> bool:
    """Wait until an Agent Card endpoint responds with HTTP 200.

    :param url: Agent Card URL to poll.
    :param proc: Child process expected to serve the URL.
    :param timeout: Maximum seconds to wait.
    :returns: ``True`` if the server became ready, ``False`` otherwise.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=1.0) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.25)
    return False


def _stop_all(processes: list[subprocess.Popen[bytes]]) -> None:
    """Terminate all running child processes cleanly.

    :param processes: Child process handles to stop.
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
    """Start Bookings, Support, and Host servers, then stop all on exit."""
    processes: list[subprocess.Popen[bytes]] = []

    def _handle_signal(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        for module, _ in SPECIALISTS:
            processes.append(_start(module))

        for (module, url), proc in zip(SPECIALISTS, processes, strict=True):
            if not _wait_for_card(url, proc, READY_TIMEOUT_SECONDS):
                print(f"Timed out waiting for {module} at {url}", file=sys.stderr)
                sys.exit(1)

        processes.append(_start(HOST_MODULE))
        print(
            "All servers running. Web UI: http://127.0.0.1:8000/ (Press Ctrl+C to stop)"
        )

        while True:
            for proc in processes:
                if proc.poll() is not None:
                    sys.exit(proc.returncode or 0)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping all servers...")
    finally:
        _stop_all(processes)


if __name__ == "__main__":
    main()
