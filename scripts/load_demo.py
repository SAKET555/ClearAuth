"""Fill the database with synthetic past cases, so the queue and the what-if page have something to show.

Uses the pretend LLM: no key, no network. Example: uv run --env-file .env python -m scripts.load_demo
"""

import os
from collections import Counter

from backend.app import POLICY_DIR
from backend.processing import run_case
from backend.store import Store
from core.policies import load_policies
from eval.cases import load_cases

ACCESS_REQUEST = (
    "I need read-only access to {system} for {days} days. It is for ticket INC-{ticket}. "
    "My manager has approved this request. I have completed the data security training."
)
DAYS = (3, 7, 10, 14, 14, 20, 21, 28, 30, 45, 60, 90)
SYSTEMS = ("orders-db", "inventory-db", "reporting-db")


def demo_requests() -> list[tuple[str, str]]:
    """Pairs of (policy id, note)."""
    access = [
        ACCESS_REQUEST.format(system=SYSTEMS[i % len(SYSTEMS)], days=days, ticket=1001 + i)
        for i, days in enumerate(DAYS)
    ]
    health = [(case.policy_id, case.note) for case in load_cases()]
    return [*health, *(("production-db-read", note) for note in access)]


def main() -> None:
    # The audit log records the model, so it must say "mock" even if .env names another one.
    os.environ |= {"CLEARAUTH_LLM": "mock", "CLEARAUTH_LLM_MODEL": "mock"}
    policies = load_policies(POLICY_DIR)
    store = Store(os.environ.get("DATABASE_URL", "sqlite:///clearauth.db"))
    store.prepare()
    counts: Counter[str] = Counter()
    for policy_id, note in demo_requests():
        result = run_case(policy_id, note, policies).result
        store.finish(store.create(policy_id, note), result)
        counts[result.decision.value] += 1
    print(f"Added {counts.total()} synthetic cases: {dict(counts)}")


if __name__ == "__main__":
    main()
