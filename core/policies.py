"""Load every domain pack from disk, and refuse to continue if anything in one is invalid.

Lookup is a plain dictionary keyed by policy ID. An unknown ID returns None and never "the closest
match", because applying the wrong rulebook is worse than applying none.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from core.policy_checks import find_problems, parse_sections
from core.policy_schema import Domain, Policy

SCHEMA_FILE = "policy.schema.json"
DOMAIN_FILE = "domain.json"


class PolicyError(Exception):
    """At least one policy is invalid. The message lists every problem found."""


@dataclass(frozen=True)
class LoadedPolicy:
    """A validated policy together with its human-readable text."""

    policy: Policy
    domain: Domain
    text: str
    sections: dict[str, str]
    # Recorded with each decision, so an auditor can prove which rules were in force.
    sha256: str


def load_policies(directory: Path) -> dict[str, LoadedPolicy]:
    """Load and validate every pack, or raise PolicyError listing every problem."""
    loaded: dict[str, LoadedPolicy] = {}
    # A policy outside a pack would never be used, and nobody would notice.
    problems = [
        f"{path.name} is not inside a domain folder"
        for path in sorted(directory.glob("*.*"))
        if path.suffix in (".json", ".md") and path.name != SCHEMA_FILE
    ]
    for pack in sorted(path for path in directory.iterdir() if path.is_dir()):
        try:
            domain = _load_domain(pack)
        except PolicyError as error:
            problems.append(str(error))
            continue
        for policy_id in sorted(_policy_ids(pack)):
            try:
                if policy_id in loaded:
                    raise PolicyError(f"{pack.name}/{policy_id}: another domain already uses this id")
                loaded[policy_id] = _load_one(pack, policy_id, domain)
            except PolicyError as error:
                problems.append(str(error))
    # Fail-closed: one bad policy stops everything. Skipping it would hide the mistake.
    if problems:
        raise PolicyError("\n".join(problems))
    if not loaded:
        raise PolicyError(f"no policies found in {directory}")
    return loaded


def _load_domain(pack: Path) -> Domain:
    try:
        return Domain.model_validate_json((pack / DOMAIN_FILE).read_text(encoding="utf-8"))
    except ValidationError as error:
        raise PolicyError(f"{pack.name}/{DOMAIN_FILE}: {_details(error)}") from error
    except (OSError, ValueError) as error:
        raise PolicyError(f"{pack.name}/{DOMAIN_FILE}: {error}") from error


def _policy_ids(pack: Path) -> set[str]:
    """Names from both file types, so that a policy missing either half is noticed."""
    json_files = {path.stem for path in pack.glob("*.json") if path.name != DOMAIN_FILE}
    return json_files | {path.stem for path in pack.glob("*.md")}


def _load_one(pack: Path, policy_id: str, domain: Domain) -> LoadedPolicy:
    try:
        json_text = (pack / f"{policy_id}.json").read_text(encoding="utf-8")
        markdown = (pack / f"{policy_id}.md").read_text(encoding="utf-8")
        policy = Policy.model_validate_json(json_text)
        sections = parse_sections(markdown)
    except ValidationError as error:
        raise PolicyError(f"{policy_id}: {_details(error)}") from error
    except (OSError, ValueError) as error:
        raise PolicyError(f"{policy_id}: {error}") from error

    problems = find_problems(policy, sections)
    if policy.id != policy_id:
        problems.append(f"file name does not match id '{policy.id}'")
    if problems:
        raise PolicyError(f"{policy_id}: " + "; ".join(problems))
    return LoadedPolicy(policy, domain, markdown, sections, _fingerprint(json_text, markdown))


def _details(error: ValidationError) -> str:
    return "; ".join(f"{_location(e['loc'])}: {e['msg']}" for e in error.errors())


def _location(loc: tuple[int | str, ...]) -> str:
    return ".".join(str(part) for part in loc) or "file"


def _fingerprint(json_text: str, markdown: str) -> str:
    """Hash both halves. The separator stops text moving between files without changing the hash."""
    return hashlib.sha256(f"{json_text}\x00{markdown}".encode()).hexdigest()
