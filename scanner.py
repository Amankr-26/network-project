import asyncio
import socket
import time
from typing import List, Dict, Optional
import aiohttp
import json
import os
import subprocess
import re   # <-- add this


# Load hosts from hosts.json if present
def load_hosts(path="hosts.json"):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return []

class HostResult:
    def __init__(self, info):
        self.name = info.get("name") or info.get("host")
        self.host = info["host"]
        self.ports = info.get("ports", [])
        self.http = info.get("http")
        self.last_ping_ms = None          # ICMP (or fallback) latency
        self.tcp = {}                     # port -> {"ok": bool, "latency_ms": float}
        self.http_status = None           # {"status": int, "latency_ms": float}
        self.status = "unknown"           # up/down/unknown
        self.last_seen = None

    def to_dict(self):
        return {
            "name": self.name,
            "host": self.host,
            "ports": self.ports,
            "http": self.http,
            "last_ping_ms": self.last_ping_ms,
            "tcp": self.tcp,
            "http_status": self.http_status,
            "status": self.status,
            "last_seen": self.last_seen
        }

async def tcp_check(host: str, port: int, timeout: float = 1.0):
    """Try to open a TCP connection (non-blocking via asyncio)."""
    start = asyncio.get_event_loop().time()
    try:
        conn = asyncio.open_connection(host=host, port=port)
        reader, writer = await asyncio.wait_for(conn, timeout=timeout)
        elapsed = (asyncio.get_event_loop().time() - start) * 1000
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True, elapsed
    except Exception:
        return False, None

async def http_check(session: aiohttp.ClientSession, url: str, timeout: float = 3.0):
    start = time.time()
    try:
        async with session.get(url, timeout=timeout) as resp:
            elapsed = (time.time() - start) * 1000
            return resp.status, elapsed
    except Exception:
        return None, None

async def icmp_ping(host: str, timeout: float = 1.0) -> Optional[float]:
    """
    Run system 'ping' command once and parse latency in ms.
    Handles both `time=20ms` and `time<1ms` styles (Windows),
    and typical Linux/macOS formats.
    """
    loop = asyncio.get_event_loop()

    def do_ping():
        try:
            # Different flags on Windows vs Linux/macOS
            if os.name == "nt":  # Windows
                cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), host]
            else:                # Linux / macOS
                cmd = ["ping", "-c", "1", "-W", str(int(timeout)), host]

            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout + 1
            )
            if proc.returncode != 0:
                return None

            out = proc.stdout

            # Look for: time=20ms  OR  time<1ms  (case-insensitive)
            m = re.search(r"time[=<]\s*([\d\.]+)\s*ms", out, re.IGNORECASE)
            if not m:
                return None

            return float(m.group(1))  # milliseconds
        except Exception:
            return None

    return await loop.run_in_executor(None, do_ping)


class Scanner:
    def __init__(self, hosts: Optional[List[Dict]] = None, concurrency: int = 200):
        self.hosts = hosts or load_hosts()
        self.results = {h["host"]: HostResult(h) for h in self.hosts}
        self.semaphore = asyncio.Semaphore(concurrency)

    async def scan_host(self, h):
        host = h["host"]
        hr = self.results[host]
        async with self.semaphore:
            # ---- TCP port checks ----
            tasks = []
            for p in hr.ports:
                tasks.append(tcp_check(host, p, timeout=1.0))

            tcp_results = []
            if tasks:
                tcp_results = await asyncio.gather(*tasks)
                for port, res in zip(hr.ports, tcp_results):
                    ok, t = res
                    hr.tcp[port] = {"ok": bool(ok), "latency_ms": t}

            # ---- HTTP check (optional) ----
            if hr.http:
                async with aiohttp.ClientSession() as session:
                    status, t = await http_check(session, hr.http, timeout=3.0)
                    hr.http_status = {"status": status, "latency_ms": t}

            # ---- ICMP ping ----
            icmp_ms = await icmp_ping(host, timeout=1.0)

            # Prefer ICMP; if not available, fall back to avg TCP/HTTP latency
            if icmp_ms is not None:
                hr.last_ping_ms = icmp_ms
            else:
                latencies = []
                for v in hr.tcp.values():
                    if v.get("ok") and v.get("latency_ms") is not None:
                        latencies.append(v["latency_ms"])
                if hr.http_status:
                    s = hr.http_status.get("status")
                    lt = hr.http_status.get("latency_ms")
                    if s is not None and 200 <= s < 400 and lt is not None:
                        latencies.append(lt)
                hr.last_ping_ms = sum(latencies) / len(latencies) if latencies else None

            # ---- Determine up/down ----
            up = False
            if icmp_ms is not None:
                up = True
            if any(v.get("ok") for v in hr.tcp.values()):
                up = True
            if hr.http_status and hr.http_status.get("status") and 200 <= hr.http_status["status"] < 400:
                up = True

            hr.status = "up" if up else "down"
            hr.last_seen = time.time()

    async def run_once(self):
        tasks = [self.scan_host(h) for h in self.hosts]
        await asyncio.gather(*tasks)

    def get_results(self):
        return {k: v.to_dict() for k, v in self.results.items()}

# quick test
if __name__ == "__main__":
    s = Scanner()
    asyncio.run(s.run_once())
    print(json.dumps(s.get_results(), indent=2))
