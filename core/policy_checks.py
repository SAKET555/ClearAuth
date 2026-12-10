"""Checks that a JSON Schema cannot express: do the parts of a policy agree with each other?

Each check returns a list of problems instead of raising, so an author sees every mistake at once.
"""

import re

from core.policy_schema import (
    AgeRange,
    AnyOf,
    Criterion,
    FactTrue,
    FieldType,
    MaxCount,
    MinDurationWeeks,
    Policy,
)
from core.text import contains_whole

# Section headings in the Markdown look like "### §2.1 Symptom duration".
_HEADING = re.compile(r"^#{2,4} §(\d+(?:\.\d+)*) .+$", re.MULTILINE)


def parse_sections(markdown: str) -> dict[str, str]:
    """Split a policy document into {section number: section text}."""
    headings = list(_HEADING.finditer(markdown))
    sections: dict[str, str] = {}
    for index, heading in enumerate(headings):
        number = heading.group(1)
        if number in sections:
            raise ValueError(f"section §{number} appears twice in the Markdown")
        end = headings[index + 1].start() if index + 1 < len(headings) else len(markdown)
        sections[number] = markdown[heading.start() : end].strip()
    return sections


def find_problems(policy: Policy, sections: dict[str, str]) -> list[str]:
    """Run every cross-check and return all problems found."""
    return [
        *_duplicate_ids(policy),
        *_unused_fields(policy),
        *(
            problem
            for criterion in policy.criteria
            for problem in _criterion_problems(criterion, policy, sections)
        ),
    ]


def _duplicate_ids(policy: Policy) -> list[str]:
    ids = [criterion.id for criterion in policy.criteria]
    return [
        f"criterion id '{id_}' is used more than once" for id_ in sorted({i for i in ids if ids.count(i) > 1})
    ]


def _unused_fields(policy: Policy) -> list[str]:
    """An unused field usually means someone forgot to write the rule for it."""
    used = {criterion.field for criterion in policy.criteria}
    for criterion in policy.criteria:
        if criterion.bypass_if_any:
            used.update(criterion.bypass_if_any.fields)
    return [f"field '{name}' is not used by any criterion" for name in policy.fields if name not in used]


def _criterion_problems(criterion: Criterion, policy: Policy, sections: dict[str, str]) -> list[str]:
    problems = [
        *_field_problems(criterion.field, _expected_type(criterion), policy),
        *_section_problems(criterion.section, _values_to_cite(criterion), sections),
    ]
    field = policy.fields.get(criterion.field)
    if isinstance(criterion, MinDurationWeeks) and field and field.unit != "weeks":
        problems.append(f"field '{criterion.field}' must declare unit 'weeks'")
    if isinstance(criterion, AgeRange) and criterion.min_age > criterion.max_age:
        problems.append("min_age is greater than max_age, so nobody could qualify")
    if criterion.bypass_if_any:
        for name in criterion.bypass_if_any.fields:
            problems += _field_problems(name, "boolean", policy)
        problems += _section_problems(criterion.bypass_if_any.section, [], sections)
    return [f"criterion '{criterion.id}': {problem}" for problem in problems]


def _expected_type(criterion: Criterion) -> FieldType:
    """Which type of fact each kind of rule can work with."""
    match criterion:
        case MinDurationWeeks() | MaxCount() | AgeRange():
            return "number"
        case FactTrue():
            return "boolean"
        case AnyOf():
            return "string"


def _values_to_cite(criterion: Criterion) -> list[str]:
    """The limits and codes that must also be written in the human-readable section."""
    match criterion:
        case MinDurationWeeks():
            return [f"{criterion.min_weeks:g}"]
        case MaxCount():
            return [str(criterion.max_count)]
        case AgeRange():
            return [str(criterion.min_age), str(criterion.max_age)]
        case AnyOf():
            return criterion.allowed
        case FactTrue():
            return []


def _field_problems(name: str, expected: FieldType, policy: Policy) -> list[str]:
    spec = policy.fields.get(name)
    if spec is None:
        return [f"field '{name}' is not declared"]
    if spec.type != expected:
        return [f"field '{name}' is a {spec.type} but this rule needs a {expected}"]
    return []


def _section_problems(number: str, values: list[str], sections: dict[str, str]) -> list[str]:
    """Catch drift between the two files: the cited section must exist and state the same limits."""
    if number not in sections:
        return [f"section §{number} does not exist in the Markdown"]
    # Search below the heading, so the "2" in "§2.1" is never mistaken for a limit of 2.
    body = sections[number].partition("\n")[2]
    return [f"'{value}' is not mentioned in §{number}" for value in values if not contains_whole(body, value)]
