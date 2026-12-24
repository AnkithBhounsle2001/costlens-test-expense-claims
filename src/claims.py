"""Expense claim rules, kept apart from HTTP, the database and storage so they can be tested on their own.

Money is whole paise (1 rupee = 100 paise): no floating point anywhere.
"""
import csv
import io
import re

CATEGORIES = {
    # Policy limit per claim, in paise.
    "meals": 2_000_00,
    "travel": 25_000_00,
    "lodging": 8_000_00,
    "other": 5_000_00,
}
TEAMS = ("finance", "sales", "engineering", "support", "operations")
NAME = re.compile(r"^[A-Za-z][A-Za-z .'-]{0,59}$")
RECEIPT_TOTAL = re.compile(r"^TOTAL INR (\d{1,9})\.(\d{2})$", re.MULTILINE)
MAX_RECEIPT_CHARS = 2000
LIST_LIMIT = 50


class Invalid(ValueError):
    """The request breaks a rule; the message says which."""


def rupees(paise):
    """Display only: 123456 -> '1,234.56' (Indian digit grouping)."""
    whole, part = divmod(paise, 100)
    digits = str(whole)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        head = ",".join([head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1])
        digits = f"{head},{tail}"
    return f"{digits}.{part:02d}"


def new_claim(body):
    """Validate a new claim and return the fields to store, plus the receipt text."""
    if not isinstance(body, dict):
        raise Invalid("send a JSON object")
    employee = body.get("employee")
    if not isinstance(employee, str) or not NAME.match(employee):
        raise Invalid("employee must be a name of up to 60 letters")
    if body.get("team") not in TEAMS:
        raise Invalid(f"team must be one of {', '.join(TEAMS)}")
    if body.get("category") not in CATEGORIES:
        raise Invalid(f"category must be one of {', '.join(CATEGORIES)}")
    amount = body.get("amount_paise")
    if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < amount <= 10_00_000_00:
        raise Invalid("amount_paise must be a whole number from 1 to 1,00,00,000 (₹10 lakh)")
    receipt = body.get("receipt")
    if not isinstance(receipt, str) or not receipt.strip() or len(receipt) > MAX_RECEIPT_CHARS:
        raise Invalid(f"receipt must be text of 1 to {MAX_RECEIPT_CHARS} characters")
    claim = {"employee": employee.strip(), "team": body["team"], "category": body["category"], "amount_paise": amount}
    return claim, receipt


def receipt_total(text):
    """The receipt's total in paise, from its 'TOTAL INR 1234.50' line, or None."""
    match = RECEIPT_TOTAL.search(text)
    return int(match.group(1)) * 100 + int(match.group(2)) if match else None


def decide(claim, receipt_text):
    """Approve or flag a claim against its receipt and the policy. Returns (status, reason)."""
    total = receipt_total(receipt_text)
    if total is None:
        return "flagged", "no total on the receipt"
    if total != claim["amount_paise"]:
        return "flagged", f"receipt shows ₹{rupees(total)}, claim is ₹{rupees(claim['amount_paise'])}"
    limit = CATEGORIES[claim["category"]]
    if total > limit:
        return "flagged", f"over the {claim['category']} limit of ₹{rupees(limit)}"
    return "approved", "matches the receipt and the policy"


def report_csv(rows):
    """Rows of (team, status, count, total paise) as CSV, with rupees for people to read. PostgreSQL returns sums as
    Decimal, so totals are made whole integers first."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["team", "status", "claims", "total_paise", "total_inr"])
    for team, status, count, total in rows:
        total = int(total)
        writer.writerow([team, status, count, total, rupees(total)])
    return out.getvalue()
