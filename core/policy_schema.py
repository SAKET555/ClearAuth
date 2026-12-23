"""The shape of a machine-checkable policy file.

A "domain pack" is a folder: one `domain.json` with the wording of that field of work, plus its policies.
These Pydantic models are the single source of truth. `data/policies/policy.schema.json` is generated
from them (see `scripts/export_policy_schema.py`), so the two can never disagree.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

FieldType = Literal["number", "boolean", "string"]
Section = Annotated[str, Field(pattern=r"^\d+(\.\d+)*$", description="Policy section number, e.g. 2.1")]
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]


class StrictModel(BaseModel):
    """Base for policy data: a typo must be an error, never a silently ignored setting."""

    # extra="forbid" catches misspelled keys. strict=True stops "6" being accepted as 6.
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class FieldSpec(StrictModel):
    """One fact the intake agent must look for. The description becomes part of its prompt."""

    type: FieldType
    description: str = Field(min_length=10)
    # The quote must state the number in this unit. "6 days" cannot support 6 weeks, nor "3 months" 3 days.
    unit: Literal["weeks", "days"] | None = None
    # With True, the sentence must say it already happened. "Referred for 6 weeks of therapy" and "approval
    # is pending" do not.
    must_be_completed: bool = False
    # Switch off only for "is it documented?" facts. A normal examination is full of negations
    # ("no weakness"), and those prove that the examination took place.
    check_negation: bool = True


class Bypass(StrictModel):
    """If any of these boolean facts is true, the criterion it belongs to is waived."""

    fields: list[Identifier] = Field(min_length=1)
    section: Section


class BaseCriterion(StrictModel):
    """What every criterion has in common."""

    id: Identifier
    description: str = Field(min_length=10)
    field: Identifier
    section: Section
    bypass_if_any: Bypass | None = None


class MinDurationWeeks(BaseCriterion):
    """The value must be at least `min_weeks`. Exactly `min_weeks` counts as met."""

    type: Literal["min_duration_weeks"]
    min_weeks: float = Field(gt=0)


class FactTrue(BaseCriterion):
    """The fact must be true."""

    type: Literal["fact_true"]


class AnyOf(BaseCriterion):
    """The value must be one of `allowed`, e.g. a list of diagnosis codes."""

    type: Literal["any_of"]
    allowed: list[str] = Field(min_length=1)


class MaxCount(BaseCriterion):
    """The value must be at most `max_count`. Exactly `max_count` counts as met."""

    type: Literal["max_count"]
    max_count: int = Field(ge=0)


class AgeRange(BaseCriterion):
    """The value must be between `min_age` and `max_age`, both included."""

    type: Literal["age_range"]
    min_age: int = Field(ge=0)
    max_age: int = Field(le=130)


# A "discriminated union": Pydantic reads `type` to pick the model. An unknown type is a validation
# error, so a policy with a rule we cannot check never loads (fail-closed).
Criterion = Annotated[
    MinDurationWeeks | FactTrue | AnyOf | MaxCount | AgeRange,
    Field(discriminator="type"),
]


class Domain(StrictModel):
    """The words one field of work uses. They change prompts, letters and labels, never a decision."""

    name: str = Field(min_length=1)
    organisation: str = Field(min_length=1)
    document: str = Field(min_length=1, description='What a request is called, e.g. "clinical note"')
    recipient: str = Field(min_length=1, description='Who the letter addresses, e.g. "Doctor"')


PolicyId = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=60)]


class Policy(StrictModel):
    """All rules for one kind of request."""

    id: PolicyId
    version: str = Field(min_length=1)
    title: str = Field(min_length=1)
    fields: dict[Identifier, FieldSpec] = Field(min_length=1)
    # At least one criterion: "every criterion is met" is trivially true for an empty list.
    criteria: list[Criterion] = Field(min_length=1)
