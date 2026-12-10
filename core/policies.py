"""Load every policy from disk, and refuse to continue if any of them is invalid.

Lookup is a plain dictionary keyed by CPT code. An unknown code returns None and never "the closest
match", because applying the wrong rulebook is worse than applying none.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from core.policy_checks import find_problems, parse_sections
from core.policy_schema import Policy

SCHEMA_FILE = "policy.schema.json"


class PolicyError(Exception):
    """At least one policy is invalid. The message lists every problem found."""


@dataclass(frozen=True)
class LoadedPolicy:
    """A validated policy together with its human-readable text."""

    policy: Policy
    sections: dict[str, str]
    # Recorded with each decision, so an auditor can prove which rules were in force.
    sha256: str


def load_policies(directory: Path) -> dict[str, LoadedPolicy]:
    """Load and validate all policies, or raise PolicyError listing every problem."""
    codes = sorted(_policy_codes(directory))
    if not codes:
        raise PolicyError(f"no policies found in {directory}")

    loaded: dict[str, LoadedPolicy] = {}
    problems: list[str] = []
    for code in codes:
        try:
            loaded[code] = _load_one(directory, code)
        except PolicyError as error:
            problems.append(str(error))
    # Fail-closed: one bad policy stops everything. Skipping it would hide the mistake.
    if problems:
        raise PolicyError("\n".join(problems))
    return loaded


def _policy_codes(directory: Path) -> set[str]:
    """Names from both file types, so that a policy missing either half is noticed."""
    json_files = {path.stem for path in directory.glob("*.json") if path.name != SCHEMA_FILE}
    return json_files | {path.stem for path in directory.glob("*.md")}


def _load_one(directory: Path, code: str) -> LoadedPolicy:
    try:
        json_text = (directory / f"{code}.json").read_text(encoding="utf-8")
        markdown = (directory / f"{code}.md").read_text(encoding="utf-8")
        policy = Policy.model_validate_json(json_text)
        sections = parse_sections(markdown)
    except ValidationError as error:
        details = "; ".join(f"{_location(e['loc'])}: {e['msg']}" for e in error.errors())
        raise PolicyError(f"{code}: {details}") from error
    except (OSError, ValueError) as error:
        raise PolicyError(f"{code}: {error}") from error

    problems = find_problems(policy, sections)
    if policy.cpt != code:
        problems.append(f"file name does not match cpt '{policy.cpt}'")
    if problems:
        raise PolicyError(f"{code}: " + "; ".join(problems))
    return LoadedPolicy(policy, sections, _fingerprint(json_text, markdown))


def _location(loc: tuple[int | str, ...]) -> str:
    return ".".join(str(part) for part in loc) or "file"


def _fingerprint(json_text: str, markdown: str) -> str:
    """Hash both halves. The separator stops text moving between files without changing the hash."""
    return hashlib.sha256(f"{json_text}\x00{markdown}".encode()).hexdigest()
