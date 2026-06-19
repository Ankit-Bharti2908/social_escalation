"""Generate the mock CRM + systems-of-record in SQLite (identity.db).

This one DB backs two things:
  • identity resolution (the `customers` table) — read in-process by app/spine/identity.py
  • the RCA tools (policies/claims/tickets/comms) — read by the MCP server (Phase 4)
Both are the PoC stand-in; the production swap replaces the SQLite-backed readers with
HTTP adapters behind identical signatures.

Seeded deterministically (fixed RNG). We DELIBERATELY inject common-name collisions
(several "Sanjay Kumar" / "Rahul Sharma") so Tier-2 fuzzy matching is genuinely dangerous
and the mandatory second-factor PII gate is exercised. The demo cases are seeded to resolve
and to carry a real SLA breach so adherence (Phase 6) finds a breached PB-ops step.

Run:  uv run python -m data.gen.gen_identity
"""
from __future__ import annotations

import json
import random
import re
import sqlite3
from pathlib import Path

from app.config import settings

SCHEMA = """
CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY, full_name TEXT, name_norm TEXT, phone TEXT,
    email TEXT, dob TEXT, city TEXT, created_at TEXT
);
CREATE TABLE policies (
    policy_id TEXT PRIMARY KEY, customer_id TEXT, product TEXT, plan_name TEXT,
    sum_insured INTEGER, premium INTEGER, start_date TEXT, status TEXT,
    exclusions_json TEXT, application_id TEXT, application_date TEXT, issued_date TEXT,
    cancellation_date TEXT, refund_amount INTEGER, refund_status TEXT,
    refund_initiated_date TEXT, free_look INTEGER DEFAULT 0,
    ped_disclosed INTEGER DEFAULT 0, ped_waiting_over INTEGER DEFAULT 0
);
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY, policy_id TEXT, customer_id TEXT, claim_type TEXT,
    status TEXT, intimation_date TEXT, docs_received_date TEXT,
    intimation_forwarded_date TEXT, insurer_ack_date TEXT, settlement_date TEXT,
    claimed_amount INTEGER, settled_amount INTEGER, insurer TEXT, denial_reason TEXT
);
CREATE TABLE tickets (
    ticket_id TEXT PRIMARY KEY, customer_id TEXT, channel TEXT, text TEXT,
    created_at TEXT, status TEXT
);
CREATE TABLE comms (
    comms_id TEXT PRIMARY KEY, customer_id TEXT, case_ref TEXT, kind TEXT,
    ts TEXT, summary TEXT, body TEXT
);
CREATE INDEX idx_cust_phone ON customers(phone);
CREATE INDEX idx_cust_email ON customers(email);
CREATE INDEX idx_cust_name  ON customers(name_norm);
CREATE INDEX idx_pol_cust   ON policies(customer_id);
CREATE INDEX idx_pol_app    ON policies(application_id);
CREATE INDEX idx_claim_pol  ON claims(policy_id);
CREATE INDEX idx_claim_cust ON claims(customer_id);
CREATE INDEX idx_ticket_cust ON tickets(customer_id);
"""


def norm_name(s: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", (s or "").lower())).strip()


# ── Explicit demo + collision customers ──────────────────────────────────────
# (customer_id, full_name, phone, email, dob, city)
DEMO_CUSTOMERS = [
    ("C-1001", "Rahul Sharma", "9130195075", "rahul.sharma82@gmail.com", "1985-07-12", "Delhi"),
    ("C-1002", "Anita Verma", "9773626804", "anita.verma.del@outlook.com", "1990-02-03", "Delhi"),
    ("C-1003", "Sanjay Kumar", "9167161912", "sanjay.kumar.blr@gmail.com", "1979-11-25", "Bengaluru"),
    ("C-1004", "Meena Iyer", "9927577727", "meena.iyer.mum@gmail.com", "1982-05-19", "Mumbai"),
    ("C-1005", "Imran Sheikh", "7356976347", "imran.sheikh.hyd@yahoo.com", "1988-09-30", "Hyderabad"),
    ("C-1006", "Priya Nair", "9845012345", "priya.nair.pune@gmail.com", "1992-12-08", "Pune"),
    # Common-name collisions — same/similar names, unrelated people (Tier-2 must NOT auto-pick).
    ("C-2001", "Rahul Sharma", "9812340011", "rahul.sharma.jpr@gmail.com", "1991-03-17", "Jaipur"),
    ("C-2002", "Rahul Sharma", "9700123456", "rahulsharma.kol@gmail.com", "1986-08-21", "Kolkata"),
    ("C-2003", "Sanjay Kumar", "9988011223", "sanjay.k.pat@gmail.com", "1975-01-09", "Patna"),
    ("C-2004", "Sanjay Kumar", "9822011224", "sanjaykumar.ngp@gmail.com", "1983-06-14", "Nagpur"),
    ("C-2005", "Vikas Kumar", "9090011225", "vikas.kumar.luck@gmail.com", "1989-04-02", "Lucknow"),
    ("C-2006", "Vikas Kumar", "9091011226", "vikaskumar.cbe@gmail.com", "1993-07-27", "Coimbatore"),
]

# policies: (policy_id, customer_id, product, plan, SI, premium, start, status, exclusions,
#            application_id, application_date, issued_date, cancellation_date, refund_amount,
#            refund_status, refund_initiated_date, free_look, ped_disclosed, ped_waiting_over)
DEMO_POLICIES = [
    ("51574426", "C-1001", "health", "Health Optima 5L", 500000, 11200, "2025-08-01", "active",
     json.dumps(["cosmetic surgery", "dental (non-accidental)"]), "APP-51574426", "2025-07-25",
     "2025-08-01", None, None, None, None, 0, 1, 1),
    ("50988123", "C-1002", "health", "Family Health 8L", 800000, 18400, "2026-05-20", "cancelled",
     json.dumps(["cosmetic surgery"]), "APP-50988123", "2026-05-15", "2026-05-20", "2026-05-28",
     18400, "pending", None, 1, 0, 0),
    # Sanjay's policy is NOT issued yet (issuance TAT breach): application present, issued_date NULL.
    (None, "C-1003", "health", "Health Secure 10L", 1000000, 21000, None, "in_process",
     json.dumps([]), "51574911", "2026-05-30", None, None, None, None, None, 0, 0, 0),
    ("50771230", "C-1004", "health", "Health Optima 5L", 500000, 12500, "2024-02-10", "active",
     json.dumps(["cosmetic surgery"]), "APP-50771230", "2024-02-01", "2024-02-10", None, None,
     None, None, 0, 1, 1),
    ("50662119", "C-1005", "health", "Reimburse Plus 7L", 700000, 15800, "2025-01-15", "active",
     json.dumps(["cosmetic surgery", "experimental treatment"]), "APP-50662119", "2025-01-05",
     "2025-01-15", None, None, None, None, 0, 1, 1),
]

# claims: (claim_id, policy_id, customer_id, type, status, intimation, docs_received,
#          intimation_forwarded, insurer_ack, settlement, claimed, settled, insurer, denial_reason)
DEMO_CLAIMS = [
    # Rahul: PB received docs 06-01 but forwarded intimation to insurer 06-05 (96h > 48h SLA) -> PB breach.
    ("3021434", "51574426", "C-1001", "cashless", "pending", "2026-06-01", "2026-06-01",
     "2026-06-05", None, None, 120000, None, "TATA AIG", None),
    # Meena: cashless denied citing PED waiting period — but policy has ped_disclosed + waiting over.
    ("3044120", "50771230", "C-1004", "cashless", "denied", "2026-06-13", "2026-06-13",
     "2026-06-13", "2026-06-14", None, 95000, 0, "HDFC ERGO", "pre-existing disease waiting period"),
    # Imran: reimbursement short-paid with no breakup.
    ("3052777", "50662119", "C-1005", "reimbursement", "short_settled", "2026-06-05", "2026-06-06",
     "2026-06-06", "2026-06-08", "2026-06-11", 84000, 51000, "Star Health", None),
]

# tickets (prior cross-channel history for search_tickets)
DEMO_TICKETS = [
    ("76035035", "C-1001", "twitter", "@policybazaar my health claim 3021434 pending 10 days!",
     "2026-06-11T09:30:00+00:00", "open"),
    ("T-90011", "C-1001", "phone", "Called about claim 3021434 status", "2026-06-09T14:00:00+00:00",
     "closed"),
    ("T-90012", "C-1004", "app", "Cashless denied at network hospital", "2026-06-13T17:00:00+00:00",
     "open"),
]

DEMO_COMMS = [
    ("CM-1", "C-1001", "3021434", "email", "2026-06-13T10:15:00+00:00",
     "Customer escalation re claim 3021434, threatens IRDAI",
     "Cashless claim pending 12 days, hospital demanding payment."),
    ("CM-2", "C-1001", "3021434", "call", "2026-06-09T14:02:00+00:00",
     "Agent told customer 'documents under review'", "Call duration 6m, no resolution."),
    ("CM-3", "C-1004", "3044120", "email", "2026-06-14T16:25:00+00:00",
     "Denial dispute, PED disclosed", "Customer states PED disclosed and waiting period over."),
]

FIRST = ["Amit", "Pooja", "Ravi", "Neha", "Suresh", "Kavita", "Arjun", "Divya", "Manoj",
         "Sneha", "Rohit", "Anjali", "Vivek", "Deepa", "Karan", "Sunita", "Nikhil", "Pallavi"]
LAST = ["Gupta", "Reddy", "Patel", "Singh", "Mehta", "Das", "Joshi", "Rao", "Bose", "Nair",
        "Shah", "Pillai", "Chauhan", "Banerjee", "Kapoor"]


def _filler(rng: random.Random, n: int) -> list[tuple]:
    rows = []
    for i in range(n):
        cid = f"C-3{i:03d}"
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        phone = "9" + "".join(str(rng.randint(0, 9)) for _ in range(9))
        email = f"{name.lower().replace(' ', '.')}{rng.randint(1, 99)}@example.com"
        dob = f"19{rng.randint(60, 99)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        city = rng.choice(["Delhi", "Mumbai", "Pune", "Chennai", "Kolkata", "Jaipur", "Surat"])
        rows.append((cid, name, norm_name(name), phone, email, dob, city, "2024-01-01"))
    return rows


def generate(path: str | None = None, n_filler: int = 200) -> dict:
    path = path or settings.identity_db_path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    if Path(path).exists():
        Path(path).unlink()  # idempotent rebuild

    rng = random.Random(20260619)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)

    customers = [
        (cid, name, norm_name(name), phone, email, dob, city, "2024-01-01")
        for (cid, name, phone, email, dob, city) in DEMO_CUSTOMERS
    ] + _filler(rng, n_filler)
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?)", customers)
    conn.executemany(
        "INSERT INTO policies VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", DEMO_POLICIES)
    conn.executemany(
        "INSERT INTO claims VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", DEMO_CLAIMS)
    conn.executemany("INSERT INTO tickets VALUES (?,?,?,?,?,?)", DEMO_TICKETS)
    conn.executemany("INSERT INTO comms VALUES (?,?,?,?,?,?,?)", DEMO_COMMS)
    conn.commit()

    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("customers", "policies", "claims", "tickets", "comms")}
    conn.close()
    return counts


if __name__ == "__main__":
    c = generate()
    print(f"seeded identity.db at {settings.identity_db_path}: {c}")
