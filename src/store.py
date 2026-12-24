"""Claims in PostgreSQL. One connection per thread, opened again after a failure; the first connection creates the table."""
import os
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    id           bigserial PRIMARY KEY,
    employee     text NOT NULL,
    team         text NOT NULL,
    category     text NOT NULL,
    amount_paise bigint NOT NULL CHECK (amount_paise > 0),
    status       text NOT NULL DEFAULT 'pending',
    reason       text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    decided_at   timestamptz
);
CREATE INDEX IF NOT EXISTS claims_status ON claims (status, id);
"""
COLUMNS = "id, employee, team, category, amount_paise, status, reason, created_at, decided_at"


def connect():
    import psycopg2

    return psycopg2.connect(host=os.environ.get("DB_HOST", "claims-db"), dbname=os.environ.get("DB_NAME", "claims"),
                            user=os.environ.get("DB_USER", "claims"), password=os.environ["DB_PASSWORD"],
                            connect_timeout=10)


def public(row):
    """A stored row as the API returns it."""
    keys = [c.strip() for c in COLUMNS.split(",")]
    claim = dict(zip(keys, row))
    for key in ("created_at", "decided_at"):
        claim[key] = claim[key].isoformat() if claim[key] else None
    return claim


class Store:
    def __init__(self, connect=connect):
        self.connect = connect
        self.local = threading.local()

    def _connection(self):
        if getattr(self.local, "connection", None) is None:
            connection = self.connect()
            connection.autocommit = True
            with connection.cursor() as cursor:
                cursor.execute(SCHEMA)
            self.local.connection = connection
        return self.local.connection

    def run(self, sql, params=(), fetch="one"):
        try:
            with self._connection().cursor() as cursor:
                cursor.execute(sql, params)
                if fetch is None:
                    return None
                return cursor.fetchone() if fetch == "one" else cursor.fetchall()
        except Exception:
            connection, self.local.connection = getattr(self.local, "connection", None), None
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    pass
            raise

    def ping(self):
        return self.run("SELECT 1")[0] == 1

    def create(self, claim):
        return self.run(
            f"INSERT INTO claims (employee, team, category, amount_paise) VALUES (%s, %s, %s, %s) RETURNING {COLUMNS}",
            (claim["employee"], claim["team"], claim["category"], claim["amount_paise"]))

    def get(self, claim_id):
        return self.run(f"SELECT {COLUMNS} FROM claims WHERE id = %s", (claim_id,))

    def list(self, status, limit):
        return self.run(f"SELECT {COLUMNS} FROM claims WHERE status = %s ORDER BY id DESC LIMIT %s", (status, limit),
                        fetch="all")

    def decide(self, claim_id, status, reason):
        return self.run("UPDATE claims SET status = %s, reason = %s, decided_at = now() WHERE id = %s AND status = 'pending'",
                        (status, reason, claim_id), fetch=None)

    def month_totals(self):
        return self.run(
            "SELECT team, status, count(*), sum(amount_paise)::bigint FROM claims "
            "WHERE created_at >= date_trunc('month', now()) GROUP BY team, status ORDER BY team, status", fetch="all")
