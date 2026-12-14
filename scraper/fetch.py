"""Fetch with retry and exponential backoff. stdlib only."""
from __future__ import annotations

import time
import urllib.error
import urllib.request

DEFAULT_UA = "data-pipeline-demo/1.0 (+https://example.com/bot)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    pass


def fetch(
    url: str,
    *,
    retries: int = 3,
    backoff: float = 0.4,
    timeout: int = 8,
    opener=urllib.request.urlopen,
    sleep=time.sleep,
    ua: str = DEFAULT_UA,
) -> str:
    """Return page text. Retries transient failures; raises FetchError otherwise."""
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": ua})
            with opener(request, timeout=timeout) as response:
                return response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            error = err
            retryable = err.code in RETRY_STATUS
        except Exception as err:  # noqa: BLE001 - network errors are heterogeneous
            error = FetchError(str(err))
            retryable = True

        if not retryable or attempt >= retries:
            raise FetchError(f"failed after {attempt} attempt(s): {error}") from error
        sleep(backoff * (2 ** (attempt - 1)))

    raise FetchError(f"failed after {retries} attempt(s)")  # pragma: no cover
