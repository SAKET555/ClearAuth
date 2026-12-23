"""Both sides of the conversation with the intake agent: what it must find, and reading its reply.

The reply is untrusted text. It either becomes a dictionary of ExtractedFact or raises ValueError.
"""

from pydantic import TypeAdapter

from core.models import ExtractedFact
from core.policy_schema import Policy

_FACTS = TypeAdapter(dict[str, ExtractedFact])


def describe_fields(policy: Policy) -> str:
    """List the facts to look for. It comes from the policy file, so a new policy needs no new prompt."""
    return "\n".join(f"- {name} ({spec.type}): {spec.description}" for name, spec in policy.fields.items())


def parse_facts(policy: Policy, reply: str) -> dict[str, ExtractedFact]:
    """Validate the agent's JSON, or raise ValueError (Pydantic's ValidationError is one)."""
    facts = _FACTS.validate_json(_strip_code_fence(reply))
    # Valid JSON about something else proves nothing, so the reply must contain at least one of our fields.
    if not facts.keys() & policy.fields.keys():
        raise ValueError("the reply contains none of the requested fields")
    return facts


def _strip_code_fence(reply: str) -> str:
    """LLMs often wrap JSON in ```json ... ``` even when told not to."""
    text = reply.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```")
    return text.strip()
