"""Run one synthetic case through the real LLM agents and print what happened.

Example: uv run --env-file .env python -m scripts.run_case case-021
"""

import sys

from backend.app import POLICY_DIR
from backend.processing import run_case
from core.policies import load_policies
from eval.cases import load_cases


def main(case_id: str) -> None:
    case = {case.id: case for case in load_cases()}[case_id]
    run = run_case(case.policy_id, case.note, load_policies(POLICY_DIR))
    result = run.result
    print(f"{case.note}\n\n--- Facts")
    for name, fact in result.facts.items():
        print(f"{name}: {fact.value} [{fact.status.value}] {fact.quote!r}")
    print("\n--- Criteria")
    for row in result.criteria:
        print(f"{row.outcome.value:8} §{row.section} {row.description} ({row.reason})")
    print(f"\n--- Decision: {result.decision.value} (answer key: {case.expected})")
    print("\n".join(f"- {reason}" for reason in result.reasons))
    print(f"\nTokens: {run.input_tokens} in, {run.output_tokens} out")
    if result.letter:
        print(f"\n--- Letter\n{result.letter}")


if __name__ == "__main__":
    main(sys.argv[1])
