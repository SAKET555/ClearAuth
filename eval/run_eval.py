"""Run all cases through the three systems and save the raw answers.

Example: uv run --group llm --env-file .env python -m eval.run_eval --runs 3

Each answer is saved at once, so an interrupted run continues where it stopped. `eval/report.py` turns the
saved answers into tables without calling an LLM again.
"""

import argparse
import os
import time
from pathlib import Path

from backend.app import POLICY_DIR
from backend.neuro_san_adapter import run_case
from core.policies import load_policies
from eval.cases import Case, load_cases
from eval.records import RESULTS_DIR, Record, load_records
from eval.systems import AskLlm, decide_with_llm, decide_without_verification

POLICIES = load_policies(POLICY_DIR)
# Neuro SAN's name for a provider, and LangChain's name for the same one.
_PROVIDERS = {"gemini": "google_genai", "ollama": "ollama"}


def evaluate(case: Case, ask: AskLlm) -> Record:
    """Run the three systems on one case. B reuses A's LLM answers, so the LLM's luck is the same for both."""
    started = time.perf_counter()
    run = run_case(case.cpt, case.note, time_limit_seconds=180)
    a_seconds = time.perf_counter() - started
    policy_text = (POLICY_DIR / f"{case.cpt}.md").read_text(encoding="utf-8")
    started = time.perf_counter()
    c, reply, tokens_in, tokens_out = decide_with_llm(policy_text, case.note, ask)
    return Record(
        case_id=case.id,
        a=run.result.decision.value,
        b=decide_without_verification(POLICIES[case.cpt].policy, run.result.extracted, run.result.scan),
        c=c,
        a_failed=not run.result.criteria,
        a_reasons=list(run.result.reasons),
        c_reply=reply,
        extracted=run.result.extracted,
        verified=run.result.facts,
        a_seconds=round(a_seconds, 2),
        c_seconds=round(time.perf_counter() - started, 2),
        a_tokens=(run.input_tokens, run.output_tokens),
        c_tokens=(tokens_in, tokens_out),
    )


def make_asker(provider: str, model: str) -> AskLlm:
    """System C talks to the same model directly, without Neuro SAN."""
    from langchain.chat_models import init_chat_model

    chat = init_chat_model(model, model_provider=_PROVIDERS[provider])

    def ask(prompt: str) -> tuple[str, int, int]:
        reply = chat.invoke(prompt)
        usage = reply.usage_metadata or {"input_tokens": 0, "output_tokens": 0}
        return reply.text, usage["input_tokens"], usage["output_tokens"]

    return ask


def run_all(output: Path, ask: AskLlm, pause: float) -> None:
    done = {record.case_id for record in load_records(output)}
    output.parent.mkdir(parents=True, exist_ok=True)
    for case in load_cases():
        if case.id in done:
            continue
        record = evaluate(case, ask)
        with output.open("a", encoding="utf-8", newline="\n") as file:
            file.write(record.model_dump_json() + "\n")
        flag = " FAILED" if record.a_failed else ""
        print(f"{case.id} key={case.expected:8} A={record.a:8} B={record.b:8} C={record.c}{flag}", flush=True)
        time.sleep(pause)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--pause", type=float, default=0, help="seconds between cases, for rate limits")
    parser.add_argument("--name", help="folder for the answers, if not the model name")
    options = parser.parse_args()
    provider = os.environ.get("CLEARAUTH_LLM_CLASS", "gemini")
    model = os.environ.get("CLEARAUTH_LLM_MODEL", "gemini-3.5-flash-lite")
    ask = make_asker(provider, model)
    for number in range(1, options.runs + 1):
        print(f"== {model}, run {number}", flush=True)
        run_all(
            RESULTS_DIR / (options.name or model.replace(":", "-")) / f"run-{number}.jsonl",
            ask,
            options.pause,
        )


if __name__ == "__main__":
    main()
