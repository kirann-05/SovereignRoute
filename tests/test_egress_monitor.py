import os
import shutil
import socket
import subprocess
import sys

import pytest

from sovereignty.egress_monitor import (
    Connection,
    EgressMonitor,
    exposed_listeners,
    host_of,
    inbound_clients,
    is_allowed,
    is_loopback,
    parse_lsof,
    process_tree,
    violations,
)

# The shape of real `lsof -F pcfPntT` output: p=process, c=command, f=descriptor, P=protocol, n=address, T..=state.
SAMPLE = """\
p100
cpython
f5
tIPv4
PTCP
n127.0.0.1:8000->127.0.0.1:51000
TST=ESTABLISHED
TQR=0
TQS=0
f6
tIPv4
PTCP
n127.0.0.1:8000
TST=LISTEN
f7
tIPv4
PTCP
n10.0.0.5:51234->93.184.216.34:443
TST=ESTABLISHED
f8
tIPv6
PTCP
n[::1]:8000->[::1]:51001
TST=ESTABLISHED
p200
cchrome
f9
tIPv4
PUDP
n192.168.1.4:5353->224.0.0.251:5353
f10
tIPv4
PTCP
n*:9000
TST=LISTEN
f11
tIPv6
PTCP
n[2001:db8::1]:50000->[2001:db8::2]:443
TST=ESTABLISHED
"""


def conn(remote, state="ESTABLISHED", proto="TCP", local="127.0.0.1:1", pid=1):
    return Connection(pid, "x", proto, local, remote, state)


def test_parser_reads_processes_sockets_states_and_both_address_families():
    cs = parse_lsof(SAMPLE)
    assert [(c.pid, c.command) for c in cs] == [(100, "python")] * 4 + [(200, "chrome")] * 3
    first = cs[0]
    assert (first.proto, first.local, first.remote, first.state) == ("TCP", "127.0.0.1:8000", "127.0.0.1:51000", "ESTABLISHED")
    assert cs[1].remote is None and cs[1].state == "LISTEN"  # a listening socket has no peer
    assert cs[3].local == "[::1]:8000" and cs[3].remote == "[::1]:51001"
    assert cs[4].proto == "UDP" and cs[4].state is None


def test_the_parser_ignores_empty_output():
    assert parse_lsof("") == [] and parse_lsof("\n\n") == []


@pytest.mark.parametrize(
    "endpoint, host",
    [
        ("1.2.3.4:443", "1.2.3.4"),
        ("[fe80::1]:443", "fe80::1"),
        ("*:80", "*"),
        ("[::1]:8000", "::1"),
    ],
)
def test_host_extraction(endpoint, host):
    assert host_of(endpoint) == host


@pytest.mark.parametrize(
    "host, loopback",
    [
        ("127.0.0.1", True),
        ("127.1.2.3", True),
        ("::1", True),
        ("localhost", True),
        ("10.0.0.5", False),
        ("192.168.1.4", False),
        ("93.184.216.34", False),
        ("*", False),
        ("fe80::1", False),
    ],
)
def test_loopback_detection(host, loopback):
    assert is_loopback(host) is loopback


def test_only_connections_leaving_the_machine_are_violations():
    found = violations(parse_lsof(SAMPLE))
    assert {(c.pid, host_of(c.remote)) for c in found} == {(100, "93.184.216.34"), (200, "224.0.0.251"), (200, "2001:db8::2")}


def test_a_private_lan_address_is_still_another_machine():
    assert violations([conn("192.168.1.20:22")]) and violations([conn("10.1.1.1:5432")])


def test_listeners_and_closed_sockets_are_not_egress():
    assert violations([conn(None, "LISTEN"), conn("8.8.8.8:53", "CLOSED"), conn("8.8.8.8:53", "LISTEN")]) == []


def test_the_allowlist_takes_addresses_and_ranges():
    assert violations([conn("10.0.0.7:5432")], allow=["10.0.0.0/24"]) == []
    assert violations([conn("10.0.0.7:5432")], allow=["10.0.0.7"]) == []
    assert violations([conn("10.0.1.7:5432")], allow=["10.0.0.0/24"])
    assert is_allowed("db.internal", ["db.internal"]) and not is_allowed("db.internal", ["other"])


def test_a_client_connecting_in_to_the_services_port_is_inbound_not_egress():
    """In a container the host reaches the service through the bridge network, so a request looks like a peer on
    another machine. It arrived on the port the service listens on: a client, not the service reaching out."""
    listen = conn(None, "LISTEN", local="*:8000")
    client = conn("192.168.107.1:51932", local="192.168.107.2:8000")
    reaching_out = conn("142.250.1.1:443", local="192.168.107.2:40000")
    assert violations([listen, client]) == [] and inbound_clients([listen, client]) == [client]
    assert violations([listen, client, reaching_out]) == [reaching_out]
    # Without the listening socket in view, the same connection cannot be told apart, so it stays a violation.
    assert violations([client]) == [client] and inbound_clients([client]) == []
    # The port must be one this process listens on, not another process's.
    assert violations([conn(None, "LISTEN", local="*:8000", pid=2), client]) == [client]


def test_a_service_bound_to_all_interfaces_is_flagged_as_reachable_from_the_network():
    exposed = exposed_listeners(parse_lsof(SAMPLE))
    assert [(c.pid, c.local) for c in exposed] == [(200, "*:9000")]  # 127.0.0.1:8000 is fine


def test_process_tree_includes_all_descendants():
    ps = "1 0\n10 1\n11 10\n12 11\n20 1\n21 20\n"
    assert process_tree([10], ps) == {10, 11, 12} and process_tree([10, 20], ps) == {10, 11, 12, 20, 21}
    assert process_tree([99], ps) == {99}


def test_a_real_child_process_is_found_in_the_tree():
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    try:
        assert child.pid in process_tree([os.getpid()])
    finally:
        child.kill()
        child.wait()


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_watching_reports_each_offender_once_and_counts_polls():
    clock = FakeClock()
    mon = EgressMonitor([100], runner=lambda pids: SAMPLE, tree=lambda pids: {100})
    report = mon.watch(5, 1, clock=clock.now, sleep=clock.sleep)
    assert report.polls == 6 and not report.clean
    assert [(c.pid, host_of(c.remote)) for c in report.violations] == [(100, "93.184.216.34")]


def test_the_monitor_only_looks_at_the_watched_processes():
    clock = FakeClock()
    report = EgressMonitor([200], runner=lambda pids: SAMPLE, tree=lambda pids: {200}).watch(
        1, 1, clock=clock.now, sleep=clock.sleep
    )
    assert {c.pid for c in report.violations} == {200}


def test_a_quiet_process_gives_a_clean_report():
    clock = FakeClock()
    quiet = "p100\ncpython\nf5\ntIPv4\nPTCP\nn127.0.0.1:8000->127.0.0.1:51000\nTST=ESTABLISHED\n"
    report = EgressMonitor([100], runner=lambda pids: quiet, tree=lambda pids: {100}).watch(
        2, 1, clock=clock.now, sleep=clock.sleep
    )
    assert report.clean and report.connections_seen == 1


@pytest.mark.skipif(shutil.which("lsof") is None, reason="needs lsof")
def test_against_the_real_operating_system_a_loopback_conversation_is_clean():
    """Open a real TCP connection between two sockets in this process and watch this process."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    client = socket.create_connection(("127.0.0.1", port))
    accepted, _ = server.accept()
    try:
        report = EgressMonitor([os.getpid()], include_children=False).watch(0, 0)
        mine = [
            c
            for c in EgressMonitor([os.getpid()], include_children=False).poll()
            if f":{port}" in c.local or f":{port}" in (c.remote or "")
        ]
        assert len(mine) >= 2, "lsof should show both ends of the loopback connection"
        assert report.clean and report.connections_seen >= 2
    finally:
        for s in (client, accepted, server):
            s.close()
