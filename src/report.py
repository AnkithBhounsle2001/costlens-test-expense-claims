"""Monthly report: totals this month's claims by team and status, and writes a CSV to the reports container."""
import json
import logging
from datetime import datetime, timezone

import claims
import store as store_module


def run(store, storage, now):
    rows = store.month_totals()
    name = f"claims-{now:%Y-%m}.csv"
    storage.put_report(name, claims.report_csv(rows))
    summary = {"report": name, "rows": len(rows), "claims": sum(r[2] for r in rows)}
    logging.info(json.dumps(summary))
    return summary


def main():
    from storage import Storage

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(store_module.Store(), Storage(), datetime.now(timezone.utc))


if __name__ == "__main__":
    main()
