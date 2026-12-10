"""Write `data/policies/policy.schema.json` from the Pydantic models.

Run after changing `core/policy_schema.py`:  uv run python -m scripts.export_policy_schema
"""

import json
from pathlib import Path

from core.policies import SCHEMA_FILE
from core.policy_schema import Policy

SCHEMA_PATH = Path(__file__).parent.parent / "data" / "policies" / SCHEMA_FILE


def render_schema() -> str:
    """Return the JSON Schema as text. A test compares this with the committed file."""
    return json.dumps(Policy.model_json_schema(), indent=2) + "\n"


if __name__ == "__main__":
    SCHEMA_PATH.write_text(render_schema(), encoding="utf-8", newline="\n")
    print(f"Wrote {SCHEMA_PATH}")
