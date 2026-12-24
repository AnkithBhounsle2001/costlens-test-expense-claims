"""Shared fakes. No Azure, PostgreSQL or network is needed for the tests."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

NOW = datetime(2026, 12, 24, 6, 0, tzinfo=timezone.utc)


class FakeStore:
    """Behaves like store.Store over a dict."""

    def __init__(self, healthy=True):
        self.claims, self.healthy, self.next_id = {}, healthy, 1

    def _row(self, claim_id):
        c = self.claims[claim_id]
        return (claim_id, c["employee"], c["team"], c["category"], c["amount_paise"], c["status"], c["reason"], NOW,
                c["decided_at"])

    def ping(self):
        if not self.healthy:
            raise ConnectionError("database down")
        return True

    def create(self, claim):
        claim_id, self.next_id = self.next_id, self.next_id + 1
        self.claims[claim_id] = {**claim, "status": "pending", "reason": None, "decided_at": None}
        return self._row(claim_id)

    def get(self, claim_id):
        return self._row(claim_id) if claim_id in self.claims else None

    def list(self, status, limit):
        ids = sorted((i for i, c in self.claims.items() if c["status"] == status), reverse=True)[:limit]
        return [self._row(i) for i in ids]

    def decide(self, claim_id, status, reason):
        if self.claims.get(claim_id, {}).get("status") == "pending":
            self.claims[claim_id].update(status=status, reason=reason, decided_at=NOW)

    def month_totals(self):
        totals = {}
        for c in self.claims.values():
            count, total = totals.get((c["team"], c["status"]), (0, 0))
            totals[(c["team"], c["status"])] = (count + 1, total + c["amount_paise"])
        return [(team, status, count, total) for (team, status), (count, total) in sorted(totals.items())]


class FakeStorage:
    """Behaves like storage.Storage in memory."""

    def __init__(self):
        self.receipts, self.reports, self.queue, self.deleted = {}, {}, [], []

    def put_receipt(self, claim_id, text):
        self.receipts[f"{claim_id}.txt"] = text

    def get_receipt(self, claim_id):
        return self.receipts[f"{claim_id}.txt"]

    def list_receipts(self):
        return sorted(self.receipts)

    def put_report(self, name, text):
        self.reports[name] = text

    def enqueue(self, claim_id):
        self.queue.append(claim_id)

    def receive(self, count=16, visibility_seconds=60):
        jobs, self.queue = self.queue[:count], self.queue[count:]
        return [(claim_id, f"message-{claim_id}") for claim_id in jobs]

    def done(self, message):
        self.deleted.append(message)


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def storage():
    return FakeStorage()
