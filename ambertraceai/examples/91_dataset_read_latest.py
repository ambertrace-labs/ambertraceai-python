"""91 -- Read the latest rows of a fetched dataset and compute client-side.

``datasets.read_rows()`` (same endpoint as ``datasets.preview()``) reads beyond
the default preview size, up to 10,000 rows per call:

    * ``tail=N``          -- the LAST N rows (read-latest)
    * ``offset=K, rows=N`` -- page through the dataset N rows at a time

This example fetches a swap-curve dataset, reads the latest 100 rows, computes
a 10Y-2Y slope client-side, then paginates from the start.

Requires network access to the swap-curve data source for the live fetch.

    python 91_dataset_read_latest.py
"""

from __future__ import annotations

from _common import banner, get_client, step, wait_for_dataset

LEG_10Y = "swap_curves__EUR_10Y"
LEG_2Y = "swap_curves__EUR_2Y"


def main() -> None:
    api = get_client()
    banner("Read the latest rows of a fetched dataset")

    domain = api.domains.create(
        name="SDK Example -- Dataset Read Latest",
        description="EUR swap curve rows read client-side.",
    )
    domain_id = domain["id"]
    step(f"Created domain #{domain_id}")

    try:
        dataset = api.datasets.fetch_multi(
            domain_id=domain_id,
            sources=[
                {"connector_type": "swap_curves",
                 "config": {"currencies": ["EUR"], "tenors": ["10Y"], "max_backfill_days": 365}},
                {"connector_type": "swap_curves",
                 "config": {"currencies": ["EUR"], "tenors": ["2Y"], "max_backfill_days": 365}},
            ],
            frequency="daily", aggregation="last",
        )
        dataset = wait_for_dataset(api, dataset["id"])
        step(f"Fetched dataset #{dataset['id']} ({dataset.get('row_count')} rows)")

        # 1. Read-latest: the last 100 rows, then a derived value client-side.
        latest = api.datasets.read_rows(dataset["id"], tail=100)
        rows = latest["rows"]
        step(f"Read latest {len(rows)} of {latest['total_rows']} rows "
             f"(first returned row is #{latest['offset']})")
        slopes = [float(r[LEG_10Y]) - float(r[LEG_2Y])
                  for r in rows if r.get(LEG_10Y) and r.get(LEG_2Y)]
        if slopes:
            step(f"Mean 10Y-2Y slope over the latest {len(slopes)} rows: "
                 f"{sum(slopes) / len(slopes):.4f}")

        # 2. Pagination: page through the whole dataset, 500 rows at a time.
        collected, offset = [], 0
        while True:
            page = api.datasets.read_rows(dataset["id"], rows=500, offset=offset)
            if not page["rows"]:
                break
            collected.extend(page["rows"])
            offset += len(page["rows"])
        step(f"Paginated {len(collected)} rows in pages of 500")
    finally:
        api.domains.delete(domain_id)
        step(f"Deleted domain #{domain_id}")


if __name__ == "__main__":
    main()
