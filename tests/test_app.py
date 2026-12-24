"""Claim rules, the API, the worker, the report, the backfill and the load generator."""
import json
import random
from decimal import Decimal
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import api
import backfill
import claims
import loadgen
import report
import store as store_module
import worker
from conftest import NOW, FakeStore

CLAIM = {"employee": "Asha Rao", "team": "sales", "category": "meals", "amount_paise": 1_250_50,
         "receipt": "Udupi Cafe\nTOTAL INR 1250.50\n"}


# Rules

def test_rupees_use_indian_grouping():
    assert claims.rupees(5) == "0.05"
    assert claims.rupees(1_234_56) == "1,234.56"
    assert claims.rupees(12_34_567_89) == "12,34,567.89"


@pytest.mark.parametrize("change", [
    {"employee": ""}, {"employee": "7 Rao"}, {"team": "legal"}, {"category": "gifts"}, {"amount_paise": 0},
    {"amount_paise": 12.5}, {"amount_paise": True}, {"amount_paise": 10_00_000_01}, {"receipt": ""},
    {"receipt": "x" * 2001},
])
def test_bad_claims_are_refused(change):
    with pytest.raises(claims.Invalid):
        claims.new_claim({**CLAIM, **change})


def test_receipt_total_is_read_in_paise():
    assert claims.receipt_total("Shop\nTOTAL INR 1250.50\n") == 1_250_50
    assert claims.receipt_total("Shop\nTotal 1250.50") is None


@pytest.mark.parametrize("receipt, amount, category, expected", [
    ("TOTAL INR 1250.50", 1_250_50, "meals", ("approved", "matches the receipt and the policy")),
    ("no total here", 1_250_50, "meals", ("flagged", "no total on the receipt")),
    ("TOTAL INR 1300.00", 1_250_50, "meals", ("flagged", "receipt shows ₹1,300.00, claim is ₹1,250.50")),
    ("TOTAL INR 2500.00", 2_500_00, "meals", ("flagged", "over the meals limit of ₹2,000.00")),
    ("TOTAL INR 24999.99", 24_999_99, "travel", ("approved", "matches the receipt and the policy")),
])
def test_decisions(receipt, amount, category, expected):
    assert claims.decide({"amount_paise": amount, "category": category}, receipt) == expected


def test_report_csv():
    text = claims.report_csv([("sales", "approved", 2, 3_000_00)])
    assert text == "team,status,claims,total_paise,total_inr\nsales,approved,2,300000,\"3,000.00\"\n"


def test_report_csv_takes_the_decimal_sums_postgresql_returns():
    text = claims.report_csv([("sales", "approved", 2, Decimal("300000"))])
    assert text.endswith("sales,approved,2,300000,\"3,000.00\"\n")


# API

def test_new_claim_is_stored_with_its_receipt_and_queued(store, storage):
    status, answer = api.handle(store, storage, "POST", "/claims", CLAIM)
    assert status == 202 and answer["status"] == "pending" and answer["amount_paise"] == 1_250_50
    assert storage.receipts["1.txt"] == CLAIM["receipt"] and storage.queue == [1]
    assert api.handle(store, storage, "GET", "/claims/1", None)[1]["employee"] == "Asha Rao"
    assert api.handle(store, storage, "GET", "/claims/99", None)[0] == 404


def test_list_by_status(store, storage):
    api.handle(store, storage, "POST", "/claims", CLAIM)
    assert len(api.handle(store, storage, "GET", "/claims", None)[1]["claims"]) == 1
    assert api.handle(store, storage, "GET", "/claims?status=flagged", None)[1]["claims"] == []
    assert api.handle(store, storage, "GET", "/claims?status=lost", None)[0] == 400


def test_bad_input_unknown_path_and_outage(store, storage):
    assert api.handle(store, storage, "POST", "/claims", {"team": "sales"})[0] == 400
    assert storage.queue == []
    assert api.handle(store, storage, "DELETE", "/claims/1", None)[0] == 404
    assert api.handle(FakeStore(healthy=False), storage, "GET", "/health", None)[0] == 503
    assert api.handle(store, storage, "GET", "/health", None) == (200, {"status": "ok", "database": True})


def test_http_server_answers_json(store, storage):
    api.Handler.store, api.Handler.storage = store, storage
    server = ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        request = urllib.request.Request(base + "/claims", data=json.dumps(CLAIM).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request) as response:
            assert response.status == 202 and response.headers["X-Served-By"] == api.SERVER_NAME
        for body, code in [(b"{bad", 400), (b"x" * 9000, 413)]:
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(urllib.request.Request(base + "/claims", data=body, method="POST"))
            assert error.value.code == code
    finally:
        server.shutdown()


# Worker

def test_worker_decides_each_queued_claim_once(store, storage):
    api.handle(store, storage, "POST", "/claims", CLAIM)
    api.handle(store, storage, "POST", "/claims", {**CLAIM, "receipt": "TOTAL INR 99.00"})
    assert worker.run_once(store, storage) == (2, 2)
    assert [store.claims[i]["status"] for i in (1, 2)] == ["approved", "flagged"]
    assert storage.deleted == ["message-1", "message-2"]
    storage.enqueue(1)
    assert worker.process(store, storage, 1) is None  # already decided


def test_worker_leaves_failed_jobs_on_the_queue(store, storage):
    api.handle(store, storage, "POST", "/claims", CLAIM)
    storage.receipts.clear()
    assert worker.run_once(store, storage) == (1, 0)
    assert storage.deleted == [] and store.claims[1]["status"] == "pending"


# Report and backfill

def test_report_writes_this_months_csv(store, storage):
    api.handle(store, storage, "POST", "/claims", CLAIM)
    assert report.run(store, storage, NOW) == {"report": "claims-2026-12.csv", "rows": 1, "claims": 1}
    assert storage.reports["claims-2026-12.csv"].splitlines()[1] == 'sales,pending,1,125050,"1,250.50"'


def test_backfill_copies_receipts(store, storage, tmp_path):
    api.handle(store, storage, "POST", "/claims", CLAIM)
    assert backfill.run(storage, str(tmp_path)) == {"receipts": 1}
    assert (tmp_path / "1.txt").read_text(encoding="utf-8") == CLAIM["receipt"]


# Load generator

def test_loadgen_claims_are_valid_and_some_receipts_differ():
    rng = random.Random(7)
    made = [loadgen.new_claim(rng) for _ in range(300)]
    for claim in made:
        claims.new_claim(claim)
    mismatched = sum(claims.receipt_total(c["receipt"]) != c["amount_paise"] for c in made)
    assert 10 <= mismatched <= 60


def test_loadgen_sends_ten_requests_through_the_api(store, storage):
    sent = []

    def send(method, path, body=None):
        sent.append((method, path))
        return api.handle(store, storage, method, path, body)

    summary = loadgen.run(send, random.Random(1))
    assert summary == {"sent": 10, "failed": 0, "created": 3}
    assert [m for m, p in sent if p == "/claims"] == ["POST"] * 3
    assert sum(1 for m, p in sent if m == "GET" and p.startswith("/claims/")) == 5
    assert [p for m, p in sent if "?" in p] == ["/claims?status=pending", "/claims?status=flagged"]


def test_loadgen_counts_failures():
    assert loadgen.run(lambda *a, **k: (0, {}), random.Random(1))["failed"] == 10


# Store

class FakeCursor:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        if self.connection.broken:
            raise ConnectionError("connection lost")
        self.connection.statements.append(sql)

    def fetchone(self):
        return (1,)


class FakeConnection:
    def __init__(self):
        self.broken, self.closed, self.statements, self.autocommit = False, False, [], False

    def cursor(self):
        return FakeCursor(self)

    def close(self):
        self.closed = True


def test_store_creates_the_table_and_reconnects_after_a_failure():
    connections = []

    def connect():
        connections.append(FakeConnection())
        return connections[-1]

    db = store_module.Store(connect)
    assert db.ping() and "CREATE TABLE IF NOT EXISTS claims" in connections[0].statements[0]
    connections[0].broken = True
    with pytest.raises(ConnectionError):
        db.ping()
    assert connections[0].closed and db.ping() and len(connections) == 2


def test_azure_sdk_request_logging_is_off():
    import logging
    import storage
    assert logging.getLogger("azure").getEffectiveLevel() == logging.WARNING
