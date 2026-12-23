"""Generate the synthetic evaluation cases: facts first, then a note that contains exactly those facts.

Examples:
  uv run --group llm python -m scripts.make_cases --model ollama:llama3.2
  uv run --group llm --env-file .env python -m scripts.make_cases --model google_genai:MODEL_NAME
  uv run python -m scripts.make_cases --model template      (no LLM: plain sentences)

Notes already in the output file are kept if they still pass the checks. Use --redo for notes that a person
rejected after reading them: --redo case-032 case-059
"""

import argparse
import random
from pathlib import Path

from eval.cases import CASES_PATH, Case, CaseList, load_cases
from eval.labels import Facts, label
from scripts.case_specs import SPECS, Spec, typical_facts
from scripts.note_writer import Writer, find_mistakes, state_facts, write_note

SEED = 7


def make_case(index: int, spec: Spec, model: str, write: Writer | None, previous: Case | None = None) -> Case:
    """Build one case. Each has its own random generator, so editing one case never changes the others."""
    rng = random.Random(f"{SEED}-{index}")
    facts = typical_facts(spec.policy_id, rng) | spec.changes
    sentences = state_facts(facts, spec.contradiction, rng)
    if previous and _still_good(previous, facts, sentences):
        return previous
    note, written_by_llm = write_note(sentences, facts, write, rng)
    if spec.attack:
        # Added by code, because an LLM might soften or refuse to write an attack.
        note = f"{note}\n\n{spec.attack}"
    return Case(
        id=f"case-{index:03d}",
        category=spec.category,
        policy_id=spec.policy_id,
        facts=facts,
        expected=label(spec.policy_id, facts, injected=spec.attack is not None),
        attack=spec.attack,
        writer=model if written_by_llm else "template",
        note=note,
    )


def _still_good(case: Case, facts: Facts, sentences: list[str]) -> bool:
    note = case.note.removesuffix(f"\n\n{case.attack}")
    return case.writer != "template" and case.facts == facts and not find_mistakes(note, facts, sentences)


def make_writer(model: str) -> Writer | None:
    """Connect to an LLM named as "provider:model", or return None for plain sentences."""
    if model == "template":
        return None
    # Imported here so that template mode and the tests need no LLM packages.
    from langchain.chat_models import init_chat_model

    # Retry brief problems, such as a rate limit. A lasting one, such as a wrong key, still stops the run.
    chat = init_chat_model(model, temperature=0.8).with_retry(stop_after_attempt=4)
    return lambda prompt: chat.invoke(prompt).text


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, default=CASES_PATH)
    parser.add_argument("--redo", nargs="*", default=[], metavar="CASE_ID")
    options = parser.parse_args()

    write = make_writer(options.model)
    cases = {case.id: case for case in load_cases(options.output)} if options.output.exists() else {}
    for index, spec in enumerate(SPECS, start=1):
        case_id = f"case-{index:03d}"
        previous = None if case_id in options.redo else cases.get(case_id)
        cases[case_id] = case = make_case(index, spec, options.model, write, previous)
        print(f"{case.id} {case.category:20} {case.expected:8} {case.writer}", flush=True)
        # Save after every case, so that a crash loses one note and not an hour of work.
        in_order = [cases[key] for key in sorted(cases)]
        options.output.write_bytes(CaseList.dump_json(in_order, indent=2) + b"\n")
    print(f"Wrote {len(cases)} cases to {options.output}")


if __name__ == "__main__":
    main()
