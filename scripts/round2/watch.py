"""Memory watchdog for model jobs: stop the command if its memory, system swap or free memory crosses a limit.

Usage: watch.py LIMIT_GB LOG -- command...
"""

import re
import subprocess
import sys
import time

limit, log, cmd = float(sys.argv[1]), sys.argv[2], sys.argv[4:]


def sh(c):
    return subprocess.run(c, capture_output=True, text=True).stdout


def swap():
    return float(re.search(r"used = ([\d.]+)M", sh(["sysctl", "vm.swapusage"])).group(1)) / 1024


def free():
    return int(re.search(r"free percentage: (\d+)%", sh(["memory_pressure"])).group(1))


def mem(pid):
    v = sh(["top", "-l", "1", "-pid", str(pid), "-stats", "mem"]).strip().splitlines()[-1].strip().rstrip("+-")
    m = re.match(r"([\d.]+)([KMG])", v)
    return float(m.group(1)) * {"K": 1 / 1048576, "M": 1 / 1024, "G": 1}[m.group(2)] if m else 0.0


s0 = swap()
peak = 0.0
last = 0
with open(log, "a") as fh:
    p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT)
    t0 = time.time()
    low = 0
    while p.poll() is None:
        time.sleep(4)
        m, s, f = mem(p.pid), swap(), free()
        peak = max(peak, m)
        if time.time() - last > 30:
            print(
                f"[watch] t={time.time() - t0:.0f}s mem={m:.2f}GB swap={s:.2f}GB (start {s0:.2f}) free={f}%", file=fh, flush=True
            )
            last = time.time()
        low = low + 1 if f < 12 else 0
        why = (
            f"memory {m:.1f}GB > {limit}"
            if m > limit
            else f"swap grew {s - s0:.1f}GB"
            if s - s0 > 1.5
            else "free memory < 12%"
            if low >= 3
            else None
        )
        if why:
            p.terminate()
            time.sleep(5)
            p.kill()
            print(f"[watch] KILLED: {why}", file=fh, flush=True)
            sys.exit(99)
    print(f"[watch] exit={p.returncode} peak={peak:.2f}GB seconds={time.time() - t0:.0f}", file=fh, flush=True)
    sys.exit(p.returncode)
