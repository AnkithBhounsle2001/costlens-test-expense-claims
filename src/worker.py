"""Receipt worker: takes jobs from the queue, checks each receipt against its claim and the policy, and records the
decision. KEDA scales it from 0 to 3 copies on the queue's length."""
import json
import logging
import time

import claims
import store as store_module

IDLE_SECONDS = 5


def process(store, storage, claim_id):
    """Decide one claim. Returns the decision, or None when the claim is gone or already decided."""
    row = store.get(claim_id)
    if row is None:
        return None
    claim = store_module.public(row)
    if claim["status"] != "pending":
        return None
    status, reason = claims.decide(claim, storage.get_receipt(claim_id))
    store.decide(claim_id, status, reason)
    return status, reason


def run_once(store, storage):
    """Handle one batch of jobs. A job that fails stays on the queue and comes back later."""
    jobs = storage.receive()
    handled = 0
    for claim_id, message in jobs:
        try:
            decision = process(store, storage, claim_id)
            storage.done(message)
            handled += 1
            logging.info(json.dumps({"claim_id": claim_id, "decision": decision[0] if decision else "skipped"}))
        except Exception:
            logging.exception("claim %s failed; it will be retried", claim_id)
    return len(jobs), handled


def main():
    from storage import Storage

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    store, storage = store_module.Store(), Storage()
    while True:
        try:
            received, _ = run_once(store, storage)
        except Exception:
            logging.exception("could not read the queue")
            received = 0
        if not received:
            time.sleep(IDLE_SECONDS)


if __name__ == "__main__":
    main()
