"""Cross-platform system stats (CPU / memory / network / disk / uptime)."""
from __future__ import annotations

import os
import re
import shutil
import sys
import subprocess
import time
from typing import Dict, Optional


IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"


def _run(cmd: str) -> str:
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return ""


class SysInfo:
    def __init__(self) -> None:
        self.cores = os.cpu_count() or 4
        self._last_net = self._net_bytes()
        self._last_t = time.time()
        self._cpu: Optional[float] = None
        self._cpu_t = 0.0

    # -- cpu -----------------------------------------------------------
    def cpu(self) -> float:
        now = time.time()
        if self._cpu is not None and now - self._cpu_t < 2.0:
            return self._cpu
        if IS_WIN:
            m = re.search(r"LoadPercentage=(\d+)", _run("wmic cpu get loadpercentage /value"))
            value = float(m.group(1)) if m else 0.0
        elif IS_MAC:
            m = re.search(r"([\d.]+)% user,\s*([\d.]+)% sys", _run("top -l 1 -n 0"))
            value = float(m.group(1)) + float(m.group(2)) if m else 0.0
        else:
            value = self._linux_cpu()
        self._cpu, self._cpu_t = value, now
        return value

    def _linux_cpu(self) -> float:
        try:
            with open("/proc/stat") as f:
                parts = [int(x) for x in f.readline().split()[1:]]
            idle = parts[3] + parts[4]
            total = sum(parts)
            prev = getattr(self, "_proc_stat", None)
            self._proc_stat = (idle, total)
            if not prev:
                return 0.0
            di, dt = idle - prev[0], total - prev[1]
            return 100.0 * (1 - di / dt) if dt > 0 else 0.0
        except Exception:
            return 0.0

    # -- memory --------------------------------------------------------
    def mem(self) -> float:
        if IS_WIN:
            out = _run("wmic OS get FreePhysicalMemory,TotalVisibleMemorySize /value")
            vals = dict(re.findall(r"(\w+)=(\d+)", out))
            total = int(vals.get("TotalVisibleMemorySize", 0))
            free = int(vals.get("FreePhysicalMemory", 0))
            return 100.0 * (total - free) / total if total else 0.0
        if IS_MAC:
            total = int(_run("sysctl -n hw.memsize").strip() or 0)
            page = int(re.search(r"page size of (\d+)", _run("vm_stat")).group(1))
            vals = {}
            for line in _run("vm_stat").splitlines():
                m = re.match(r"(.+?):\s+(\d+)\.", line)
                if m:
                    vals[m.group(1).strip()] = int(m.group(2))
            used = vals.get("Pages active", 0) + vals.get("Pages wired down", 0) + \
                vals.get("Pages occupied by compressor", 0)
            return 100.0 * used * page / total if total else 0.0
        try:
            info = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    info[k] = int(v.split()[0])
            total = info.get("MemTotal", 0)
            avail = info.get("MemAvailable", info.get("MemFree", 0))
            return 100.0 * (total - avail) / total if total else 0.0
        except Exception:
            return 0.0

    # -- network -------------------------------------------------------
    def _net_bytes(self):
        down = up = 0
        if IS_WIN:
            for line in _run("netstat -e").splitlines():
                f = line.split()
                if len(f) >= 3 and f[0].lower() == "bytes":
                    down, up = int(f[1]), int(f[2])
                    break
            return down, up
        if IS_MAC:
            for line in _run("netstat -ibn").splitlines()[1:]:
                f = line.split()
                if len(f) < 10 or not f[2].startswith("<Link") or f[0].startswith("lo"):
                    continue
                down += int(f[6])
                up += int(f[9])
        else:
            try:
                with open("/proc/net/dev") as f:
                    for line in f.readlines()[2:]:
                        name, rest = line.split(":", 1)
                        if name.strip() == "lo":
                            continue
                        cols = rest.split()
                        down += int(cols[0])
                        up += int(cols[8])
            except Exception:
                pass
        return down, up

    def net(self):
        down, up = self._net_bytes()
        now = time.time()
        dt = max(0.2, now - self._last_t)
        pd, pu = self._last_net
        self._last_net, self._last_t = (down, up), now
        return max(0, down - pd) / dt, max(0, up - pu) / dt

    # -- misc ----------------------------------------------------------
    def disk(self) -> float:
        try:
            u = shutil.disk_usage("/")
            return 100.0 * u.used / u.total
        except Exception:
            return 0.0

    def uptime(self) -> str:
        try:
            if IS_WIN:
                m = re.search(r"(\d{14})", _run("wmic os get lastbootuptime /value"))
                if not m:
                    return "--"
                boot = time.mktime(time.strptime(m.group(1), "%Y%m%d%H%M%S"))
                secs = max(0, int(time.time() - boot))
            elif IS_MAC:
                m = re.search(r"sec = (\d+)", _run("sysctl -n kern.boottime"))
                secs = int(m.group(1)) if m else 0
                secs = max(0, int(time.time()) - secs)
            else:
                secs = int(float(open("/proc/uptime").read().split()[0]))
            d, rem = divmod(secs, 86400)
            h = rem // 3600
            return f"{d}d {h}h" if d else f"{h}h {rem % 3600 // 60}m"
        except Exception:
            return "--"

    def sample(self) -> Dict:
        down, up = self.net()
        return {"cpu": self.cpu(), "mem": self.mem(), "down": down, "up": up,
                "disk": self.disk(), "uptime": self.uptime(), "cores": self.cores}
