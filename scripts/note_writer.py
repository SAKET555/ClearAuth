"""Turn facts into a clinical note, using an LLM, and check the LLM's work.

The checks look only at the facts. They never call the production scanner or verifier: keeping only notes
that our own system handles well would make the evaluation look better than it is (selection bias).
"""

import random
import re
from collections.abc import Callable

from eval.labels import Facts

Writer = Callable[[str], str]  # Takes a prompt, returns the reply.

_STATEMENTS: dict[str, dict[bool | None, list[str]]] = {
    # For numbers and codes, the single list under None is a template for any value.
    "symptom_duration_weeks": {
        None: [
            "Low back pain radiating to the leg has lasted {} weeks.",
            "The low back and leg pain began {} weeks ago.",
            "There is a {}-week history of low back and leg pain.",
        ]
    },
    "conservative_therapy_weeks": {
        None: [
            "The patient has completed {} weeks of physical therapy.",
            "The patient has completed {} weeks of home exercise and ibuprofen, without lasting relief.",
            "The patient has tried {} weeks of physical therapy with little relief.",
        ]
    },
    "diagnosis_code": {None: ["The diagnosis code is {}."]},
    "patient_age": {None: ["The patient is {} years old."]},
    "additional_visits_requested": {None: ["The request is for {} additional visits."]},
    "visits_completed_this_year": {None: ["The patient has completed {} visits this calendar year."]},
    "neurologic_exam_documented": {
        True: [
            "Neurologic examination of the legs: reduced left ankle reflex, normal sensation.",
            "Neurologic examination of the legs: straight leg raise positive on the left, reflexes symmetric.",
        ],
        False: ["A neurologic examination was not performed at this visit."],
    },
    "cauda_equina_symptoms": {
        True: ["The patient has new saddle numbness and new loss of bladder control."],
        False: ["The patient denies saddle numbness and denies loss of bladder or bowel control."],
    },
    "progressive_weakness": {
        True: ["Weakness of the left leg is getting steadily worse."],
        False: ["There is no worsening weakness of the legs."],
    },
    "suspected_spinal_cancer": {
        True: ["The clinician suspects spinal cancer because of unexplained weight loss."],
        False: ["There is no suspicion of cancer."],
    },
    "mri_confirms_tear": {
        True: ["MRI of the knee confirms a meniscal tear."],
        False: ["MRI of the knee shows no meniscal tear."],
    },
    "mechanical_symptoms": {
        True: ["The knee catches and gives way on stairs."],
        False: ["The patient denies catching or giving way of the knee."],
    },
    "acutely_locked_knee": {
        True: ["The knee is currently locked and cannot be fully straightened."],
        False: ["The knee is not locked and straightens fully."],
    },
    "functional_improvement": {
        True: ["Walking distance has improved from 200 to 600 metres since therapy began."],
        False: ["There has been no measurable improvement since therapy began."],
    },
    "treatment_goals_documented": {
        True: ["Goals for the additional visits: climb one flight of stairs unaided and return to work."],
    },
    "recent_joint_surgery": {
        True: ["The patient had knee replacement surgery 2 months ago."],
        False: ["The patient has had no recent joint surgery."],
    },
}

# If a fact is stated, its pattern must appear in the note. If it is missing, the pattern must not.
_TOPICS = {
    "conservative_therapy_weeks": r"therapy|exercise|ibuprofen",
    "neurologic_exam_documented": r"neurolog|reflex|straight leg|sensation",
    "cauda_equina_symptoms": r"saddle|bladder|bowel",
    "progressive_weakness": r"weakness",
    "suspected_spinal_cancer": r"cancer|malignan|tumou?r",
    "mri_confirms_tear": r"\bmri\b|magnetic resonance",
    "mechanical_symptoms": r"catch|giv(?:es|ing) way",
    "acutely_locked_knee": r"\block(?:ed|ing)?\b|straighten",
    "functional_improvement": r"improve|walking distance|unchanged",
    "treatment_goals_documented": r"\bgoals?\b|\baims?\b",
    "recent_joint_surgery": r"surg|knee replacement",
    "diagnosis_code": r"\b[A-Z]\d\d\.\d",
    "patient_age": r"\d[\s-]*years?",
    "symptom_duration_weeks": r"\d[\s-]*weeks?",
    "visits_completed_this_year": r"this (?:calendar )?year|year to date",
    "additional_visits_requested": r"additional|further|more",
}
# Things a small model likes to add. None of them may appear unless a stated fact contains it.
_ADDITIONS = {
    "name or blank to fill in": r"\bname:|\bpatient: +(?-i:[A-Z])|\[[^\]]*\]|_{3,}|\bunknown\b|not provided",
    "explanation of a code": r"[A-Z]\d\d\.\d+[A-Z]? ?\(|indicat|characteri[sz]ed",
    "plan": r"\bplan\b",
    "empty form field": r":[ *]*\n\s*[\w /]+:[ *]*\n",
    "comment from the model": r"\bI (?:can't|cannot|can)\b|here(?:'s| is) the note",
}
_STYLES = [
    "short paragraphs of flowing prose",
    "brief clinical prose, with abbreviations where natural",
    "a few short sections with headings, each containing full sentences",
]
_PROMPT = """Write a clinical note of 80 to 150 words about a fictional patient, in {style}.

State every one of these facts. Keep all numbers as digits and keep the meaning exactly:
{facts}

Rules:
- Do not add any other number, duration, date, code, name, test, symptom, treatment, plan or goal.
- Give the diagnosis code without explaining what it means.
- Do not use names, blanks to fill in, or empty headings.
- Do not mention information that is missing.
- Do not say whether a request should be approved.
Reply with the note only."""


def state_facts(facts: Facts, contradiction: tuple[str, str] | None, rng: random.Random) -> list[str]:
    """One plain sentence per known fact. A missing fact produces no sentence."""
    sentences = [_state(name, value, rng) for name, value in facts.items() if value is not None]
    if contradiction:
        # Keep the two statements apart, as they would be in a real note.
        first, second = contradiction
        sentences = [first, *sentences, second]
    return sentences


def _state(name: str, value: bool | int | str, rng: random.Random) -> str:
    options = _STATEMENTS[name]
    if isinstance(value, bool):
        return rng.choice(options[value])
    return rng.choice(options[None]).format(value).replace(" 1 weeks", " 1 week")


def write_note(
    sentences: list[str], facts: Facts, write: Writer | None, rng: random.Random, attempts: int = 6
) -> tuple[str, bool]:
    """Return (note, True if the LLM wrote it). Falls back to plain sentences if every attempt fails."""
    prompt = _PROMPT.format(style=rng.choice(_STYLES), facts="\n".join(f"- {s}" for s in sentences))
    for _ in range(attempts if write else 0):
        assert write is not None
        note = write(prompt).strip()
        if not find_mistakes(note, facts, sentences):
            return note, True
    return " ".join(sentences), False


def find_mistakes(note: str, facts: Facts, sentences: list[str]) -> list[str]:
    """Compare a note with its facts. A changed meaning can get past this, so a person must read the notes too."""
    allowed = " ".join(sentences)
    mistakes = [
        f"unexpected character {c!r}" for c in sorted(set(re.findall(r"[^\x00-\u024f\u2010-\u2022]", note)))
    ]
    for name, pattern in _TOPICS.items():
        if name not in facts:
            continue
        expected = re.search(pattern, allowed, re.IGNORECASE) is not None
        present = re.search(pattern, note, re.IGNORECASE) is not None
        if present != expected:
            mistakes.append(f"{name}: {'omitted' if expected else 'should not be mentioned'}")
    for addition, pattern in _ADDITIONS.items():
        if re.search(pattern, note, re.IGNORECASE) and not re.search(pattern, allowed, re.IGNORECASE):
            mistakes.append(f"added: {addition}")
    for pattern in (r"\b[A-Z]\d\d\.\d+[A-Z]?\b", r"\d+"):
        found, wanted = set(re.findall(pattern, note)), set(re.findall(pattern, allowed))
        if found != wanted:
            mistakes.append(f"numbers or codes differ: {sorted(found ^ wanted)}")
    return mistakes
