from __future__ import annotations

import asyncio
import time
from typing import Dict

import requests

from ..config import settings


async def report_with_backoff(url: str, report: Dict) -> None:
    # Ensure we finish within the evaluation timeout window
    deadline = time.monotonic() + settings.EVALUATION_TIMEOUT_SECONDS

    attempt = 0
    backoff_seconds = 1.0
    last_error: Exception | None = None

    while time.monotonic() < deadline and attempt < 8:
        attempt += 1
        try:
            resp = requests.post(url, json=report, timeout=10)
            if 200 <= resp.status_code < 300:
                return
            last_error = RuntimeError(f"Bad status: {resp.status_code} {resp.text[:200]}")
        except Exception as e:
            last_error = e

        await asyncio.sleep(backoff_seconds)
        backoff_seconds = min(backoff_seconds * 2, 30)

    if last_error:
        raise last_error
