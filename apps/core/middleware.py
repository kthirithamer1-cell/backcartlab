"""Lightweight Server-Timing middleware for live latency & SQL query diagnostics."""

import time

from django.conf import settings
from django.db import connection


class ServerTimingMiddleware:
    """Adds `Server-Timing` response header with total duration (ms) and SQL count in DEBUG."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        t0 = time.perf_counter()
        q_start = len(connection.queries) if settings.DEBUG else 0

        response = self.get_response(request)

        total_ms = (time.perf_counter() - t0) * 1000.0
        parts = [f"total;dur={total_ms:.1f}"]
        if settings.DEBUG:
            q_count = max(0, len(connection.queries) - q_start)
            parts.append(f'sql;desc="{q_count} queries"')
        response["Server-Timing"] = ", ".join(parts)
        return response
