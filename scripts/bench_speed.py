"""
Live speed & SQL query benchmark for Cartlab.site (Django + Next.js).

Usage:
    python scripts/bench_speed.py thamer-kthiri
"""

import sys
import time
import urllib.request

SLUG = sys.argv[1] if len(sys.argv) > 1 else "thamer-kthiri"
DJANGO_BASE = "http://127.0.0.1:8000"
NEXT_BASE = "http://127.0.0.1:3000"

TARGETS = [
    ("Django: Public Venue (cold)", f"{DJANGO_BASE}/api/public/venues/{SLUG}/"),
    ("Django: Public Venue (warm)", f"{DJANGO_BASE}/api/public/venues/{SLUG}/"),
    ("Django: Public Bundle (cold)", f"{DJANGO_BASE}/api/public/venues/{SLUG}/bundle/?lang=fr"),
    ("Django: Public Bundle (warm)", f"{DJANGO_BASE}/api/public/venues/{SLUG}/bundle/?lang=fr"),
    ("Next.js: Welcome Hub", f"{NEXT_BASE}/site/{SLUG}"),
    ("Next.js: Digital Menu", f"{NEXT_BASE}/site/{SLUG}/menu"),
]

print(f"\nBenchmarking Cartlab.site for venue slug='{SLUG}'...\n")
print(f"{'Endpoint':<32} {'Status':<8} {'Time (ms)':<12} {'Server-Timing'}")
print("-" * 82)

for label, url in TARGETS:
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Cartlab.siteBench/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
            ms = (time.perf_counter() - t0) * 1000.0
            timing = resp.headers.get("Server-Timing", "-")
            print(f"{label:<32} {resp.status:<8} {ms:<12.1f} {timing}")
    except Exception as exc:
        ms = (time.perf_counter() - t0) * 1000.0
        print(f"{label:<32} {'ERR':<8} {ms:<12.1f} {exc}")
print()
