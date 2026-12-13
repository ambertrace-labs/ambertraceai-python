"""88 — Long-build polling: slim poll, retry on timeout, fetch the result once.

A forecast (or build) can run for minutes. The robust poll pattern:

  1. Launch with ``wait=False`` to get the job id.
  2. Poll ``jobs.get(job_id, include_result=False)`` about every 5s -- a slim status with
     ``step`` and ``progress`` but no result payload.
  3. If a poll fails because the backend is briefly unreachable or slow, retry the POLL
     (the job keeps running on the server) rather than failing the whole run.
  4. When the status is terminal, fetch the full job once with ``jobs.get(job_id)``.

    python 88_long_build_poll.py --platform-id 12 --config-id 3
"""

from __future__ import annotations

import argparse
import time

from _common import add_common_args, print_section, run_demo
from ambertraceai import AmbertraceError

POLL_SECONDS = 5
MAX_CONSECUTIVE_POLL_FAILURES = 6


def poll_until_done(api, job_id: int, *, timeout: float = 1800) -> dict:
    """Poll slim until terminal, retrying transient poll failures; return the full job."""
    deadline = time.monotonic() + timeout
    failures = 0
    while time.monotonic() < deadline:
        try:
            job = api.jobs.get(job_id, include_result=False)
            failures = 0
        except AmbertraceError as exc:
            if exc.code != "backend_unavailable":
                raise
            failures += 1
            if failures >= MAX_CONSECUTIVE_POLL_FAILURES:
                raise
            time.sleep(POLL_SECONDS)
            continue
        print(f"  {job['status']:<10} {job.get('progress')}%  {job.get('step')}")
        if job["status"] == "failed":
            raise AmbertraceError(500, "job_failed", job.get("error_message") or "job failed")
        if job["status"] == "completed":
            return api.jobs.get(job_id)  # the one full fetch
        time.sleep(POLL_SECONDS)
    raise TimeoutError(f"Job {job_id} did not finish within {timeout}s")


def run_long_build_poll(api, args: argparse.Namespace) -> None:
    total = 2
    print_section(1, total, "Launch the forecast without waiting")
    launched = api.predictions.symbolic_forecast(
        args.platform_id, prediction_config_id=args.config_id, wait=False)
    print(f"  Job {launched['job_id']}")

    print_section(2, total, "Poll slim, then fetch the result once")
    job = poll_until_done(api, launched["job_id"])
    forecast = job["result"]["forecast"]
    print(f"  Forecast {forecast['value']:.4f} [{forecast['lower']:.4f}, {forecast['upper']:.4f}]")


def main() -> None:
    parser = argparse.ArgumentParser(description="Long-build polling pattern")
    add_common_args(parser)
    parser.add_argument("--platform-id", type=int, required=True, help="Platform to forecast on")
    parser.add_argument("--config-id", type=int, required=True,
                        help="Prediction config id on that platform")
    args = parser.parse_args()
    run_demo(run_long_build_poll, args)


if __name__ == "__main__":
    main()
