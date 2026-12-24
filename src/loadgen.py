"""Load generator: behaves like staff using Expense Claims. Each run sends 10 requests through the ingress.
The CronJob runs it every minute on weekdays, 9 am to 7 pm IST."""
import json
import logging
import os
import random
import sys
import urllib.error
import urllib.request

import claims

EMPLOYEES = ("Asha Rao", "Vikram Shah", "Meera Iyer", "Rohan Das", "Kavya Nair", "Arjun Mehta", "Divya Pillai")
MERCHANTS = {"meals": "Udupi Cafe", "travel": "IndiGo", "lodging": "Lemon Tree Hotel", "other": "Office Depot"}
AMOUNTS = {"meals": (150_00, 2_400_00), "travel": (2_500_00, 28_000_00), "lodging": (2_000_00, 9_000_00),
           "other": (200_00, 6_000_00)}


def new_claim(rng):
    """A claim with a receipt. About 1 in 10 receipts show a different total, as real ones sometimes do."""
    category = rng.choice(list(claims.CATEGORIES))
    amount = rng.randint(*AMOUNTS[category])
    total = amount if rng.random() >= 0.1 else amount + rng.randint(1, 500_00)
    receipt = f"{MERCHANTS[category]}\nReceipt {rng.randint(100000, 999999)}\nTOTAL INR {total // 100}.{total % 100:02d}\n"
    return {"employee": rng.choice(EMPLOYEES), "team": rng.choice(claims.TEAMS), "category": category,
            "amount_paise": amount, "receipt": receipt}


def send(base_url, method, path, body=None):
    """Send one request; returns the status and the JSON answer. Status 0 means no answer."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    request = urllib.request.Request(base_url.rstrip("/") + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, {}
    except (urllib.error.URLError, TimeoutError, ValueError):
        return 0, {}


def run(send, rng=random):
    """3 new claims, 5 reads of claims just made, and 2 lists: pending and flagged."""
    statuses, ids = [], []
    for _ in range(3):
        status, answer = send("POST", "/claims", new_claim(rng))
        statuses.append(status)
        if status == 202:
            ids.append(answer["id"])
    for _ in range(5):
        statuses.append(send("GET", f"/claims/{rng.choice(ids)}" if ids else "/claims/0")[0])
    statuses += [send("GET", "/claims?status=pending")[0], send("GET", "/claims?status=flagged")[0]]
    failed = [s for s in statuses if s == 0 or s >= 500 or s in (400, 413)]
    summary = {"sent": len(statuses), "failed": len(failed), "created": len(ids)}
    logging.info(json.dumps(summary))
    return summary


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    base_url = os.environ["API_URL"]
    summary = run(lambda method, path, body=None: send(base_url, method, path, body))
    sys.exit(1 if summary["failed"] else 0)


if __name__ == "__main__":
    main()
