"""Sovereignty monitor: does the service talk to anything outside this machine?

    uv run python -m sovereignty.egress_monitor --pid 12345 --children --seconds 60

It polls the operating system's list of network sockets (`lsof`) for the watched processes and reports any
connection whose remote end is not this machine. Only loopback is allowed by default: a connection to a
private LAN address is still a connection to another machine, so it is flagged unless explicitly allowed.

What this can and cannot see:
  * It sees sockets that exist at the moment of a poll. A connection opened and closed between two polls
    is missed, so a clean report is evidence, not proof. The final run adds a packet capture (`tcpdump`,
    which needs administrator rights) as ground truth.
  * It does not see DNS lookups made by the system resolver, because those are not owned by the process.
  * It lists only processes of the current user, which is where the service and the collector run.
"""

from __future__ import annotations

import argparse
import ipaddress
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

PEERLESS_STATES = {"LISTEN", "CLOSED", "IDLE", "BOUND"}  # TCP states in which no peer is attached


@dataclass(frozen=True)
class Connection:
    pid: int
    command: str
    proto: str
    local: str
    remote: str | None
    state: str | None

    def describe(self) -> str:
        peer = f" -> {self.remote}" if self.remote else ""
        return f"{self.command}[{self.pid}] {self.proto} {self.local}{peer} {self.state or ''}".rstrip()


def parse_lsof(text: str) -> list[Connection]:
    """Parse `lsof -F pcfPntT` output. A 'p' line starts a process, an 'f' line starts one socket."""
    out: list[Connection] = []
    pid, command = 0, ""
    fd: dict[str, str] = {}

    def flush() -> None:
        if fd.get("n"):
            name = fd["n"]
            local, _, remote = name.partition("->")
            out.append(Connection(pid, command, fd.get("P", "?"), local, remote or None, fd.get("state")))
        fd.clear()

    for line in text.splitlines():
        if not line:
            continue
        key, value = line[0], line[1:]
        if key == "p":
            flush()
            pid, command = int(value), ""
        elif key == "c":
            command = value
        elif key == "f":
            flush()
        elif key in ("P", "n"):
            fd[key] = value
        elif key == "T" and value.startswith("ST="):
            fd["state"] = value[3:]
    flush()
    return out


def host_of(endpoint: str) -> str:
    """'1.2.3.4:443' -> '1.2.3.4';  '[fe80::1]:443' -> 'fe80::1';  '*:80' -> '*'."""
    host = endpoint.rsplit(":", 1)[0]
    return host[1:-1] if host.startswith("[") and host.endswith("]") else host


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_allowed(remote_host: str, allow: Iterable[str]) -> bool:
    if is_loopback(remote_host):
        return True
    try:
        addr = ipaddress.ip_address(remote_host)
    except ValueError:
        return remote_host in set(allow)
    return any(addr in ipaddress.ip_network(a, strict=False) for a in allow if _is_network(a))


def _is_network(text: str) -> bool:
    try:
        ipaddress.ip_network(text, strict=False)
        return True
    except ValueError:
        return False


def port_of(endpoint: str) -> str:
    """'1.2.3.4:443' -> '443';  '[::1]:8000' -> '8000';  '*:80' -> '80'."""
    return endpoint.rsplit(":", 1)[-1]


def listening_ports(conns: Iterable[Connection]) -> set[tuple[int, str]]:
    """(process, port) for every socket a watched process is listening on."""
    return {(c.pid, port_of(c.local)) for c in conns if (c.state or "").upper() == "LISTEN"}


def _outside_peers(conns: Iterable[Connection], allow: Sequence[str]) -> list[Connection]:
    return [
        c
        for c in conns
        if c.remote is not None and (c.state or "").upper() not in PEERLESS_STATES and not is_allowed(host_of(c.remote), allow)
    ]


def inbound_clients(conns: Iterable[Connection], allow: Sequence[str] = ()) -> list[Connection]:
    """Connections another machine opened to one of the service's own listening ports: a client asking the service
    something (in a container, the host reaches it through the bridge network). Not egress, reported separately."""
    conns = list(conns)
    ports = listening_ports(conns)
    return [c for c in _outside_peers(conns, allow) if (c.pid, port_of(c.local)) in ports]


def violations(conns: Iterable[Connection], allow: Sequence[str] = ()) -> list[Connection]:
    """Connections to a peer that is neither loopback nor allowlisted, other than clients that connected in to a
    port the service listens on. These are the connections the service itself opened to another machine."""
    conns = list(conns)
    ports = listening_ports(conns)
    return [c for c in _outside_peers(conns, allow) if (c.pid, port_of(c.local)) not in ports]


def exposed_listeners(conns: Iterable[Connection]) -> list[Connection]:
    """Sockets waiting for connections on an address other machines can reach (e.g. 0.0.0.0).
    Not egress, but it means the service is reachable from the network."""
    found = []
    for c in conns:
        listening = (c.state or "").upper() == "LISTEN" or (c.proto == "UDP" and c.remote is None)
        host = host_of(c.local)
        if listening and c.proto == "TCP" and not is_loopback(host):
            found.append(c)
    return found


def process_tree(pids: Iterable[int], ps_output: str | None = None) -> set[int]:
    """The given processes and all their descendants."""
    if ps_output is None:
        ps_output = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, timeout=10).stdout
    children: dict[int, list[int]] = {}
    for line in ps_output.splitlines():
        parts = line.split()
        if len(parts) == 2:
            children.setdefault(int(parts[1]), []).append(int(parts[0]))
    seen, stack = set(), list(pids)
    while stack:
        p = stack.pop()
        if p not in seen:
            seen.add(p)
            stack.extend(children.get(p, []))
    return seen


def run_lsof(pids: Sequence[int] | None = None) -> str:
    cmd = ["lsof", "-nP", "-i", "-F", "pcfPntT"]
    if pids:
        cmd = ["lsof", "-nP", "-a", "-p", ",".join(map(str, sorted(pids))), "-i", "-F", "pcfPntT"]
    # lsof exits 1 when nothing matches; that is an empty result, not a failure.
    return subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout


@dataclass
class Report:
    seconds: float
    polls: int
    connections_seen: int
    violations: list[Connection] = field(default_factory=list)
    listeners: list[Connection] = field(default_factory=list)
    inbound: list[Connection] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.violations


class EgressMonitor:
    def __init__(
        self,
        pids: Sequence[int],
        *,
        include_children: bool = True,
        allow: Sequence[str] = (),
        runner: Callable[[Sequence[int] | None], str] = run_lsof,
        tree: Callable[[Iterable[int]], set[int]] = process_tree,
    ):
        self.pids, self.include_children, self.allow = list(pids), include_children, list(allow)
        self._runner, self._tree = runner, tree

    def poll(self) -> list[Connection]:
        watched = self._tree(self.pids) if self.include_children else set(self.pids)
        return [c for c in parse_lsof(self._runner(sorted(watched))) if c.pid in watched]

    def watch(
        self,
        seconds: float,
        interval: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> Report:
        """Poll for `seconds`; every distinct offending connection is reported once."""
        start, polls, seen = clock(), 0, 0
        bad: dict[tuple, Connection] = {}
        exposed: dict[tuple, Connection] = {}
        inbound: dict[tuple, Connection] = {}
        while True:
            conns = self.poll()
            polls += 1
            seen = max(seen, len(conns))
            for c in violations(conns, self.allow):
                bad.setdefault((c.pid, c.proto, c.local, c.remote), c)
            for c in exposed_listeners(conns):
                exposed.setdefault((c.pid, c.proto, c.local), c)
            for c in inbound_clients(conns, self.allow):
                inbound.setdefault((c.pid, c.proto, c.local, c.remote), c)
            if clock() - start >= seconds:
                break
            sleep(interval)
        return Report(clock() - start, polls, seen, list(bad.values()), list(exposed.values()), list(inbound.values()))


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pid", type=int, nargs="+", required=True, help="process id(s) to watch")
    ap.add_argument("--children", action="store_true", help="also watch every descendant process")
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--allow", nargs="*", default=[], help="extra allowed peers: IP addresses or CIDR ranges")
    a = ap.parse_args(argv)

    report = EgressMonitor(a.pid, include_children=a.children, allow=a.allow).watch(a.seconds, a.interval)
    print(
        f"watched {a.pid}{' and children' if a.children else ''} for {report.seconds:.0f}s: "
        f"{report.polls} polls, up to {report.connections_seen} sockets open at once"
    )
    for c in report.violations:
        print(f"  VIOLATION  {c.describe()}")
    for c in report.listeners:
        print(f"  warning    listening on a network-reachable address: {c.describe()}")
    for c in report.inbound:
        print(f"  inbound    a client from another machine connected to the service: {c.describe()}")
    print(
        "result: "
        + (
            "clean, no connection to anything but this machine"
            if report.clean
            else f"{len(report.violations)} offending connection(s)"
        )
    )
    return 0 if report.clean else 1


if __name__ == "__main__":
    sys.exit(main())
