"""Time and memory of the Python side on a folder (read only: nothing is written).

    HOME=/tmp/bench/home python tools/bench/bench_backend.py /tmp/bench/lib

HOME points to a scratch folder so the benchmark never touches your settings.
Covers lookups are switched off (no network). Prints, in order: import time, scan,
scan + first preview, a full preview rebuild (what every edit costs), /api/state.
"""
from __future__ import annotations

import gc
import json
import resource
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


def rss() -> int:
    """Resident memory in MB (Linux /proc, or the peak on macOS)."""
    try:
        return int(open("/proc/self/status").read().split("VmRSS:")[1].split()[0]) // 1024
    except OSError:
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 2**20


def _read_without_covers(p):
    from cratefreak import formats
    s = formats.read(p)
    for c in s.covers:
        if "data" in c.__dict__:      # older versions kept every cover in memory
            c.data = b""
    return s


def main(lib: str):
    t0 = time.perf_counter()
    from cratefreak import app, core
    print(f"import cratefreak.app        {time.perf_counter() - t0:6.2f} s   rss {rss()} MB")
    S = app.S
    S.find_covers = lambda: None

    base = rss()
    t = time.perf_counter()
    entries = core.scan(lib)
    held = sum(len(c.__dict__.get("data") or c.__dict__.get("_data") or b"") for e in entries if e.state for c in e.state.covers)
    print(f"core.scan ({len(entries)} files)     {time.perf_counter() - t:6.2f} s   "
          f"rss +{rss() - base} MB (cover bytes held {held / 2**20:.0f} MB)")
    del entries
    gc.collect()

    files = [e for e in sorted(Path(lib).rglob("*")) if e.is_file()]
    with ProcessPoolExecutor() as ex:
        t = time.perf_counter()
        list(ex.map(_read_without_covers, files, chunksize=64))
        print(f"scan, processes, no covers   {time.perf_counter() - t:6.2f} s   (what a process pool could do)")

    t = time.perf_counter()
    S.scan(lib)
    took = time.perf_counter() - t
    # converted covers already held (read without converting the lazy ones)
    conv = sum(len(getattr(p, "_cover_jpeg", p.__dict__.get("cover_jpeg")) or b"") for p in S.plans.values())
    print(f"open folder (scan + preview) {took:6.2f} s   rss {rss()} MB "
          f"(converted covers in plans {conv / 2**20:.0f} MB)")
    for _ in range(2):
        t = time.perf_counter()
        S.replan()
        print(f"preview rebuild (each edit)  {time.perf_counter() - t:6.2f} s")

    t = time.perf_counter()
    S.scan(lib, keep=True)
    print(f"read again, nothing changed  {time.perf_counter() - t:6.2f} s")

    t = time.perf_counter()
    dups = app._dup_groups()
    body = json.dumps({"tracks": [app._track_json(e, dups) for e in S.entries]}).encode()
    print(f"/api/state                   {time.perf_counter() - t:6.2f} s   {len(body) / 2**20:.1f} MB")

    sample = [e.state.covers[0].data for e in S.entries[:200] if e.state and e.state.covers]
    t = time.perf_counter()
    for d in sample:
        app._thumb(d, 64)
    print(f"64 px list thumbnail         {(time.perf_counter() - t) / max(1, len(sample)) * 1000:6.1f} ms each")
    print(f"peak rss                     {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB (Linux units)")


if __name__ == "__main__":
    main(sys.argv[1])
