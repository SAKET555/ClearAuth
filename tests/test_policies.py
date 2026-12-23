"""Policy loading: the real policies are valid, and every kind of broken policy is refused."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from backend.app import POLICY_DIR
from core.policies import PolicyError, load_policies
from core.policy_checks import parse_sections
from scripts.export_policy_schema import SCHEMA_PATH, render_schema

Edit = Callable[[dict[str, Any]], object]


@pytest.fixture
def policy_dir(tmp_path: Path) -> Path:
    """A private copy of one real policy that a test can break."""
    return copy_pack(tmp_path, "72148")


def copy_pack(tmp_path: Path, policy_id: str) -> Path:
    pack = tmp_path / "health"
    pack.mkdir()
    for name in ("domain.json", f"{policy_id}.json", f"{policy_id}.md"):
        shutil.copy(POLICY_DIR / "health" / name, pack)
    return pack


def edit_json(policy_dir: Path, edit: Edit) -> None:
    path = policy_dir / "72148.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    edit(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def edit_markdown(policy_dir: Path, old: str, new: str) -> None:
    path = policy_dir / "72148.md"
    text = path.read_text(encoding="utf-8")
    assert old in text, "the test is out of date: nothing was changed"
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_the_real_policies_load() -> None:
    assert set(load_policies(POLICY_DIR)) == {"29881", "72148", "97110", "production-db-read"}


def test_every_criterion_type_is_used_by_a_real_policy() -> None:
    used = {c.type for loaded in load_policies(POLICY_DIR).values() for c in loaded.policy.criteria}
    assert used == {"min_duration_weeks", "fact_true", "any_of", "max_count", "age_range"}


def test_unknown_id_finds_nothing() -> None:
    # 72149 is one digit away from a real policy. A similarity search would happily return it.
    assert load_policies(POLICY_DIR).get("72149") is None


def test_committed_json_schema_is_up_to_date() -> None:
    assert SCHEMA_PATH.read_text(encoding="utf-8") == render_schema()


BROKEN_JSON: list[tuple[str, Edit, str]] = [
    ("misspelled key", lambda p: p["criteria"][0].update(min_week=6), "Extra inputs"),
    ("missing limit", lambda p: p["criteria"][0].pop("min_weeks"), "Field required"),
    ("number written as text", lambda p: p["criteria"][0].update(min_weeks="6"), "valid number"),
    ("unknown criterion type", lambda p: p["criteria"][0].update(type="vibes"), "does not match any"),
    ("no criteria", lambda p: p.update(criteria=[]), "at least 1 item"),
    ("undeclared field", lambda p: p["criteria"][0].update(field="nope"), "'nope' is not declared"),
    ("wrong field type", lambda p: p["criteria"][0].update(field="diagnosis_code"), "needs a number"),
    ("duplicate id", lambda p: p["criteria"][1].update(id="symptom_duration"), "more than once"),
    ("unused field", lambda p: p["criteria"].pop(3), "not used by any criterion"),
    ("missing section", lambda p: p["criteria"][0].update(section="9.9"), "§9.9 does not exist"),
    (
        "limit differs from text",
        lambda p: p["criteria"][0].update(min_weeks=4),
        "'4' is not mentioned in §2.1",
    ),
    ("code not in text", lambda p: p["criteria"][2]["allowed"].append("Z99.9"), "'Z99.9' is not mentioned"),
    (
        "bypass on a non-boolean",
        lambda p: p["criteria"][0]["bypass_if_any"].update(fields=["diagnosis_code"]),
        "boolean",
    ),
    (
        "duration not in weeks",
        lambda p: p["fields"]["symptom_duration_weeks"].pop("unit"),
        "declare unit 'weeks'",
    ),
    ("wrong file name", lambda p: p.update(id="72149"), "file name does not match"),
]


@pytest.mark.parametrize(("edit", "message"), [c[1:] for c in BROKEN_JSON], ids=[c[0] for c in BROKEN_JSON])
def test_broken_json_is_refused(policy_dir: Path, edit: Edit, message: str) -> None:
    edit_json(policy_dir, edit)
    with pytest.raises(PolicyError, match=message):
        load_policies(policy_dir.parent)


def test_impossible_age_range_is_refused(tmp_path: Path) -> None:
    path = copy_pack(tmp_path, "29881") / "29881.json"
    swapped = (
        path.read_text(encoding="utf-8")
        .replace('"min_age": 18', '"min_age": 70')
        .replace('"max_age": 70', '"max_age": 18')
    )
    path.write_text(swapped, encoding="utf-8")
    with pytest.raises(PolicyError, match="nobody could qualify"):
        load_policies(tmp_path)


def test_markdown_drift_is_refused(policy_dir: Path) -> None:
    """Someone updates the human text to 16 weeks but forgets the JSON, which still says 6."""
    edit_markdown(
        policy_dir, "symptoms have lasted at least 6 weeks", "symptoms have lasted at least 16 weeks"
    )
    with pytest.raises(PolicyError, match="'6' is not mentioned"):
        load_policies(policy_dir.parent)


@pytest.mark.parametrize("missing", ["72148.json", "72148.md"])
def test_half_a_policy_is_refused(policy_dir: Path, missing: str) -> None:
    (policy_dir / missing).unlink()
    with pytest.raises(PolicyError, match="72148"):
        load_policies(policy_dir.parent)


def test_unreadable_json_is_refused(policy_dir: Path) -> None:
    (policy_dir / "72148.json").write_text("{ not json", encoding="utf-8")
    with pytest.raises(PolicyError, match="Invalid JSON"):
        load_policies(policy_dir.parent)


def test_empty_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(PolicyError, match="no policies found"):
        load_policies(tmp_path)


@pytest.mark.parametrize("content", [None, "{}"], ids=["no file", "incomplete"])
def test_pack_without_a_valid_domain_file_is_refused(policy_dir: Path, content: str | None) -> None:
    path = policy_dir / "domain.json"
    path.unlink() if content is None else path.write_text(content, encoding="utf-8")
    with pytest.raises(PolicyError, match=r"health/domain\.json"):
        load_policies(policy_dir.parent)


def test_policy_outside_a_pack_is_refused(policy_dir: Path) -> None:
    shutil.copy(policy_dir / "72148.json", policy_dir.parent)
    with pytest.raises(PolicyError, match="not inside a domain folder"):
        load_policies(policy_dir.parent)


def test_two_packs_cannot_share_an_id(policy_dir: Path) -> None:
    shutil.copytree(policy_dir, policy_dir.parent / "other")
    with pytest.raises(PolicyError, match="another domain already uses this id"):
        load_policies(policy_dir.parent)


def test_all_problems_are_reported_together(policy_dir: Path) -> None:
    def break_two_things(policy: dict[str, Any]) -> None:
        policy["criteria"][0]["section"] = "9.9"
        policy["criteria"][3]["field"] = "nope"

    edit_json(policy_dir, break_two_things)
    with pytest.raises(PolicyError) as caught:
        load_policies(policy_dir.parent)
    assert "§9.9" in str(caught.value)
    assert "'nope'" in str(caught.value)


def test_fingerprint_changes_when_either_file_changes(policy_dir: Path) -> None:
    original = load_policies(policy_dir.parent)["72148"].sha256
    edit_markdown(policy_dir, "Version 1.0", "Version 1.1")
    assert load_policies(policy_dir.parent)["72148"].sha256 != original


def test_duplicate_section_numbers_are_refused() -> None:
    with pytest.raises(ValueError, match="appears twice"):
        parse_sections("## §1 One\ntext\n## §1 One again\ntext")
